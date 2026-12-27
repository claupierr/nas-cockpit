"""Base SQLite : réglages d'interface (une ligne JSON dans la table `meta`, hors compteur de version)."""

from __future__ import annotations

import json
import sqlite3
import reglages

from .base import ecriture


# --- Réglages d'interface (module `reglages`) : une ligne JSON dans `meta`, hors compteur de version ---------------

def lire_reglages(connexion: sqlite3.Connection) -> dict:
    ligne = connexion.execute("SELECT valeur FROM meta WHERE cle = 'reglages'").fetchone()
    return reglages.fusionner(json.loads(ligne[0]) if ligne else {})


def modifier_reglages(connexion: sqlite3.Connection, modifications: dict) -> dict:
    """Lecture et écriture dans une même transaction : deux appareils qui changent des réglages différents au même
    moment ne s'écrasent pas. ValueError (réglage inconnu ou invalide) : rien n'est enregistré."""
    with ecriture(connexion):
        nouveaux = lire_reglages(connexion)
        for cle, valeur in modifications.items():
            nouveaux[cle] = reglages.verifier(cle, valeur)
        connexion.execute("INSERT OR REPLACE INTO meta VALUES ('reglages', ?)", (json.dumps(nouveaux),))
    return nouveaux
