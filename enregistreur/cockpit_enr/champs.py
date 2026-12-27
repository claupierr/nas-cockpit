"""Valeurs SimConnect brutes -> unités du format d'échange.

Seules les mesures que Cockpit garde sont lues (depuis la version 0.2.0) : position, altitude, hauteur sol, vitesse sol, taux
vertical, g, contact au sol. Altitudes en pieds, vitesses en nœuds et en pieds par minute arrivent déjà dans ces unités ;
les booléens arrivent en flottants, les chaînes en bytes (sondes du 22/11/2026).
Une mesure absente reste `None` : on n'invente rien.
"""

from __future__ import annotations

import math
from typing import Any, Mapping


def nombre(valeur: Any) -> float | None:
    """Flottant fini, sinon None (les booléens Python ne sont pas des mesures)."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    return float(valeur) if math.isfinite(valeur) else None


def booleen(valeur: Any) -> bool | None:
    n = nombre(valeur)
    return None if n is None else n >= 0.5


def texte(valeur: Any) -> str | None:
    """Chaîne SimConnect (bytes) décodée ; vide -> None."""
    if isinstance(valeur, bytes):
        valeur = valeur.decode("utf-8", errors="replace")
    if not isinstance(valeur, str):
        return None
    valeur = valeur.replace("\x00", "").strip()
    return valeur or None


def _sans_zero_negatif(x: float) -> float:
    return 0.0 if x == 0 else x


def _arrondi(valeur: Any, decimales: int) -> float | None:
    n = nombre(valeur)
    return None if n is None else _sans_zero_negatif(round(n, decimales))


def lecture_valide(brut: Mapping[str, Any]) -> bool:
    """Position plausible, hauteur sol connue, avion identifié : sinon ce n'est pas un vol en cours."""
    lat, lng, alt_sol = nombre(brut.get("lat")), nombre(brut.get("lng")), nombre(brut.get("alt_sol"))
    if lat is None or lng is None or alt_sol is None:
        return False
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0) or (lat == 0.0 and lng == 0.0):
        return False
    return texte(brut.get("titre")) is not None


def extraire_avion(brut: Mapping[str, Any]) -> dict:
    return {
        "titre": texte(brut.get("titre")),
        "modele_brut": texte(brut.get("modele")),
        "immatriculation": texte(brut.get("immatriculation")),
        "compagnie": texte(brut.get("compagnie")),
        "numero_vol": texte(brut.get("numero_vol")),
    }


def construire_echantillon(brut: Mapping[str, Any], t_ms: int, pause: bool) -> dict:
    """Un échantillon du lot (section 4)."""
    return {
        "t": t_ms,
        "lat": _arrondi(brut.get("lat"), 6),
        "lng": _arrondi(brut.get("lng"), 6),
        "alt_mer": _arrondi(brut.get("alt_mer"), 1),
        "alt_sol": _arrondi(brut.get("alt_sol"), 1),
        "vs_sol": _arrondi(brut.get("vs_sol"), 1),
        "vz": _arrondi(brut.get("vz"), 1),
        "g": _arrondi(brut.get("g"), 2),
        "sol": booleen(brut.get("sol")),
        "pause": bool(pause),
    }
