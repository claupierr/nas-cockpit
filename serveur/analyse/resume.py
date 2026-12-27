"""Analyse d'un vol : résumé (durées, distance, maximums, vol commencé ou fini en l'air)."""

from __future__ import annotations

from typing import Sequence

from .outils import _num, _r, distance_m
from .parametres import NM_EN_M, Parametres


# --- Résumé ---------------------------------------------------------------------------------------------

def _duree_chevauchement(debut: int, fin: int, pauses: Sequence[dict]) -> int:
    perdu = 0
    for pause in pauses:
        perdu += max(0, min(fin, pause["fin"]) - max(debut, pause["debut"]))
    return perdu


def _resume(s, a, pauses, sauts, qualifies, decollages, atterrissages, p: Parametres) -> dict:
    debut, fin = s[0]["t"], s[-1]["t"]
    duree_pause = sum(_duree_chevauchement(debut, fin, [x]) for x in pauses)
    duree_vol = 0
    for i_s, i_e in qualifies:
        t0 = a[i_s]["t"]
        t1 = a[i_e + 1]["t"] if i_e + 1 < len(a) else a[i_e]["t"]
        duree_vol += (t1 - t0) - _duree_chevauchement(t0, t1, pauses)
    instants_saut = {x["t"] for x in sauts}
    distance = 0.0
    dernier = None
    for x in a:
        if x["t"] in instants_saut:
            dernier = x
            continue
        if dernier is None:
            dernier = x
        elif x["t"] - dernier["t"] >= 1000:
            distance += distance_m(dernier["lat"], dernier["lng"], x["lat"], x["lng"])
            dernier = x
    def maxi(cle):
        valeurs = [_num(x.get(cle)) for x in a if _num(x.get(cle)) is not None]
        return round(max(valeurs), 1) if valeurs else None
    etats_sol = [x["sol"] for x in a if x.get("sol") in (True, False)]
    return {
        "nb_echantillons": len(s), "debut": debut, "fin": fin,
        "duree_totale_s": round((fin - debut) / 1000.0, 1), "duree_pause_s": round(duree_pause / 1000.0, 1),
        "duree_active_s": round((fin - debut - duree_pause) / 1000.0, 1), "duree_vol_s": round(duree_vol / 1000.0, 1),
        "distance_nm": round(distance / NM_EN_M, 2), "alt_mer_max_ft": maxi("alt_mer"), "alt_sol_max_ft": maxi("alt_sol"),
        "vitesse_sol_max_kt": maxi("vs_sol"),
        # MSFS lance souvent un vol déjà en l'air, et on peut le quitter sans atterrir
        "debut_en_vol": bool(etats_sol) and etats_sol[0] is False, "fin_en_vol": bool(etats_sol) and etats_sol[-1] is False,
        "nb_decollages": len(decollages),
        "nb_atterrissages": sum(1 for x in atterrissages if x["type"] in ("atterrissage", "touch_and_go")),
        "debut_position": {"lat": _r(s[0]["lat"], 6), "lng": _r(s[0]["lng"], 6)},
        "fin_position": {"lat": _r(s[-1]["lat"], 6), "lng": _r(s[-1]["lng"], 6)},
    }
