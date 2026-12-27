"""Charge les vols réels de MSFS 2024 gardés dans tests/donnees dans un serveur Cockpit (essais, captures d'écran).

    python tests/charger_demo.py http://127.0.0.1:8197

Chaque vol reçoit un nouvel identifiant : le script peut être relancé sans conflit. Les vols exportés ouverts (sans fin) sont
clos par une fin synthétique pour être analysés comme des vols terminés.
"""

import json
import sys
import urllib.request
import uuid

from aides import vol_reel

VOLS = ("toulouse", "rebond_violent", "ile_de_re", "lyon_corbas")


def requete(methode, url, corps):
    demande = urllib.request.Request(url, data=json.dumps(corps).encode(), method=methode, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(demande, timeout=30) as reponse:
        return json.load(reponse)


def envoyer(serveur: str, vol: tuple) -> tuple[str, str]:
    """Un vol (forme de aides.vol_reel) envoyé comme par l'enregistreur → (identifiant, état de l'analyse ou « ecarte »)."""
    entete, echantillons, _, fin, lots = vol
    identifiant = str(uuid.uuid4())
    requete("PUT", f"{serveur}/api/vols/{identifiant}", entete)
    for numero in sorted(lots, key=int):
        requete("PUT", f"{serveur}/api/vols/{identifiant}/lots/{numero}", lots[numero])
    fin = fin or {"lots": len(lots), "fin_utc": echantillons[-1]["t"], "cause": "sim_stop"}
    return identifiant, requete("POST", f"{serveur}/api/vols/{identifiant}/fin", fin)["analyse"]


def charger(serveur: str) -> list[str]:
    identifiants = []
    for nom in VOLS:
        identifiant, analyse = envoyer(serveur, vol_reel(nom))
        print(f"{nom:16s} {identifiant[:8]}  analyse {analyse}")
        identifiants.append(identifiant)
    return identifiants


if __name__ == "__main__":
    charger(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8102")
