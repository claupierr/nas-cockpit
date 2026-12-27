"""Base SQLite : lecture des vols (liste, détail, échantillons) et suppression."""

from __future__ import annotations

import json
import sqlite3
import zlib
import aeronefs

from .base import _nouvelle_version, ecriture
from .importes import noter_suppression


# --- Lecture --------------------------------------------------------------------------------------------

def identifiant(connexion: sqlite3.Connection, uuid: str) -> int | None:
    ligne = connexion.execute("SELECT id FROM vols WHERE uuid = ?", (uuid,)).fetchone()
    return None if ligne is None else ligne["id"]


def echantillons_evenements(connexion: sqlite3.Connection, vol_id: int) -> tuple[list[dict], list[dict]]:
    """Échantillons et événements du vol, dans l'ordre des lots."""
    echantillons: list[dict] = []
    evenements: list[dict] = []
    for ligne in connexion.execute("SELECT contenu FROM lots WHERE vol_id = ? ORDER BY numero", (vol_id,)):
        lot = json.loads(zlib.decompress(ligne["contenu"]))
        echantillons.extend(lot["echantillons"])
        evenements.extend(lot["evenements"])
    return echantillons, evenements


def _analyse(ligne) -> dict | None:
    if ligne["analyse_version"] is None:
        return None
    return {"version": ligne["analyse_version"], "calculee_le": ligne["analyse_le"],
            "resultat": None if ligne["analyse_resultat"] is None else json.loads(ligne["analyse_resultat"]),
            "erreur": ligne["analyse_erreur"]}


_SELECTION = ("SELECT v.*, a.version AS analyse_version, a.calculee_le AS analyse_le, a.resultat AS analyse_resultat, "
              "a.erreur AS analyse_erreur, (SELECT COUNT(*) FROM lots WHERE vol_id = v.id) AS nb_lots, "
              "(SELECT COALESCE(SUM(nb_echantillons), 0) FROM lots WHERE vol_id = v.id) AS nb_echantillons "
              "FROM vols v LEFT JOIN analyses a ON a.vol_id = v.id")


def _vol(ligne) -> dict:
    return {"uuid": ligne["uuid"], "simulateur": ligne["simulateur"], "enregistreur": ligne["enregistreur"],
            "debut_utc": ligne["debut_utc"], "fin_utc": ligne["fin_utc"], "statut": ligne["statut"],
            "cause_fin": ligne["cause_fin"], "lots_annonces": ligne["lots_annonces"],
            "avion": json.loads(ligne["avion"]), "aeronef": aeronefs.classer(json.loads(ligne["avion"])), "recu_le": ligne["recu_le"],
            "derniere_activite": ligne["derniere_activite"], "nb_lots": ligne["nb_lots"],
            "nb_echantillons": ligne["nb_echantillons"], "analyse": _analyse(ligne)}


def lister(connexion: sqlite3.Connection, limite: int = 200) -> list[dict]:
    """Vols du plus récent au plus ancien, avec un résumé d'analyse léger."""
    vols = []
    for ligne in connexion.execute(_SELECTION + " ORDER BY v.debut_utc DESC LIMIT ?", (limite,)):
        vol = _vol(ligne)
        analyse = vol.pop("analyse")
        resultat = analyse and analyse["resultat"]
        vol["analyse"] = "absente" if analyse is None else ("erreur" if analyse["erreur"] else "ok")
        if resultat:
            resume = resultat["resume"]
            atterrissages = [x for x in resultat["atterrissages"] if x["type"] in ("atterrissage", "touch_and_go")]
            vol["resume"] = {cle: resume.get(cle) for cle in (
                "duree_vol_s", "duree_active_s", "duree_totale_s", "duree_pause_s", "distance_nm", "alt_mer_max_ft",
                "vitesse_sol_max_kt", "nb_decollages", "nb_atterrissages", "debut_position", "fin_position", "depart", "arrivee",
                "debut_en_vol", "fin_en_vol")}
            vol["atterrissages"] = [{cle: x.get(cle) for cle in ("t", "type", "vz_contact", "g", "violent", "crash")}
                                    for x in resultat["atterrissages"]]
            vol["decollages"] = [{"t": x["t"]} for x in resultat["decollages"]]
            vol["dernier_atterrissage"] = (
                {cle: atterrissages[-1].get(cle) for cle in ("t", "type", "vz_contact", "g", "violent")}
                if atterrissages else None)
        vols.append(vol)
    return vols


def detail(connexion: sqlite3.Connection, uuid: str) -> dict | None:
    ligne = connexion.execute(_SELECTION + " WHERE v.uuid = ?", (uuid,)).fetchone()
    return None if ligne is None else _vol(ligne)


def supprimer(connexion: sqlite3.Connection, uuid: str) -> bool:
    with ecriture(connexion):
        noter_suppression(connexion, uuid)
        supprime = connexion.execute("DELETE FROM vols WHERE uuid = ?", (uuid,)).rowcount > 0
        if supprime:
            _nouvelle_version(connexion)
    return supprime
