"""Aides communes aux tests : exécution d'un scénario complet avec horloge fausse, lecture du tampon."""

import logging
import threading
from dataclasses import replace
from pathlib import Path

from cockpit_enr.boucle import Enregistreur
from cockpit_enr.config import Configuration
from cockpit_enr.tampon import Tampon
from outils.faux_simulateur import HorlogeFausse, Segment, SimulateurAbsent, SimulateurScenario, brut_base

logging.getLogger("cockpit").setLevel(logging.CRITICAL)  # les tests ne polluent pas la sortie

EN_VOL = {"sol": 0.0, "alt_sol": 600.0, "alt_mer": 680.0, "vs_sol": 90.0, "vz": 0.0}


def executer(scenarios, dossier, **reglages):
    """Joue un ou plusieurs scénarios (un par connexion) puis arrête. Renvoie (tampon, enregistreur, horloge)."""
    config = replace(Configuration(), dossier_tampon=Path(dossier) / "tampon", **reglages)
    tampon = Tampon(config.dossier_tampon)
    horloge = HorlogeFausse()
    arret = threading.Event()
    restants = list(scenarios)

    def creer():
        if restants:
            scenario = restants.pop(0)
            if scenario is None:           # MSFS pas encore lancé pour cette tentative de connexion
                return SimulateurAbsent()
            return SimulateurScenario(horloge, scenario, apres="perte")
        arret.set()
        return SimulateurAbsent()

    enregistreur = Enregistreur(config, tampon, creer, horloge)
    enregistreur.executer(arret)
    return tampon, enregistreur, horloge


def echantillons(tampon, vol):
    """Échantillons d'un vol, dans l'ordre des lots (fichiers `lot-*.json` ou déjà `.envoye`)."""
    lots = sorted(chemin for chemin in vol.dossier.iterdir() if chemin.name.startswith("lot-"))
    return [e for chemin in lots for e in tampon.lire_json(chemin)["echantillons"]]


def evenements(tampon, vol):
    lots = sorted(chemin for chemin in vol.dossier.iterdir() if chemin.name.startswith("lot-"))
    return [e for chemin in lots for e in tampon.lire_json(chemin)["evenements"]]


def fin(tampon, vol):
    return tampon.lire_json(vol.dossier / "fin.json")


__all__ = ["EN_VOL", "Segment", "brut_base", "echantillons", "evenements", "executer", "fin"]
