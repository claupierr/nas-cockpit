"""Base SQLite : réécriture des lots déjà enregistrés au format réduit (reception.alleger), pour la commande alleger.py."""

from __future__ import annotations

import json
import sqlite3
import zlib

import reception

from .base import ENREGISTREUR_IMPORT, _json, _nouvelle_version, ecriture


def vols_enregistres(connexion: sqlite3.Connection) -> list[sqlite3.Row]:
    """Vols reçus de l'enregistreur (pas les vols importés, qui n'ont pas de lots), du plus ancien au plus récent."""
    return connexion.execute("SELECT id, uuid, statut, debut_utc, avion FROM vols WHERE enregistreur != ? ORDER BY debut_utc",
                             (ENREGISTREUR_IMPORT,)).fetchall()


def lots_allegeables(connexion: sqlite3.Connection, vol_id: int) -> tuple[list[tuple[int, dict]], int, int]:
    """([(numéro, lot allégé)] des lots qui changeraient, taille compressée actuelle du vol, taille après)."""
    a_reecrire, avant, apres = [], 0, 0
    for ligne in connexion.execute("SELECT numero, contenu FROM lots WHERE vol_id = ? ORDER BY numero", (vol_id,)):
        lot = json.loads(zlib.decompress(ligne["contenu"]))
        allege = reception.alleger(lot)
        avant += len(ligne["contenu"])
        if allege == lot:
            apres += len(ligne["contenu"])
            continue
        apres += len(_compresser(allege))
        a_reecrire.append((ligne["numero"], allege))
    return a_reecrire, avant, apres


def alleger_vol(connexion: sqlite3.Connection, vol_id: int, lots: list[tuple[int, dict]], avion: dict) -> None:
    """Remplace en une transaction les lots donnés (contenu et empreinte : un renvoi de l'enregistreur reste reconnu) et
    l'avion de l'en-tête."""
    with ecriture(connexion):
        for numero, lot in lots:
            connexion.execute("UPDATE lots SET contenu = ?, empreinte = ? WHERE vol_id = ? AND numero = ?",
                              (_compresser(lot), reception.empreinte(lot), vol_id, numero))
        connexion.execute("UPDATE vols SET avion = ? WHERE id = ?", (_json(avion), vol_id))
        _nouvelle_version(connexion)


def importes_a_alleger(connexion: sqlite3.Connection) -> int:
    """Vols FsHub dont l'analyse porte encore les mesures abandonnées (TAS maximale au résumé, même vide)."""
    return connexion.execute("SELECT COUNT(*) FROM vols v JOIN analyses a ON a.vol_id = v.id "
                             "WHERE v.enregistreur = ? AND json_type(a.resultat, '$.resume.tas_max_kt') IS NOT NULL",
                             (ENREGISTREUR_IMPORT,)).fetchone()[0]


def _compresser(lot: dict) -> bytes:
    return zlib.compress(_json(lot).encode("utf-8"), 6)
