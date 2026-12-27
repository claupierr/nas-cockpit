"""Base SQLite : analyses et données dérivées (trace, série, fenêtres), vols à (ré)analyser."""

from __future__ import annotations

import json
import sqlite3
import zlib

from .base import ENREGISTREUR_IMPORT, _json, _nouvelle_version, ecriture, maintenant_ms


# --- Analyses -------------------------------------------------------------------------------------------

def enregistrer_analyse(connexion: sqlite3.Connection, vol_id: int, version_analyse: int, resultat: dict | None,
                        erreur: str | None, derives: dict | None = None) -> None:
    """L'analyse et ses dérivés (trace, série, fenêtres) sont écrits ensemble : jamais l'un sans l'autre. Les genres
    absents de `derives` sont supprimés (une trace qui n'existe plus ne doit pas survivre à un recalcul)."""
    with ecriture(connexion):
        connexion.execute(
            "INSERT INTO analyses (vol_id, version, calculee_le, resultat, erreur) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (vol_id) DO UPDATE SET version = excluded.version, calculee_le = excluded.calculee_le, "
            "resultat = excluded.resultat, erreur = excluded.erreur",
            (vol_id, version_analyse, maintenant_ms(), None if resultat is None else _json(resultat), erreur))
        if derives is not None:
            connexion.execute("DELETE FROM derives WHERE vol_id = ?", (vol_id,))
            for genre, objet in derives.items():
                connexion.execute("INSERT INTO derives (vol_id, genre, contenu) VALUES (?, ?, ?)",
                                  (vol_id, genre, zlib.compress(_json(objet).encode("utf-8"), 6)))
        _nouvelle_version(connexion)


def derive(connexion: sqlite3.Connection, vol_id: int, genre: str):
    """Un dérivé décompressé, ou None."""
    ligne = connexion.execute("SELECT contenu FROM derives WHERE vol_id = ? AND genre = ?", (vol_id, genre)).fetchone()
    return None if ligne is None else json.loads(zlib.decompress(ligne["contenu"]))


def traces(connexion: sqlite3.Connection, niveau: int) -> list[dict]:
    """Traces de tous les vols clos, au niveau de détail demandé (0 : large, 3 : tous les points)."""
    resultat = []
    for ligne in connexion.execute(
            "SELECT v.uuid, d.contenu FROM derives d JOIN vols v ON v.id = d.vol_id WHERE d.genre = 'traces' "
            "ORDER BY v.debut_utc"):
        trace = json.loads(zlib.decompress(ligne["contenu"]))
        resultat.append({"uuid": ligne["uuid"], "emprise": trace["emprise"], "lignes": trace["niveaux"][niveau]})
    return resultat


def a_analyser(connexion: sqlite3.Connection, version_analyse: int) -> list[int]:
    """Vols clos sans analyse, avec une analyse en erreur, ou analysés par une version plus ancienne. Les vols importés de FsHub n'ont
    pas de lots : leur analyse est construite à l'import, jamais recalculée."""
    return [ligne["id"] for ligne in connexion.execute(
        "SELECT v.id FROM vols v LEFT JOIN analyses a ON a.vol_id = v.id "
        "WHERE v.statut != 'ouvert' AND v.enregistreur != ? AND (a.vol_id IS NULL OR a.resultat IS NULL OR a.version < ? "
        "OR NOT EXISTS (SELECT 1 FROM derives d WHERE d.vol_id = v.id AND d.genre = 'serie')) "
        "ORDER BY v.debut_utc", (ENREGISTREUR_IMPORT, version_analyse))]


def tous_les_clos(connexion: sqlite3.Connection) -> list[int]:
    """Vols clos dont l'analyse se recalcule depuis les lots (donc pas les vols importés, qui n'en ont pas)."""
    return [ligne["id"] for ligne in connexion.execute(
        "SELECT id FROM vols WHERE statut != 'ouvert' AND enregistreur != ? ORDER BY debut_utc", (ENREGISTREUR_IMPORT,))]
