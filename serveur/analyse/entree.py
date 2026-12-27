"""Analyse d'un vol : point d'entrée (analyser, analyser_complet), qui enchaîne nettoyage, pauses, sauts, contacts, phases et résumé."""

from __future__ import annotations

from dataclasses import asdict
from typing import Sequence

from .contacts import detecter_contacts
from .outils import nettoyer
from .parametres import DEFAUT, Parametres, VERSION_ANALYSE
from .pauses import detecter_pauses
from .phases import calculer_phases
from .resume import _resume
from .sauts import detecter_sauts


# --- Point d'entrée ---------------------------------------------------------------------------------------

def analyser_complet(echantillons: Sequence[dict], p: Parametres = DEFAUT) -> tuple[dict, list[dict]]:
    """Le résultat de l'analyse ET les échantillons actifs (hors pauses) sur lesquels il porte : `derives.py` s'en sert
    pour la trace et les profils, sans refaire la détection des pauses."""
    s = nettoyer(echantillons)
    base = {"version": VERSION_ANALYSE, "parametres": asdict(p)}
    if len(s) < 2:
        return ({**base, "vide": True, "resume": {"nb_echantillons": len(s)}, "pauses": [], "sauts": [],
                 "decollages": [], "atterrissages": [], "phases": []}, [])
    en_pause, pauses = detecter_pauses(s, p)
    a = [x for x, enpause in zip(s, en_pause) if not enpause]
    if len(a) < 2:
        return ({**base, "vide": True, "resume": {"nb_echantillons": len(s)}, "pauses": pauses, "sauts": [],
                 "decollages": [], "atterrissages": [], "phases": []}, [])
    sauts = detecter_sauts(a, p)
    decollages, atterrissages, tranches, qualifies = detecter_contacts(a, sauts, p)
    return ({
        **base, "vide": False,
        "resume": _resume(s, a, pauses, sauts, qualifies, decollages, atterrissages, p),
        "pauses": pauses, "sauts": sauts, "decollages": decollages, "atterrissages": atterrissages,
        "phases": calculer_phases(a, decollages, atterrissages, p),
    }, a)


def analyser(echantillons: Sequence[dict], p: Parametres = DEFAUT) -> dict:
    return analyser_complet(echantillons, p)[0]
