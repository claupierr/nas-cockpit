"""Analyse d'un vol : sauts de position (téléportation, replacement après un crash)."""

from __future__ import annotations

from typing import Sequence

from .outils import _num, distance_m
from .parametres import KT_EN_MS, Parametres


# --- Sauts (téléportation, replacement après crash) -------------------------------------------------------

def detecter_sauts(a: Sequence[dict], p: Parametres) -> list[dict]:
    sauts = []
    for i in range(1, len(a)):
        x, y = a[i - 1], a[i]
        dt = (y["t"] - x["t"]) / 1000.0
        if dt <= 0:
            continue
        vitesse = max(_num(x.get("vs_sol")) or 0.0, _num(y.get("vs_sol")) or 0.0) * KT_EN_MS
        distance = distance_m(x["lat"], x["lng"], y["lat"], y["lng"])
        alt_x, alt_y = _num(x.get("alt_mer")), _num(y.get("alt_mer"))
        vz = max(abs(_num(x.get("vz")) or 0.0), abs(_num(y.get("vz")) or 0.0))
        delta_alt = abs(alt_y - alt_x) if alt_x is not None and alt_y is not None else 0.0
        trop_loin = distance > p.saut_facteur * vitesse * dt + p.saut_marge_m
        trop_haut = delta_alt > p.saut_alt_marge_ft + p.saut_facteur * vz / 60.0 * dt
        if trop_loin or trop_haut:
            sauts.append({"t": y["t"], "distance_m": round(distance, 1), "delta_alt_ft": round(delta_alt, 1)})
    return sauts
