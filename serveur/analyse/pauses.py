"""Analyse d'un vol : pauses (drapeau de l'enregistreur, ou mesures figées alors que l'avion devrait bouger)."""

from __future__ import annotations

from typing import Sequence

from .outils import _num
from .parametres import Parametres


# --- Pauses ---------------------------------------------------------------------------------------------

def _cle_figee(x: dict) -> tuple:
    return (x.get("lat"), x.get("lng"), x.get("alt_mer"), x.get("vz"), x.get("g"))


def _devrait_bouger(x: dict) -> bool:
    return (_num(x.get("vs_sol")) or 0) > 5 or (_num(x.get("alt_sol")) or 0) > 20 or abs(_num(x.get("vz")) or 0) > 50


def detecter_pauses(s: Sequence[dict], p: Parametres) -> tuple[list[bool], list[dict]]:
    """Intervalles de pause [début, fin[ (drapeau de l'enregistreur, ou mesures figées alors que l'avion devrait
    bouger ; `fin` = heure du premier échantillon qui n'est plus en pause) et un booléen par échantillon."""
    n = len(s)
    intervalles: list[list] = []
    i = 0
    while i < n:
        if s[i].get("pause") is True:
            j = i
            while j + 1 < n and s[j + 1].get("pause") is True:
                j += 1
            intervalles.append([s[i]["t"], s[j + 1]["t"] if j + 1 < n else s[j]["t"] + 1, "drapeau"])
            i = j + 1
        else:
            i += 1
    i = 0
    while i < n:
        j = i
        cle = _cle_figee(s[i])
        while j + 1 < n and _cle_figee(s[j + 1]) == cle:
            j += 1
        if s[j]["t"] - s[i]["t"] >= p.fige_min_s * 1000 and _devrait_bouger(s[i]) and s[i].get("pause") is not True:
            intervalles.append([s[i]["t"], s[j + 1]["t"] if j + 1 < n else s[j]["t"] + 1, "fige"])
        i = j + 1
    intervalles.sort()
    fusion: list[list] = []
    for debut, fin, origine in intervalles:
        if fusion and debut <= fusion[-1][1]:
            fusion[-1][1] = max(fusion[-1][1], fin)
            if origine not in fusion[-1][2]:
                fusion[-1][2] += "+" + origine
        else:
            fusion.append([debut, fin, origine])
    en_pause = [False] * n
    k = 0
    for i, x in enumerate(s):
        while k < len(fusion) and fusion[k][1] <= x["t"]:   # intervalle entièrement passé
            k += 1
        en_pause[i] = k < len(fusion) and fusion[k][0] <= x["t"]
    return en_pause, [{"debut": d, "fin": f, "origine": o} for d, f, o in fusion]
