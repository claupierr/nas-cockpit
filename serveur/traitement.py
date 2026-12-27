"""Chaînage base ↔ analyse : analyser un vol clos, recalculer, clore les vols restés ouverts.

Une analyse qui échoue n'empêche jamais de clore un vol : l'erreur est journalisée en entier et gardée dans la base
(`analyses.erreur`), le vol reste lisible, et `reanalyser.py` la refera après correction du code.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import traceback

import analyse
import configuration
import derives
from sources import ourairports
import stockage

journal = logging.getLogger("cockpit")

_verrou_aeroports = threading.Lock()
_aeroports: dict = {}          # {"base": Base | None} une fois chargée


def base_aeroports() -> ourairports.Base | None:
    """Base OurAirports (chargée une seule fois, environ 3 s), ou None si ses fichiers manquent : les analyses se font alors sans aéroport ni piste,
    et la raison est journalisée (`python serveur/ourairports.py telecharger`). Un fichier présent mais illisible est une vraie erreur : elle remonte."""
    with _verrou_aeroports:
        if "base" not in _aeroports:
            try:
                _aeroports["base"] = ourairports.charger(configuration.OURAIRPORTS)
            except FileNotFoundError as erreur:
                journal.warning("OurAirports absent (%s) : aucun aéroport ni piste ne sera reconnu. Lancer : python serveur/ourairports.py telecharger", erreur)
                _aeroports["base"] = None
        return _aeroports["base"]


def aeroports_charges() -> tuple[bool, ourairports.Base | None]:
    """(chargée, base) sans attendre : une page d'état ne doit pas patienter derrière le chargement en cours."""
    base = _aeroports.get("base")
    return "base" in _aeroports, base


def remplacer_aeroports(base: ourairports.Base) -> None:
    """Base fraîchement chargée (mise à jour d'OurAirports) : les analyses suivantes l'utilisent."""
    with _verrou_aeroports:
        _aeroports["base"] = base


def precharger_aeroports() -> threading.Thread:
    """Charge la base OurAirports en arrière-plan : le service répond tout de suite, la première analyse n'attend que le reste du chargement."""
    fil = threading.Thread(target=base_aeroports, name="aeroports", daemon=True)
    fil.start()
    return fil


def analyser_et_situer(echantillons) -> dict:
    """Analyse d'un vol (sans base de données) avec ses aéroports et pistes : ce que `reanalyser.py --fichier` imprime."""
    resultat = analyse.analyser(echantillons)
    _enrichir(resultat)
    return resultat


def _enrichir(resultat: dict) -> None:
    base = base_aeroports()
    if base is not None:
        ourairports.enrichir(resultat, base)


def analyser_vol(connexion: sqlite3.Connection, vol_id: int) -> bool:
    """Calcule et enregistre l'analyse d'un vol. Vrai si elle a réussi."""
    echantillons, _ = stockage.echantillons_evenements(connexion, vol_id)
    try:
        resultat, actifs = analyse.analyser_complet(echantillons)
        _enrichir(resultat)
        derives_du_vol = derives.calculer(actifs, resultat)
    except Exception:  # bug d'analyse ou de dérivés : trace complète au journal, message court dans la base
        detail = traceback.format_exc()
        journal.error("analyse du vol %s en échec :\n%s", vol_id, detail)
        stockage.enregistrer_analyse(connexion, vol_id, analyse.VERSION_ANALYSE, None, detail[-2000:])
        return False
    stockage.enregistrer_analyse(connexion, vol_id, analyse.VERSION_ANALYSE, resultat, None, derives_du_vol)
    return True


def apres_fin(connexion: sqlite3.Connection, uuid: str, vol_id: int, statut: str) -> str:
    """Suite de la fin d'un vol reçue de l'enregistreur. Une session où l'avion n'a jamais réellement bougé (écrans de chargement,
    changement de livrée) n'est pas un vol : elle est supprimée, et le journal le dit ('ecarte'). Sinon l'analyse est
    calculée si le vol vient d'être clos ou n'en a pas encore : 'ok', 'erreur', ou None (rien à refaire). Une fin renvoyée
    pour un vol déjà écarté n'arrive jamais ici : le vol n'existe plus (404, puis `rejets/` côté enregistreur, sans perte)."""
    echantillons, _ = stockage.echantillons_evenements(connexion, vol_id)
    if analyse.immobile(echantillons):
        stockage.supprimer(connexion, uuid)
        journal.info("vol %s : avion immobile pendant toute la session (%d échantillon(s)), écarté", uuid[:8], len(echantillons))
        return "ecarte"
    if statut == "termine" or stockage.detail(connexion, uuid)["analyse"] is None:
        return "ok" if analyser_vol(connexion, vol_id) else "erreur"
    return None


def derives_a_la_volee(connexion: sqlite3.Connection, vol_id: int) -> dict:
    """Dérivés d'un vol encore OUVERT (pas d'analyse stockée) : calculés à la demande, jamais enregistrés. Permet de
    voir un vol en cours ; le résultat définitif est celui de la clôture."""
    echantillons, _ = stockage.echantillons_evenements(connexion, vol_id)
    resultat, actifs = analyse.analyser_complet(echantillons)
    _enrichir(resultat)
    return {**derives.calculer(actifs, resultat), "analyse": resultat}


def reanalyser(connexion: sqlite3.Connection, tous: bool = False) -> tuple[int, int]:
    """Recalcule les analyses absentes ou d'une version ancienne (toutes si `tous`). Renvoie (réussies, échecs)."""
    identifiants = stockage.tous_les_clos(connexion) if tous else stockage.a_analyser(connexion, analyse.VERSION_ANALYSE)
    reussies = sum(1 for vol_id in identifiants if analyser_vol(connexion, vol_id))
    return reussies, len(identifiants) - reussies


def cloturer_inactifs(connexion: sqlite3.Connection, delai_ms: int, maintenant: int | None = None) -> int:
    """Clôt (statut `interrompu`) les vols ouverts sans lot depuis `delai_ms` et les analyse. Renvoie leur nombre."""
    maintenant = stockage.maintenant_ms() if maintenant is None else maintenant
    vols = stockage.inactifs(connexion, maintenant - delai_ms)
    for vol in vols:
        stockage.cloturer_inactif(connexion, vol["id"])
        analyser_vol(connexion, vol["id"])
        journal.warning("vol %s : aucun lot depuis plus de %d min, clos (interrompu)", vol["uuid"][:8], delai_ms // 60000)
    return len(vols)
