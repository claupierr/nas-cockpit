"""Analyse d'un vol : phases (parking, roulage, décollage, montée, croisière, descente, approche, atterrissage)."""

from __future__ import annotations

import bisect
from typing import Sequence

from .outils import _num
from .parametres import Parametres


# --- Phases ---------------------------------------------------------------------------------------------

def _serie_1hz(a: Sequence[dict]) -> list[dict]:
    serie: list[dict] = []
    derniere = None
    for x in a:
        seconde = x["t"] // 1000
        if seconde != derniere:
            serie.append(x)
            derniere = seconde
        else:
            serie[-1] = x
    return serie


def _vz_lisse(serie: Sequence[dict], p: Parametres) -> list[float]:
    temps = [x["t"] for x in serie]
    somme = [0.0]
    for x in serie:
        somme.append(somme[-1] + (_num(x.get("vz")) or 0.0))
    demi = int(p.lissage_s * 500)
    lisse = []
    for i, t in enumerate(temps):
        lo = bisect.bisect_left(temps, t - demi)
        hi = bisect.bisect_right(temps, t + demi)
        lisse.append((somme[hi] - somme[lo]) / max(1, hi - lo))
    return lisse


def calculer_phases(a: Sequence[dict], decollages: Sequence[dict], atterrissages: Sequence[dict],
                    p: Parametres) -> list[dict]:
    if len(a) < 2:
        return []
    serie = _serie_1hz(a)
    lisse = _vz_lisse(serie, p)
    vrais_atterr = [x for x in atterrissages if x["type"] in ("atterrissage", "touch_and_go")]
    course = [(d["t_debut_course"], d["t_fin"]) for d in decollages]
    roulage_atterr = [(x["t"], x["t_fin_roulage"]) for x in vrais_atterr]
    premier_decollage = decollages[0]["t_debut_course"] if decollages else None
    etiquettes: list[str] = []
    for i, x in enumerate(serie):
        t = x["t"]
        sol = x.get("sol")
        vs = _num(x.get("vs_sol")) or 0.0
        if any(d0 <= t <= d1 for d0, d1 in course):
            etiquettes.append("decollage")
            continue
        if any(c0 <= t <= c1 for c0, c1 in roulage_atterr):
            etiquettes.append("atterrissage")
            continue
        if sol is not False:
            apres_atterrissage = any(t > x2["t_fin_roulage"] for x2 in vrais_atterr)
            if apres_atterrissage:
                etiquettes.append("arrivee")
            elif premier_decollage is not None and t >= premier_decollage:
                etiquettes.append("roulage")
            else:
                etiquettes.append("parking" if vs < p.parking_kt else "roulage")
            continue
        alt = _num(x.get("alt_sol")) or 0.0
        approche = any(0 < x2["t"] - t <= p.approche_max_s * 1000 for x2 in vrais_atterr) \
            and alt < p.approche_alt_ft and lisse[i] <= p.taux_montee_fpm
        if approche:
            etiquettes.append("approche")
        elif lisse[i] > p.taux_montee_fpm:
            etiquettes.append("montee")
        elif lisse[i] < -p.taux_montee_fpm:
            etiquettes.append("descente")
        else:
            etiquettes.append("croisiere")
    # suites de même étiquette ; une suite trop courte est absorbée par la précédente
    suites: list[list] = []
    for x, etiquette in zip(serie, etiquettes):
        if suites and suites[-1][0] == etiquette:
            suites[-1][2] = x["t"]
        else:
            suites.append([etiquette, x["t"], x["t"]])
    fusion: list[list] = []
    for etiquette, debut, fin in suites:
        if fusion and (fin - debut) < p.phase_min_s * 1000 and etiquette not in ("decollage", "atterrissage"):
            fusion[-1][2] = fin
        elif fusion and fusion[-1][0] == etiquette:
            fusion[-1][2] = fin
        else:
            fusion.append([etiquette, debut, fin])
    return [{"phase": e, "debut": d, "fin": f} for e, d, f in fusion]
