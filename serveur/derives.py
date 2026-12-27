"""Données dérivées d'un vol pour l'affichage : trace simplifiée (carte), série à 1 Hz (profils), fenêtres à pleine
cadence autour de chaque décollage et atterrissage (détail du contact).

Module PUR comme le paquet `analyse` : il reçoit les échantillons ACTIFS (hors pauses) et le résultat de l'analyse, et
renvoie des structures JSON. Tout se recalcule avec l'analyse (`traitement.analyser_vol`) ; rien n'est lu de la base.
Les colonnes sont stockées par tableaux (un par mesure) : plus compact qu'une liste d'objets, directement tracé.
"""

from __future__ import annotations

import math
from typing import Sequence

import geometrie

# (clé de l'échantillon, décimales conservées) : ce que les profils et la carte colorée utilisent
COLONNES = (("alt_mer", 1), ("alt_sol", 1), ("vs_sol", 1), ("vz", 0), ("g", 2))
# détail d'un contact : plus fin, sans position (la carte n'en a pas besoin)
COLONNES_CONTACT = (("alt_sol", 1), ("vz", 1), ("g", 2), ("vs_sol", 1))
DEMI_FENETRE_MS = 4_000
FENETRES_MAX = 12
PAS_TRACE_MS = 1_000
KT_EN_MS = 0.514444


def _valeur(x: dict, cle: str, decimales: int):
    v = x.get(cle)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return round(v, decimales) if decimales else int(round(v))


def _sol(x: dict):
    return None if x.get("sol") is None else int(bool(x["sol"]))


def echantillonner(a: Sequence[dict], pas_ms: int = 1000) -> list[dict]:
    """À pas régulier : le premier échantillon, puis à chaque fois le premier situé au moins 90 % de `pas_ms` après le
    précédent retenu. La tolérance de 10 % compte : en cadence lente les échantillons sont espacés de 999 ms et non de
    1 000, et sans elle un sur deux serait écarté. (Un échantillon par seconde CALENDAIRE laisserait, lui, jusqu'à
    presque 2 s entre deux retenus au passage de la cadence rapide à la cadence lente.)"""
    retenus: list[dict] = []
    prochain = None
    for x in a:
        if prochain is None or x["t"] >= prochain:
            retenus.append(x)
            prochain = x["t"] + pas_ms * 0.9
    return retenus


def serie(a: Sequence[dict], pas_ms: int = 1000) -> dict:
    """Colonnes à 1 Hz. `t` en millisecondes depuis le premier échantillon retenu."""
    if not a:
        return {"debut": None, "t": []}
    retenus = echantillonner(a, pas_ms)
    debut = retenus[0]["t"]
    colonnes: dict = {"debut": debut, "t": [x["t"] - debut for x in retenus],
                      "lat": [round(x["lat"], 5) for x in retenus], "lng": [round(x["lng"], 5) for x in retenus],
                      "sol": [_sol(x) for x in retenus]}
    for cle, decimales in COLONNES:
        colonnes[cle] = [_valeur(x, cle, decimales) for x in retenus]
    return colonnes


def _fenetre(a: Sequence[dict], temps: Sequence[int], t_ref: int, type_: str, indice: int) -> dict:
    import bisect
    debut = bisect.bisect_left(temps, t_ref - DEMI_FENETRE_MS)
    fin = bisect.bisect_right(temps, t_ref + DEMI_FENETRE_MS)
    morceau = a[debut:fin]
    colonnes: dict = {"t": [x["t"] - t_ref for x in morceau], "sol": [_sol(x) for x in morceau]}
    for cle, decimales in COLONNES_CONTACT:
        colonnes[cle] = [_valeur(x, cle, decimales) for x in morceau]
    return {"type": type_, "indice": indice, "t_ref": t_ref, "colonnes": colonnes}


def fenetres(a: Sequence[dict], decollages: Sequence[dict], atterrissages: Sequence[dict]) -> list[dict]:
    """±4 s à pleine cadence autour de chaque décollage et de chaque atterrissage (rebonds compris : un contact violent
    se lit mieux qu'il ne se décrit)."""
    if not a:
        return []
    temps = [x["t"] for x in a]
    resultat = [_fenetre(a, temps, d["t"], "decollage", i) for i, d in enumerate(decollages)]
    resultat += [_fenetre(a, temps, x["t"], "atterrissage", i) for i, x in enumerate(atterrissages)]
    return sorted(resultat, key=lambda f: f["t_ref"])[:FENETRES_MAX]


def ecart_max_m(a: Sequence[dict]) -> float:
    """Distance entre deux points au-delà de laquelle la trace est coupée : 500 m, ou deux fois le pas parcouru à la vitesse
    maximale du vol. Au-delà de 970 kt, un avion fait plus de 500 m par seconde : sa trace entière disparaissait."""
    vitesse = max((v for v in (_valeur(x, "vs_sol", 1) for x in a) if v is not None), default=0.0)
    return max(geometrie.ECART_MAX_M, 2 * vitesse * KT_EN_MS * PAS_TRACE_MS / 1000)


def traces(a: Sequence[dict]) -> dict | None:
    """Trace simplifiée en quatre niveaux, coupée aux sauts (`ecart_max_m`) ; None sans trace utilisable."""
    construite = geometrie.construire([(x["lat"], x["lng"]) for x in echantillonner(a, PAS_TRACE_MS)], ecart_max_m(a))
    if construite is None:
        return None
    emprise, niveaux = construite
    return {"emprise": [round(v, 5) for v in emprise], "niveaux": niveaux}


def calculer(actifs: Sequence[dict], resultat: dict) -> dict[str, object]:
    """Tous les dérivés d'un vol, par genre. `serie` est toujours présent (vide s'il n'y a rien à afficher) : c'est
    la marque que le vol a été traité."""
    derives: dict[str, object] = {"serie": serie(actifs)}
    derives["fenetres"] = fenetres(actifs, resultat["decollages"], resultat["atterrissages"])
    trace = traces(actifs)
    if trace is not None:
        derives["traces"] = trace
    return derives
