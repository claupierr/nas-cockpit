"""Analyse d'un vol : outils communs (nombres sûrs, distance, nettoyage des échantillons)."""

from __future__ import annotations

import math
from typing import Any, Sequence

from .parametres import RAYON_TERRE_M


# --- Outils ---------------------------------------------------------------------------------------------

def _num(valeur: Any) -> float | None:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
        return None
    return float(valeur)


def _r(valeur: Any, decimales: int = 1) -> float | None:
    n = _num(valeur)
    return None if n is None else round(n, decimales)


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * RAYON_TERRE_M * math.asin(math.sqrt(a))


def direction(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Direction du premier point vers le second, en degrés depuis le nord vrai (0 à 360) ; points proches."""
    dx = math.radians((lng2 - lng1 + 180) % 360 - 180) * math.cos(math.radians((lat1 + lat2) / 2))
    return math.degrees(math.atan2(dx, math.radians(lat2 - lat1))) % 360


def nettoyer(echantillons: Sequence[dict]) -> list[dict]:
    """Triés par heure, sans doublon d'heure, avec une position."""
    gardes = [x for x in echantillons if isinstance(x, dict) and isinstance(x.get("t"), int)
              and _num(x.get("lat")) is not None and _num(x.get("lng")) is not None]
    gardes.sort(key=lambda x: x["t"])
    resultat: list[dict] = []
    dernier = None
    for x in gardes:
        if x["t"] != dernier:
            resultat.append(x)
            dernier = x["t"]
    return resultat
