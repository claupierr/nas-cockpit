"""Import de l'historique FsHub dans la base : construction de tous les vols du cache, sauvegarde de la base avant écriture.
Utilisé par `python serveur/importer_fshub.py importer`, par l'import et la mise à jour des aéroports de la page Paramètres et par `alleger.py`."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path

import configuration
import stockage
from sources.fshub import client as source_fshub
from sources.fshub import construction as fshub_import
from sources.fshub import traces as fshub_traces

PIECE_MIN_S_DEFAUT = 120.0
SAUVEGARDES_GARDEES = 3
journal = logging.getLogger("cockpit")


def sauvegarder_avant(base: Path, prefixe: str = "avant-import-fshub") -> Path:
    """Copie cohérente de la base (API de sauvegarde de SQLite, service en marche) avant toute écriture. Nom hors du motif des sauvegardes
    hebdomadaires : elle n'est jamais effacée par leur rotation."""
    cible = base.parent / "sauvegardes" / f"{prefixe}-{datetime.now():%Y-%m-%d-%H%M%S}.sqlite"
    cible.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(f"file:{base}?mode=ro", uri=True, timeout=60)
    destination = sqlite3.connect(cible)
    try:
        source.backup(destination)
        etat = destination.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        destination.close()
        source.close()
    if etat != "ok":
        cible.unlink(missing_ok=True)
        raise RuntimeError(f"sauvegarde défectueuse ({etat}) : rien n'est importé")
    return cible


def elaguer_sauvegardes(prefixe: str) -> None:
    """Garde les dernières copies faites sous ce préfixe par une tâche de la page Paramètres (les autres sauvegardes ne sont pas concernées)."""
    copies = sorted((configuration.BASE.parent / "sauvegardes").glob(f"{prefixe}-*.sqlite"))
    for vieille in copies[:-SAUVEGARDES_GARDEES]:
        vieille.unlink()
        journal.info("ancienne sauvegarde supprimée : %s", vieille.name)


def construire_tout(cache, piece_min_s: float, base=None, ignorer=frozenset()) -> tuple[list[tuple[int, list[dict]]], dict]:
    """Vols Cockpit de tout le cache (vols datés, avec trace), sauf les identifiants FsHub à `ignorer`. Renvoie ([(id FsHub, vols)], bilan)."""
    bilan = {"fshub": 0, "sans_date": 0, "ignores": 0, "sans_trace": 0, "decoupes": 0, "fantomes": 0, "fragments": 0, "vols": 0}
    resultat = []
    for vol in cache.lire_vols():
        if not source_fshub.a_importer(vol):
            bilan["sans_date"] += 1
            continue
        if vol["id"] in ignorer:
            bilan["ignores"] += 1
            continue
        geo = cache.lire_trace(vol["id"]) if cache.a_la_trace(vol["id"]) else None
        pts = fshub_traces.points(geo)
        if len(pts) < 2:
            bilan["sans_trace"] += 1
            continue
        vols = fshub_import.construire_vols(vol, geo, piece_min_s, base)
        troncons = fshub_traces.troncons(pts, vol.get("time"), piece_min_s)
        bilan["fshub"] += 1
        bilan["fantomes"] += sum(1 for t in troncons if t["statut"] == "fantome")
        bilan["fragments"] += sum(1 for v in vols if v["avion"]["fragment"])
        bilan["decoupes"] += 1 if len(troncons) > 1 else 0
        bilan["vols"] += len(vols)
        resultat.append((vol["id"], vols))
    return resultat, bilan


def chevauchements(connexion: sqlite3.Connection, produits: list[tuple[int, list[dict]]]) -> list[tuple[str, int]]:
    """Vols que l'enregistreur a captés au même moment qu'un vol FsHub, donc sans doute les mêmes : [(uuid Cockpit, id FsHub)]."""
    enregistres = connexion.execute("SELECT debut_utc, COALESCE(fin_utc, derniere_activite) AS fin, uuid FROM vols WHERE enregistreur != ?",
                                    (stockage.ENREGISTREUR_IMPORT,)).fetchall()
    return [(r["uuid"], fshub_id) for r in enregistres for fshub_id, vols in produits
            if any(v["debut_ms"] <= r["fin"] and r["debut_utc"] <= v["fin_ms"] for v in vols)]


def reimporter(connexion: sqlite3.Connection, base, prefixe_sauvegarde: str | None) -> int:
    """Reconstruit depuis le cache, sans réseau, les vols FsHub encore présents dans la base (aéroports, pistes, forme des données).
    Copie de la base avant d'écrire si `prefixe_sauvegarde` est donné (None : l'appelant l'a déjà faite). Renvoie leur nombre."""
    presents = {r[0] for r in connexion.execute("SELECT uuid FROM vols WHERE enregistreur = ?", (stockage.ENREGISTREUR_IMPORT,))}
    if not presents:
        return 0
    produits, _bilan = construire_tout(source_fshub.Cache(configuration.FSHUB), PIECE_MIN_S_DEFAUT, base)
    a_ecrire = [(fshub_id, [v for v in vols if v["uuid"] in presents]) for fshub_id, vols in produits]
    a_ecrire = [(fshub_id, vols) for fshub_id, vols in a_ecrire if vols]
    if not a_ecrire:
        return 0
    if prefixe_sauvegarde is not None:
        sauvegarder_avant(configuration.BASE, prefixe_sauvegarde)
    for fshub_id, vols in a_ecrire:
        # remplace tous les vols de ce vol FsHub par ceux qui étaient présents : un tronçon supprimé ne revient pas
        stockage.importer_vols(connexion, fshub_id, vols)
    return sum(len(vols) for _, vols in a_ecrire)
