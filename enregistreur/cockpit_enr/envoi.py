"""Envoi à Cockpit : en-tête, lots, fin, dans cet ordre, avec renvoi après coupure.

Toutes les requêtes sont idempotentes côté serveur : renvoyer un lot déjà reçu est sans effet (200). On distingue
  - un échec TEMPORAIRE (réseau, serveur arrêté, 5xx, 408, 429) : on garde tout et on réessaie plus tard ;
  - un REFUS permanent (autre 4xx, dont 409 : même numéro de lot, contenu différent = bug) : le vol est déplacé
    dans `rejets/` avec la raison, sans rien masquer, et les autres vols continuent.
"""

from __future__ import annotations

import http.client
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from enum import Enum

from .tampon import Tampon, VolTampon


class Resultat(Enum):
    OK = "ok"
    REFUS = "refus"
    INDISPONIBLE = "indisponible"


class Expediteur:
    def __init__(self, tampon: Tampon, url: str, delai_s: float, journal: logging.Logger | None = None):
        self.tampon = tampon
        self.url = url.rstrip("/")
        self.delai_s = delai_s
        self.journal = journal or logging.getLogger("cockpit")
        self._injoignable = False  # pour ne signaler qu'un changement d'état, pas chaque tentative
        self._verrou = threading.Lock()  # un seul cycle d'envoi à la fois (fil d'arrière-plan et vidange finale)

    def _requete(self, methode: str, chemin: str, corps: dict | None) -> tuple[Resultat, str]:
        donnees = None if corps is None else json.dumps(corps, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        requete = urllib.request.Request(self.url + chemin, data=donnees, method=methode,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(requete, timeout=self.delai_s) as reponse:
                reponse.read()
                resultat, detail = Resultat.OK, f"{reponse.status}"
        except urllib.error.HTTPError as erreur:
            extrait = erreur.read(300).decode("utf-8", errors="replace").strip()
            erreur.close()
            detail = f"HTTP {erreur.code} {extrait}"
            temporaire = erreur.code >= 500 or erreur.code in (408, 429)
            resultat = Resultat.INDISPONIBLE if temporaire else Resultat.REFUS
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, OSError) as erreur:
            resultat, detail = Resultat.INDISPONIBLE, f"{type(erreur).__name__}: {erreur}"
        self._signaler(resultat, methode, chemin, detail)
        return resultat, detail

    def _signaler(self, resultat: Resultat, methode: str, chemin: str, detail: str) -> None:
        if resultat is Resultat.INDISPONIBLE:
            if not self._injoignable:
                self.journal.warning("Cockpit indisponible (%s %s : %s) : les vols restent dans le tampon, nouvel essai plus tard",
                                     methode, chemin, detail)
            self._injoignable = True
            return
        if self._injoignable:
            self.journal.info("liaison avec Cockpit rétablie")
            self._injoignable = False
        self.journal.debug("%s %s -> %s", methode, chemin, detail)

    def _envoyer_vol(self, vol: VolTampon) -> Resultat:
        """OK : ce vol est à jour (ou supprimé) ; REFUS : vol rejeté ; INDISPONIBLE : réessayer plus tard."""
        racine = f"/api/vols/{vol.uuid}"
        if not vol.entete_envoyee:
            resultat, detail = self._requete("PUT", racine, self.tampon.lire_json(vol.dossier / "en-tete.json"))
            if resultat is Resultat.OK:
                self.tampon.marquer_entete_envoyee(vol)
            elif resultat is Resultat.REFUS:
                self.tampon.rejeter_vol(vol.uuid, f"en-tête refusé : {detail}")
                return Resultat.REFUS
            else:
                return resultat
        for numero, chemin in self.tampon.lots_a_envoyer(vol):
            resultat, detail = self._requete("PUT", f"{racine}/lots/{numero}", self.tampon.lire_json(chemin))
            if resultat is Resultat.OK:
                self.tampon.marquer_lot_envoye(chemin)
            elif resultat is Resultat.REFUS:
                self.tampon.rejeter_vol(vol.uuid, f"lot {numero} refusé : {detail}")
                return Resultat.REFUS
            else:
                return resultat
        if vol.termine:  # lu avant les lots : tous les lots existaient donc déjà et viennent d'être envoyés
            resultat, detail = self._requete("POST", f"{racine}/fin", self.tampon.lire_json(vol.dossier / "fin.json"))
            if resultat is Resultat.OK:
                self.tampon.supprimer_vol(vol.uuid)
                self.journal.info("vol %s entièrement reçu par Cockpit", vol.uuid[:8])
            elif resultat is Resultat.REFUS:
                self.tampon.rejeter_vol(vol.uuid, f"fin refusée : {detail}")
                return Resultat.REFUS
            else:
                return resultat
        return Resultat.OK

    def cycle(self) -> str:
        """Un passage sur tous les vols en attente. Renvoie 'rien' (tampon vide), 'ok' ou 'indisponible'."""
        with self._verrou:
            vols = self.tampon.vols()
            if not vols:
                return "rien"
            for vol in vols:
                if self._envoyer_vol(vol) is Resultat.INDISPONIBLE:
                    return "indisponible"
            return "ok"


class FilExpedition(threading.Thread):
    """Envoie en arrière-plan, pour que la lecture du simulateur n'attende jamais le réseau."""

    DELAI_MAX_S = 60.0

    def __init__(self, expediteur: Expediteur, intervalle_s: float):
        super().__init__(name="expedition", daemon=True)
        self.expediteur = expediteur
        self.intervalle_s = intervalle_s
        self._arret = threading.Event()

    def run(self) -> None:
        attente = self.intervalle_s
        while not self._arret.is_set():
            try:
                etat = self.expediteur.cycle()
            except Exception:  # un bug d'envoi ne doit pas tuer le fil sans trace : on journalise et on réessaie
                self.expediteur.journal.exception("erreur inattendue pendant l'envoi")
                etat = "indisponible"
            attente = min(attente * 2, self.DELAI_MAX_S) if etat == "indisponible" else self.intervalle_s
            self._arret.wait(attente)

    def arreter(self) -> None:
        self._arret.set()

    def vider(self, delai_max_s: float) -> bool:
        """À l'arrêt : tente d'envoyer ce qui reste, au plus `delai_max_s` secondes. Vrai si le tampon est vide."""
        limite = time.monotonic() + delai_max_s
        while time.monotonic() < limite:
            etat = self.expediteur.cycle()
            if etat == "rien":
                return True
            if etat == "indisponible":
                return False
            time.sleep(0.2)  # 'ok' mais des vols restent (non terminés) : pas de boucle serrée
        return False
