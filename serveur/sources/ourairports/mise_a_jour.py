"""Mise à jour des aéroports et pistes, lancée depuis la page Paramètres : téléchargement d'OurAirports, puis recalcul de tout ce qui
en dépend — analyses des vols enregistrés par Cockpit, vols importés de FsHub reconstruits depuis leur cache (sans réseau).

La tâche tourne dans un fil (tache_de_fond.py) ; la page relit l'état toutes les 2 s. Un téléchargement qui échoue ne touche à rien
(écriture atomique des fichiers) ; la base est sauvegardée avant de réécrire les vols importés. Seuls les vols importés encore présents
sont réécrits : un vol supprimé de la base ne revient pas.
"""

from __future__ import annotations

import logging

import configuration
from sources import ourairports
from sources.fshub import importation
import stockage
import traitement
from tache_de_fond import Tache

journal = logging.getLogger("cockpit")
ETAPES = {"telechargement": "Téléchargement d'OurAirports", "chargement": "Lecture des fichiers",
          "vols": "Analyses des vols enregistrés", "fshub": "Vols importés de FsHub"}
PREFIXE_SAUVEGARDE = "avant-maj-aeroports"


def _fichiers() -> dict:
    sortie = {}
    for nom in ourairports.FICHIERS:
        chemin = configuration.OURAIRPORTS / f"{nom}.csv"
        sortie[nom] = {"date": int(chemin.stat().st_mtime * 1000), "taille": chemin.stat().st_size} if chemin.is_file() else None
    return sortie


def etat() -> dict:
    """Fichiers, base chargée et tâche : ce que montre la page Paramètres."""
    chargee, base = traitement.aeroports_charges()
    return {"fichiers": _fichiers(), "chargee": chargee,
            "aeroports": len(base.aeroports) if base else None, "pistes": sum(len(a.brutes) for a in base.aeroports) if base else None,
            "tache": TACHE.etat()}


def message(bilan: dict) -> str:
    texte = (f"Aéroports à jour : {bilan['aeroports']:,} aéroports, {bilan['pistes']:,} pistes. "
             f"{bilan['analyses']} vol(s) enregistré(s) réanalysé(s), {bilan['importes']} vol(s) FsHub mis à jour.").replace(",", " ")
    if bilan["echecs"]:
        texte += f" {bilan['echecs']} analyse(s) en échec (voir le journal du service)."
    return texte


def executer(etape=lambda _nom: None) -> dict:
    """Les quatre étapes, dans l'ordre ; une exception arrête tout (rien n'est réécrit si le téléchargement échoue)."""
    etape("telechargement")
    ourairports.telecharger(configuration.OURAIRPORTS, journal=journal.info, url=configuration.OURAIRPORTS_URL or ourairports.URL)
    etape("chargement")
    base = ourairports.charger(configuration.OURAIRPORTS)
    traitement.remplacer_aeroports(base)
    connexion = stockage.ouvrir(configuration.BASE)
    try:
        etape("vols")
        reussies, echecs = traitement.reanalyser(connexion, tous=True)
        etape("fshub")
        importes = importation.reimporter(connexion, base, PREFIXE_SAUVEGARDE)
        importation.elaguer_sauvegardes(PREFIXE_SAUVEGARDE)
    finally:
        connexion.close()
    return {"aeroports": len(base.aeroports), "pistes": sum(len(a.brutes) for a in base.aeroports),
            "analyses": reussies, "echecs": echecs, "importes": importes}



TACHE = Tache("Mise à jour des aéroports", ETAPES, lambda tache: executer(tache.etape), message)
