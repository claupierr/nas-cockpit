"""Client de l'API FsHub v3 et cache disque : le SEUL module de Cockpit qui parle à FsHub (contrat calqué sur tracker/source.py).

Comportements repris du notebook d'export qui a servi à explorer l'API :
  - authentification par l'en-tête `X-Pilot-Token` (jamais dans l'adresse) ; ce module n'écrit le jeton nulle part : ni journal,
    ni message d'erreur, ni cache, ni `repr` (compte.py le garde dans le coffre) ;
  - liste des vols par **curseur** (`meta.cursor.next` = identifiant du dernier vol), 100 vols par requête ; on s'arrête dès qu'une
    page n'apporte plus rien de nouveau (jamais sur « page plus courte que demandé » : le serveur peut plafonner la taille de page) ;
  - la trace (`/flight/{id}/geo`) ne donne que latitude et longitude, sans altitude ni heure ;
  - pause entre les requêtes ; nouvel essai après une erreur de surcharge (429), une erreur serveur (5xx) ou une coupure réseau,
    en respectant `Retry-After` ; 401 = jeton refusé (arrêt net), 404 et 204 = « rien » ;
  - cache : une réponse de trace par fichier, relancer ne retélécharge que les nouveaux vols. Le format de `geo/<id>.json` est celui
    du notebook (la valeur `data` de la réponse, ou `null` pour un vol sans trace) : le dossier de cache du PC peut être copié tel quel.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

BASE_URL = "https://fshub.io/api/v3"
TAILLE_PAGE = 100
PAGES_MAX = 1000                # garde-fou absolu de la pagination
AGENT = "cockpit-import-fshub/1.0"


def _heure_utc(texte) -> datetime | None:
    if not isinstance(texte, str) or not texte:
        return None
    try:
        h = datetime.fromisoformat(texte.replace("Z", "+00:00"))
    except ValueError:
        return None
    return h.astimezone(timezone.utc) if h.tzinfo else h.replace(tzinfo=timezone.utc)


def heure_du_vol(vol: dict) -> datetime | None:
    """Heure de départ du vol (UTC) ; à défaut, celle d'arrivée (un vol commençant en l'air n'a pas de départ) ; None si aucune."""
    return _heure_utc((vol.get("departure") or {}).get("time")) or _heure_utc((vol.get("arrival") or {}).get("time"))


def a_importer(vol: dict) -> bool:
    """Vol daté (départ, sinon arrivée). Un vol sans aucune date ne peut pas être placé : écarté. Les doublons d'un vol enregistré par
    Cockpit sont écartés à l'import, par chevauchement (importation.chevauchements)."""
    return heure_du_vol(vol) is not None


class ErreurFsHub(Exception):
    """Réponse inutilisable de FsHub (jamais de jeton dans le message)."""


class JetonRefuse(ErreurFsHub):
    """401 : jeton absent, révoqué ou mal recopié."""


