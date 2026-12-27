"""Import FsHub lancé depuis la page Paramètres : télécharge la liste des vols et les traces manquantes, puis ajoute les vols que la base n'a pas.

Contrairement à `importer_fshub.py importer`, qui reconstruit tout, il n'ajoute que du nouveau : un vol FsHub déjà importé n'est pas réécrit,
un vol supprimé dans Cockpit ne revient pas, un vol que l'enregistreur a déjà capturé (même moment) est laissé de côté. La base est copiée
avant d'écrire. Interrompu, il reprend où il en était : les traces reçues restent en cache.
"""

from __future__ import annotations

import logging

import configuration
import stockage
import traitement
from sources.fshub import client as source_fshub
from sources.fshub import compte, importation
from tache_de_fond import Tache

PREFIXE_SAUVEGARDE = "avant-maj-fshub"
journal = logging.getLogger("cockpit")


def executer(tache: Tache) -> dict:
    client, pilote = compte.ouvrir()
    cache = source_fshub.Cache(configuration.FSHUB)
    connexion = stockage.ouvrir(configuration.BASE)
    try:
        tache.etape("liste")
        source_fshub.telecharger(client, cache, pilote, journal=journal.debug,
                                 progres=lambda fait, total: tache.etape("traces", fait, total))
        tache.etape("import")
        base = traitement.base_aeroports()
        produits, bilan = importation.construire_tout(cache, importation.PIECE_MIN_S_DEFAUT, base,
                                                      ignorer=stockage.fshub_connus(connexion))
        doubles = {fshub_id for _, fshub_id in importation.chevauchements(connexion, produits)}
        a_ecrire = [(fshub_id, vols) for fshub_id, vols in produits if vols and fshub_id not in doubles]
        if a_ecrire:
            importation.sauvegarder_avant(configuration.BASE, PREFIXE_SAUVEGARDE)
        for n, (fshub_id, vols) in enumerate(a_ecrire, 1):
            stockage.importer_vols(connexion, fshub_id, vols)
            tache.etape("import", n, len(a_ecrire))
        importation.elaguer_sauvegardes(PREFIXE_SAUVEGARDE)
    finally:
        connexion.close()
    return {"importes": sum(len(vols) for _, vols in a_ecrire), "deja": bilan["ignores"], "enregistres": len(doubles),
            "sans_trace": bilan["sans_trace"], "sans_date": bilan["sans_date"], "aeroports": base is not None}


def message(bilan: dict) -> str:
    n = bilan["importes"]
    texte = "Aucun nouveau vol FsHub à importer" if n == 0 else f"{n} vol{'s' if n > 1 else ''} FsHub importé{'s' if n > 1 else ''}"
    details = [f"{bilan[cle]} {nom}" for cle, nom in (("deja", "déjà traités"), ("enregistres", "déjà enregistrés par Cockpit"),
                                                     ("sans_date", "sans date"), ("sans_trace", "sans trace")) if bilan[cle]]
    texte += f" ({', '.join(details)})." if details else "."
    if n and not bilan["aeroports"]:
        texte += " Pour voir les noms des aéroports, lancez la mise à jour de l'onglet Aéroports."
    return texte


TACHE = Tache("Import FsHub", {"liste": "Liste des vols", "traces": "Traces des vols", "import": "Ajout au carnet"}, executer, message)
