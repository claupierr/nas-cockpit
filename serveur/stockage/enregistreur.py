"""Base SQLite : dernier lancement connu de l'enregistreur Windows (une ligne JSON dans la table `meta`, hors compteur de version)."""

from __future__ import annotations

import json
import sqlite3

from .base import ecriture, maintenant_ms

CLE = "enregistreur_vu"


def noter_enregistreur(connexion: sqlite3.Connection, version: str) -> None:
    with ecriture(connexion):
        connexion.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (CLE, json.dumps({"date": maintenant_ms(), "version": version})))


def enregistreur_vu(connexion: sqlite3.Connection) -> dict | None:
    """{date (ms), version} du dernier lancement ; None si l'enregistreur ne s'est jamais présenté."""
    ligne = connexion.execute("SELECT valeur FROM meta WHERE cle = ?", (CLE,)).fetchone()
    return json.loads(ligne[0]) if ligne else None
