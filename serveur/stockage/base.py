"""Base SQLite de Cockpit : schéma et migration, ouverture, transactions d'écriture, compteur de version des listes."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


VERSION_SCHEMA = 2

SCHEMA = """
CREATE TABLE meta (cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
CREATE TABLE vols (
    id INTEGER PRIMARY KEY,
    uuid TEXT NOT NULL UNIQUE,
    simulateur TEXT NOT NULL,
    enregistreur TEXT NOT NULL,
    debut_utc INTEGER NOT NULL,
    fin_utc INTEGER,
    statut TEXT NOT NULL CHECK (statut IN ('ouvert', 'termine', 'interrompu')),
    cause_fin TEXT,
    lots_annonces INTEGER,
    avion TEXT NOT NULL,
    recu_le INTEGER NOT NULL,
    derniere_activite INTEGER NOT NULL);
CREATE INDEX vols_debut ON vols (debut_utc);
CREATE TABLE lots (
    vol_id INTEGER NOT NULL REFERENCES vols (id) ON DELETE CASCADE,
    numero INTEGER NOT NULL,
    empreinte TEXT NOT NULL,
    nb_echantillons INTEGER NOT NULL,
    contenu BLOB NOT NULL,
    PRIMARY KEY (vol_id, numero));
CREATE TABLE analyses (
    vol_id INTEGER PRIMARY KEY REFERENCES vols (id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    calculee_le INTEGER NOT NULL,
    resultat TEXT,
    erreur TEXT);
CREATE TABLE derives (
    vol_id INTEGER NOT NULL REFERENCES vols (id) ON DELETE CASCADE,
    genre TEXT NOT NULL,
    contenu BLOB NOT NULL,
    PRIMARY KEY (vol_id, genre));
"""

# v1 → v2 : données dérivées de l'affichage (trace, série à 1 Hz, fenêtres de contact), recalculées avec l'analyse
MIGRATION_V2 = SCHEMA[SCHEMA.index("CREATE TABLE derives"):]


class Introuvable(LookupError):
    """Vol inconnu (en-tête jamais reçu)."""


class Conflit(Exception):
    """Contenu incompatible avec ce qui est déjà enregistré."""

    def __init__(self, message: str, manquants: list[int] | None = None):
        super().__init__(message)
        self.manquants = manquants


def maintenant_ms() -> int:
    return time.time_ns() // 1_000_000


def ouvrir(chemin: Path) -> sqlite3.Connection:
    """Connexion utilisable depuis un autre fil que celui qui l'a ouverte (une requête à la fois)."""
    connexion = sqlite3.connect(chemin, timeout=15, check_same_thread=False)
    connexion.row_factory = sqlite3.Row
    connexion.execute("PRAGMA foreign_keys = ON")
    return connexion


def initialiser(chemin: Path) -> None:
    """Crée la base au premier démarrage ; refuse une base d'un schéma plus récent."""
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    connexion = ouvrir(chemin)
    try:
        version = connexion.execute("PRAGMA user_version").fetchone()[0]
        if version > VERSION_SCHEMA:
            raise RuntimeError(f"Base au schéma v{version}, plus récent que ce code (v{VERSION_SCHEMA})")
        if version == VERSION_SCHEMA:
            return
        if version == 1:
            with connexion:
                connexion.executescript("BEGIN;" + MIGRATION_V2)
                connexion.execute("PRAGMA user_version = 2")
            return
        connexion.execute("PRAGMA journal_mode = DELETE")
        with connexion:
            connexion.executescript("BEGIN;" + SCHEMA)
            connexion.execute("INSERT INTO meta VALUES ('version', '0')")
            connexion.execute(f"PRAGMA user_version = {VERSION_SCHEMA}")
    finally:
        connexion.close()


@contextmanager
def ecriture(connexion: sqlite3.Connection):
    """Transaction d'écriture : verrou pris dès le début, annulation complète en cas d'erreur."""
    connexion.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        connexion.rollback()
        raise
    else:
        connexion.commit()


def version(connexion: sqlite3.Connection) -> int:
    """Compteur incrémenté à chaque écriture de vol : étiquette de cache des listes."""
    return int(connexion.execute("SELECT valeur FROM meta WHERE cle = 'version'").fetchone()[0])


def _nouvelle_version(connexion: sqlite3.Connection) -> None:
    connexion.execute("UPDATE meta SET valeur = CAST(valeur AS INTEGER) + 1 WHERE cle = 'version'")


ENREGISTREUR_IMPORT = "import-fshub"       # vols importés de FsHub (sources/fshub/construction.py) : sans lots, analyse construite à l'import


def _json(objet) -> str:
    return json.dumps(objet, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
