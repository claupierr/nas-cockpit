"""Emplacements des données : variable d'environnement, sinon `.env` du projet, sinon `data/`. Rien à régler pour une installation normale.

Lus au démarrage. Tous les autres réglages se font dans la page Paramètres (reglages_application.py).
"""

import os
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
WEB = RACINE / "web"


def _lire_env(chemin: Path) -> dict[str, str]:
    valeurs: dict[str, str] = {}
    if not chemin.is_file():
        return valeurs
    for numero, ligne in enumerate(chemin.read_text(encoding="utf-8").splitlines(), 1):
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        cle, signe, valeur = ligne.partition("=")
        if not signe:
            raise ValueError(f"{chemin}, ligne {numero} : « CLE=valeur » attendu")
        valeurs[cle.strip()] = valeur.strip().strip("'\"")
    return valeurs


_ENV = _lire_env(RACINE / ".env")


def _valeur(cle: str, defaut: str) -> str:
    return os.environ.get(cle, _ENV.get(cle, defaut))


BASE = Path(_valeur("COCKPIT_BASE", str(RACINE / "data" / "cockpit.sqlite")))

# Données OurAirports (aéroports et pistes) : airports.csv et runways.csv, téléchargés par `python serveur/ourairports.py telecharger`
OURAIRPORTS = Path(_valeur("COCKPIT_OURAIRPORTS", str(RACINE / "data" / "ourairports")))
# Adresse des fichiers OurAirports ({} : airports ou runways) ; vide : celle d'ourairports.URL (les tests en donnent une locale)
OURAIRPORTS_URL = _valeur("COCKPIT_OURAIRPORTS_URL", "")
# Cache de l'historique FsHub (page Paramètres, importer_fshub.py) : relu, sans réseau, quand les aéroports sont mis à jour
FSHUB = Path(_valeur("COCKPIT_FSHUB", str(RACINE / "data" / "fshub")))
# Adresse de l'API FsHub ; vide : celle de sources/fshub/client.py (les tests en donnent une locale)
FSHUB_URL = _valeur("COCKPIT_FSHUB_URL", "")
# Clé FsHub : dans le dossier privé que systemd donne au service (`StateDirectory` : /var/lib/cockpit, hors du projet et de ses
# sauvegardes) ; sans systemd (Docker, lancement à la main), à côté de la base.
COFFRE = Path(_valeur("COCKPIT_COFFRE", str(Path(os.environ.get("STATE_DIRECTORY") or BASE.parent) / "secrets.json")))
