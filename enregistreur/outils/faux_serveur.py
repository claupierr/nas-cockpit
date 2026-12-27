"""Faux serveur de réception Cockpit : même contrat que le vrai, sans base de données.

Sert aux tests et à l'essai de l'enregistreur sur le PC avant que le vrai serveur n'existe. Il garde tout en mémoire
et, si `--dossier` est donné, écrit chaque vol en JSON lisible.

Contrat (idempotent) :
  PUT  /api/vols/{uuid}              en-tête (écrase : 200)
  PUT  /api/vols/{uuid}/lots/{n}     même contenu qu'un envoi précédent : 200 ; contenu différent : 409
  POST /api/vols/{uuid}/fin          200 si les lots 0..N-1 sont tous là, sinon 409 avec la liste des manquants
  GET  /sante                        « ok »
  POST /api/enregistreur/contact     {version, reglages} ; 404 si `reglages` vaut None (site trop ancien)
Limites : corps ≤ 2 Mo (413), ≤ 600 échantillons par lot (422).
`--panne N` répond 503 aux N premières requêtes (essai du renvoi après coupure).

Usage : python faux_serveur.py --port 8198 --dossier recu [--duree 1800]
Par défaut il n'écoute que sur 127.0.0.1 ; pour un essai depuis le PC, `--ecoute <adresse du serveur>`
(une adresse précise, jamais 0.0.0.0 sur un réseau qui n'est pas de confiance).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))    # lancé seul : python outils/faux_serveur.py
from cockpit_enr import VERSION  # noqa: E402

UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
ROUTE_VOL = re.compile(rf"^/api/vols/({UUID})$")
ROUTE_LOT = re.compile(rf"^/api/vols/({UUID})/lots/(\d+)$")
ROUTE_FIN = re.compile(rf"^/api/vols/({UUID})/fin$")
CORPS_MAX = 2 * 1024 * 1024
ECHANTILLONS_MAX = 600


class FauxServeur:
    def __init__(self, port: int = 0, dossier: Path | None = None, panne: int = 0, silencieux: bool = True,
                 ecoute: str = "127.0.0.1"):
        self.dossier = dossier
        self.vols: dict[str, dict] = {}     # uuid -> {"entete", "lots": {n: contenu}, "fin"}
        self.requetes: list[tuple[str, str, int]] = []
        self.reglages: dict | None = {}     # réglages donnés à la prise de contact
        self.version = VERSION
        self.contacts: list[dict] = []
        self._panne_restante = panne
        self._verrou = threading.Lock()
        self._silencieux = silencieux
        serveur = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002 - signature imposée
                if not serveur._silencieux:
                    print(f"{self.command} {self.path} -> {args[1] if len(args) > 1 else ''}", flush=True)

            def _repondre(self, statut: int, corps: dict | str = "ok"):
                serveur.requetes.append((self.command, self.path, statut))      # avant la réponse : le client peut la lire aussitôt
                octets = (corps if isinstance(corps, str) else json.dumps(corps)).encode("utf-8")
                self.send_response(statut)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(octets)))
                self.end_headers()
                self.wfile.write(octets)

            def _corps(self):
                longueur = int(self.headers.get("Content-Length") or 0)
                if longueur > CORPS_MAX:
                    self.rfile.read(min(longueur, CORPS_MAX))
                    return None, 413
                try:
                    return json.loads(self.rfile.read(longueur).decode("utf-8")), 200
                except (ValueError, UnicodeDecodeError):
                    return None, 400

            def _traiter(self):
                with serveur._verrou:
                    if serveur._panne_restante > 0:
                        serveur._panne_restante -= 1
                        self._corps()
                        return self._repondre(503, {"erreur": "panne simulée"})
                    chemin = self.path
                    if self.command == "GET" and chemin == "/sante":
                        return self._repondre(200, "ok")
                    corps, statut = self._corps()
                    if statut != 200:
                        return self._repondre(statut, {"erreur": "corps refusé"})
                    if chemin == "/api/enregistreur/contact" and self.command == "POST" and serveur.reglages is not None:
                        serveur.contacts.append(corps)
                        return self._repondre(200, {"version": serveur.version, "reglages": serveur.reglages})
                    trouve = ROUTE_VOL.match(chemin)
                    if trouve and self.command == "PUT":
                        vol = serveur.vols.setdefault(trouve.group(1), {"entete": None, "lots": {}, "fin": None})
                        vol["entete"] = corps
                        serveur._ecrire(trouve.group(1))
                        return self._repondre(200)
                    trouve = ROUTE_LOT.match(chemin)
                    if trouve and self.command == "PUT":
                        uuid, numero = trouve.group(1), int(trouve.group(2))
                        vol = serveur.vols.setdefault(uuid, {"entete": None, "lots": {}, "fin": None})
                        if len(corps.get("echantillons", [])) > ECHANTILLONS_MAX:
                            return self._repondre(422, {"erreur": "trop d'échantillons"})
                        if numero in vol["lots"] and vol["lots"][numero] != corps:
                            return self._repondre(409, {"erreur": f"lot {numero} déjà reçu avec un autre contenu"})
                        vol["lots"][numero] = corps
                        serveur._ecrire(uuid)
                        return self._repondre(200)
                    trouve = ROUTE_FIN.match(chemin)
                    if trouve and self.command == "POST":
                        uuid = trouve.group(1)
                        vol = serveur.vols.get(uuid)
                        if vol is None:
                            return self._repondre(404, {"erreur": "vol inconnu"})
                        manquants = [n for n in range(int(corps["lots"])) if n not in vol["lots"]]
                        if manquants:
                            return self._repondre(409, {"erreur": "lots manquants", "manquants": manquants})
                        vol["fin"] = corps
                        serveur._ecrire(uuid)
                        return self._repondre(200)
                    return self._repondre(404, {"erreur": "route inconnue"})

            do_GET = do_PUT = do_POST = _traiter

        self._httpd = ThreadingHTTPServer((ecoute, port), Gestionnaire)
        self.port = self._httpd.server_address[1]
        self.url = f"http://{ecoute}:{self.port}"
        self._fil = None

    def _ecrire(self, uuid: str) -> None:
        if self.dossier is None:
            return
        self.dossier.mkdir(parents=True, exist_ok=True)
        (self.dossier / f"{uuid}.json").write_text(json.dumps(self.vols[uuid], ensure_ascii=False), encoding="utf-8")

    def demarrer(self) -> "FauxServeur":
        self._fil = threading.Thread(target=self._httpd.serve_forever, name="faux-serveur", daemon=True)
        self._fil.start()
        return self

    def arreter(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()

    # --- aides pour les tests -------------------------------------------------------------------------------
    def echantillons(self, uuid: str) -> list[dict]:
        lots = self.vols[uuid]["lots"]
        return [e for n in sorted(lots) for e in lots[n]["echantillons"]]

    def evenements(self, uuid: str) -> list[dict]:
        lots = self.vols[uuid]["lots"]
        return [e for n in sorted(lots) for e in lots[n]["evenements"]]


def main(argv=None) -> int:
    analyseur = argparse.ArgumentParser(description="Faux serveur de réception Cockpit (essais)")
    analyseur.add_argument("--port", type=int, default=8198)
    analyseur.add_argument("--dossier", type=Path, default=None, help="écrit chaque vol en JSON dans ce dossier")
    analyseur.add_argument("--panne", type=int, default=0, help="répond 503 aux N premières requêtes")
    analyseur.add_argument("--ecoute", default="127.0.0.1", help="adresse d'écoute (défaut 127.0.0.1)")
    analyseur.add_argument("--duree", type=int, default=0, help="s'arrête seul après N secondes (0 : jamais)")
    arguments = analyseur.parse_args(argv)
    serveur = FauxServeur(arguments.port, arguments.dossier, arguments.panne, silencieux=False,
                          ecoute=arguments.ecoute).demarrer()
    fin = threading.Event()
    if arguments.duree > 0:
        minuteur = threading.Timer(arguments.duree, fin.set)
        minuteur.daemon = True
        minuteur.start()
    print(f"faux serveur Cockpit sur {arguments.ecoute}:{serveur.port} (Ctrl+C pour arrêter"
          f"{f', arrêt automatique dans {arguments.duree} s' if arguments.duree > 0 else ''})", flush=True)
    try:
        fin.wait()
    except KeyboardInterrupt:
        print("arrêt", flush=True)
    finally:
        serveur.arreter()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