class Client:
    def __init__(self, jeton: str, base_url: str = BASE_URL, pause_s: float = 0.4, essais: int = 5, delai_s: float = 60,
                 dormir: Callable[[float], None] = time.sleep, journal: Callable[[str], None] = print):
        if not jeton or not jeton.strip():
            raise ValueError("jeton FsHub vide")
        self._jeton = jeton.strip()
        self.base_url = base_url.rstrip("/")
        self.pause_s, self.essais, self.delai_s = pause_s, essais, delai_s
        self._dormir, self._journal = dormir, journal
        self.requetes = 0

    def __repr__(self) -> str:                       # le jeton ne sort jamais d'un affichage de débogage
        return f"Client({self.base_url!r})"

    def get(self, chemin: str, params: dict | None = None):
        """JSON décodé, ou None pour 204 et 404 ; ErreurFsHub après `essais` échecs répétés."""
        url = self.base_url + chemin + (("?" + urllib.parse.urlencode(params)) if params else "")
        demande = urllib.request.Request(url, headers={"X-Pilot-Token": self._jeton, "Accept": "application/json",
                                                       "Content-Type": "application/json", "User-Agent": AGENT})
        derniere = ""
        for essai in range(1, self.essais + 1):
            self.requetes += 1
            try:
                with urllib.request.urlopen(demande, timeout=self.delai_s) as reponse:
                    corps = reponse.read()
                    self._dormir(self.pause_s)
                    if reponse.status == 204 or not corps:
                        return None
                    try:
                        return json.loads(corps)
                    except json.JSONDecodeError as erreur:
                        raise ErreurFsHub(f"{chemin} : réponse qui n'est pas du JSON ({erreur})") from None
            except urllib.error.HTTPError as erreur:
                erreur.close()                            # libère la connexion même quand on réessaie
                if erreur.code == 401:
                    raise JetonRefuse("FsHub refuse le jeton (401) : jeton invalide, révoqué ou mal recopié") from None
                if erreur.code in (204, 404):
                    return None
                if erreur.code == 429 or erreur.code >= 500:
                    try:
                        attente = int(erreur.headers.get("Retry-After", 0) or 0)
                    except ValueError:
                        attente = 0
                    attente = attente or 5 * essai
                    derniere = f"HTTP {erreur.code}"
                    self._journal(f"  {derniere} sur {chemin}, nouvel essai dans {attente} s ({essai}/{self.essais})")
                    self._dormir(attente)
                    continue
                raise ErreurFsHub(f"{chemin} : HTTP {erreur.code}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as erreur:
                derniere = f"réseau ({getattr(erreur, 'reason', erreur)})"
                self._journal(f"  Erreur {derniere} sur {chemin}, nouvel essai ({essai}/{self.essais})")
                self._dormir(5 * essai)
        raise ErreurFsHub(f"{chemin} : échec répété ({derniere})")

    def utilisateur(self) -> dict:
        reponse = self.get("/user")
        if not reponse or "data" not in reponse:
            raise ErreurFsHub("/user : réponse sans « data » (jeton sans accès au profil ?) ; donnez l'identifiant du pilote")
        return reponse["data"]

    def lister_vols(self, pilote_id: int, maximum: int | None = None) -> list[dict]:
        """Tous les vols du pilote, le plus ancien d'abord. Pagination par curseur ; arrêt dès qu'une page n'apporte rien de nouveau,
        qu'il n'y a plus de curseur suivant, ou que le curseur n'avance plus."""
        vols, vus, curseur = [], set(), 0
        for _ in range(PAGES_MAX):
            reponse = self.get(f"/pilot/{pilote_id}/flight", {"limit": TAILLE_PAGE, "cursor": curseur})
            page = (reponse or {}).get("data") or []
            nouveaux = [v for v in page if isinstance(v, dict) and "id" in v and v["id"] not in vus]
            for v in nouveaux:
                vus.add(v["id"])
            vols.extend(nouveaux)
            suivant = (((reponse or {}).get("meta") or {}).get("cursor") or {}).get("next")
            self._journal(f"  {len(vols)} vols listés")
            if maximum is not None and len(vols) >= maximum:
                break
            if not nouveaux or not suivant or suivant == curseur:
                break
            curseur = suivant
        else:
            raise ErreurFsHub(f"pagination sans fin après {PAGES_MAX} pages")
        vols.sort(key=lambda v: (heure_du_vol(v) or datetime.min.replace(tzinfo=timezone.utc), v["id"]))
        return vols[:maximum] if maximum is not None else vols

    def trace(self, vol_id: int):
        """`data` de /flight/{id}/geo (dict avec `track` et `plan`), ou None."""
        reponse = self.get(f"/flight/{vol_id}/geo")
        return (reponse or {}).get("data") if isinstance(reponse, dict) else None


class Cache:
    """Réponses gardées sur disque : `vols.json` (la liste) et `geo/<id>.json` (une trace par vol, `null` si le vol n'en a pas)."""

    def __init__(self, dossier: Path):
        self.dossier = Path(dossier)
        self.geo = self.dossier / "geo"

    def _ecrire(self, chemin: Path, contenu) -> None:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        temporaire = chemin.with_suffix(chemin.suffix + ".tmp")
        temporaire.write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")
        os.replace(temporaire, chemin)                    # jamais de fichier à moitié écrit

    def ecrire_vols(self, vols: list[dict]) -> None:
        self._ecrire(self.dossier / "vols.json", vols)

    def lire_vols(self) -> list[dict]:
        try:
            return json.loads((self.dossier / "vols.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ErreurFsHub(f"{self.dossier / 'vols.json'} absent : lancer d'abord « telecharger »") from None

    def a_la_trace(self, vol_id: int) -> bool:
        return (self.geo / f"{vol_id}.json").is_file()

    def lire_trace(self, vol_id: int):
        return json.loads((self.geo / f"{vol_id}.json").read_text(encoding="utf-8"))

    def ecrire_trace(self, vol_id: int, geo) -> None:
        self._ecrire(self.geo / f"{vol_id}.json", geo)


def telecharger(client: Client, cache: Cache, pilote_id: int, maximum: int | None = None,
                journal: Callable[[str], None] = print,
                progres: Callable[[int, int], None] = lambda fait, total: None) -> dict:
    """Liste les vols puis télécharge la trace de ceux qui ont droit à l'import (`a_importer`) et n'ont pas déjà la leur en cache.
    Reprenable : on peut l'interrompre et le relancer, ce qui est déjà en cache n'est pas redemandé. `progres(fait, total)`
    est appelé après chaque trace. Renvoie le bilan."""
    journal(f"Liste des vols du pilote {pilote_id}…")
    vols = client.lister_vols(pilote_id, maximum)
    cache.ecrire_vols(vols)
    bilan = {"vols": len(vols), "sans_date": 0, "depuis_cache": 0, "telechargees": 0, "sans_trace": 0}
    retenus = [v for v in vols if a_importer(v)]
    bilan["sans_date"] = len(vols) - len(retenus)
    journal(f"{len(vols)} vols listés ; {bilan['sans_date']} écartés (sans date) : "
            f"{len(retenus)} traces à récupérer")
    for n, vol in enumerate(retenus, 1):
        if cache.a_la_trace(vol["id"]):
            geo, source = cache.lire_trace(vol["id"]), "cache"
            bilan["depuis_cache"] += 1
        else:
            geo, source = client.trace(vol["id"]), "api"
            cache.ecrire_trace(vol["id"], geo)
            bilan["telechargees"] += 1
        if not geo:
            bilan["sans_trace"] += 1
        journal(f"[{n}/{len(retenus)}] vol {vol['id']} : {'aucune trace' if not geo else 'trace'} ({source})")
        progres(n, len(retenus))
    return bilan
