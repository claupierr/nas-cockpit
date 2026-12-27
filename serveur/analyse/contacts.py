"""Analyse d'un vol : décollages et atterrissages (premier contact après un vrai vol, rebonds, touch-and-go, taux et g au toucher D10 et D11)."""

from __future__ import annotations

import bisect
from typing import Sequence

from .outils import _num, _r, direction, distance_m
from .parametres import Parametres


# --- Contacts : décollages et atterrissages ---------------------------------------------------------------

def _tranches_air(a: Sequence[dict]) -> list[tuple[int, int]]:
    tranches: list[tuple[int, int]] = []
    debut = None
    for i, x in enumerate(a):
        sol = x.get("sol")
        if sol is False:
            if debut is None:
                debut = i
        elif sol is True and debut is not None:
            tranches.append((debut, i - 1))
            debut = None
    if debut is not None:
        tranches.append((debut, len(a) - 1))
    return tranches


def _qualifie(a: Sequence[dict], i_debut: int, i_fin: int, p: Parametres) -> bool:
    if a[i_fin]["t"] - a[i_debut]["t"] < p.air_min_s * 1000:
        return False
    return max((_num(x.get("alt_sol")) or 0.0 for x in a[i_debut:i_fin + 1]), default=0.0) >= p.air_alt_min_ft


def _debut_sol(a: Sequence[dict], i: int) -> int:
    """Indice du premier échantillon de la suite ininterrompue de `sol` vrai qui précède l'indice i."""
    j = i - 1
    while j >= 0 and a[j].get("sol") is True:
        j -= 1
    return j + 1


def _envol(a: Sequence[dict], i_air: int, p: Parametres) -> tuple[int, int]:
    """(indice de l'envol, indice du début de la course au sol qui le précède) pour la tranche en l'air qui commence à i_air.
    Les battements de `sol` à l'envol (roue qui frotte : 55 ms en l'air puis 28 ms au sol, Corvalis du 29/11/2026) font
    partie de l'envol : tant que la tranche en l'air précédente commence moins de `envol_battement_max_s` avant i_air,
    l'envol recule à son début."""
    envol = i_air
    debut = _debut_sol(a, envol)
    while debut > 0 and a[debut - 1].get("sol") is False:
        k = debut - 1
        while k > 0 and a[k - 1].get("sol") is False:
            k -= 1
        if a[i_air]["t"] - a[k]["t"] >= p.envol_battement_max_s * 1000:
            break
        envol, debut = k, _debut_sol(a, k)
    return envol, debut


def _sol_avant_envol_ms(a: Sequence[dict], i_air: int, p: Parametres) -> int:
    envol, debut = _envol(a, i_air, p)
    return a[envol]["t"] - a[debut]["t"]


def route(a: Sequence[dict], temps: Sequence[int], debut: int, fin: int, p: Parametres) -> float | None:
    """Direction suivie au sol entre les instants `debut` et `fin` (première et dernière positions de l'intervalle), ou None
    si l'avion s'est trop peu déplacé. Sert à reconnaître la piste : un avion en crabe suit l'axe, pas son cap."""
    i, j = bisect.bisect_left(temps, debut), bisect.bisect_right(temps, fin) - 1
    if j <= i:
        return None
    x, y = a[i], a[j]
    if distance_m(x["lat"], x["lng"], y["lat"], y["lng"]) < p.route_distance_min_m:
        return None
    return round(direction(x["lat"], x["lng"], y["lat"], y["lng"]), 1)


def _position(x: dict) -> dict:
    return {"lat": _r(x.get("lat"), 6), "lng": _r(x.get("lng"), 6), "alt_mer": _r(x.get("alt_mer"))}


def _decollage(a, temps, i_air: int, p: Parametres) -> dict:
    i_air, debut_sol = _envol(a, i_air, p)
    x = a[i_air]
    # début de course : début de la dernière suite à `course_debut_kt` ou plus avant l'envol, cherché en REMONTANT depuis
    # l'envol (en avançant, un arrêt complet après un atterrissage donnait le roulage de cet atterrissage : 29/11/2026)
    i_course = i_air
    while i_course > debut_sol and (_num(a[i_course - 1].get("vs_sol")) or 0.0) >= p.course_debut_kt:
        i_course -= 1
    fin_decollage = next((y["t"] for y in a[i_air:] if (_num(y.get("alt_sol")) or 0.0) >= p.decollage_fin_alt_ft),
                         x["t"] + 30_000)
    return {
        "t": x["t"], "t_debut_course": a[i_course]["t"], "t_fin": fin_decollage,
        "route": route(a, temps, a[i_course]["t"], x["t"], p), "vs_sol": _r(x.get("vs_sol")), **_position(x),
    }


def _atterrissage(a, temps, c: int, qualifies, sauts, p: Parametres) -> dict:
    x = a[c]
    t_c = x["t"]
    n = len(a)
    # durée de la suite de `sol` vrai qui commence au contact, et rebonds dans la fenêtre de confirmation
    j = c
    while j + 1 < n and a[j + 1].get("sol") is True:
        j += 1
    duree_sol_ms = a[j]["t"] - t_c
    rebonds = 0
    precedent = True
    for y in a[c:]:
        if y["t"] - t_c > p.confirmation_s * 1000:
            break
        if y.get("sol") is False and precedent:
            rebonds += 1
        if y.get("sol") in (True, False):
            precedent = y["sol"] is True
    # que devient l'avion ensuite ?
    suivant = next(((i_s, i_e) for i_s, i_e in qualifies if i_s > c), None)
    type_ = "atterrissage"
    if suivant is not None:
        if _sol_avant_envol_ms(a, suivant[0], p) < p.sol_avant_decollage_min_s * 1000:
            type_ = "rebond"        # reparti en l'air presque aussitôt : l'avion vole encore, ce n'est pas un atterrissage
        elif a[suivant[0]]["t"] - t_c <= p.touch_and_go_max_s * 1000:
            type_ = "touch_and_go"
    fenetre_g = [y for y in a[c:] if y["t"] - t_c <= 1000]
    g_max_1s = max((_num(y.get("g")) or 0.0 for y in fenetre_g), default=0.0)
    vz_contact = _num(x.get("vz"))
    violent = (vz_contact is not None and vz_contact <= p.violent_vz_ft_min) or g_max_1s >= p.violent_g
    crash = violent and any(t_c <= s["t"] <= t_c + p.saut_fenetre_s * 1000 for s in sauts)
    avant = a[c - 1]
    if p.atterrissage_g == "contact":
        g = _num(x.get("g"))
    elif p.atterrissage_g == "max_300ms":
        g = max((_num(y.get("g")) or 0.0 for y in a[c:] if y["t"] - t_c <= 300), default=None)
    elif p.atterrissage_g == "avant":
        g = _num(avant.get("g"))
    else:   # 'moyenne' : proche de ce que FsHub et LRM affichent, qui lisent le simulateur à quelques hertz seulement
        valeurs = [_num(y.get("g")) for y in a if -p.g_fenetre_avant_ms <= y["t"] - t_c <= p.g_fenetre_apres_ms]
        valeurs = [v for v in valeurs if v is not None]
        g = sum(valeurs) / len(valeurs) if valeurs else _num(avant.get("g"))
    # fin du roulage d'atterrissage : première seconde où la vitesse sol repasse sous le seuil
    limite = suivant[0] if suivant is not None else n
    fin_roulage = next((y["t"] for y in a[c:limite] if y.get("sol") is True
                        and (_num(y.get("vs_sol")) or 0.0) < p.roulage_rapide_kt), a[limite - 1]["t"])
    return {
        "t": t_c, "type": type_, "violent": violent, "crash": crash, "rebonds": rebonds,
        "vz_contact": _r(vz_contact), "g": _r(g, 2), "g_max_1s": _r(g_max_1s, 2),
        "route": route(a, temps, t_c - p.route_avant_ms, t_c + p.route_apres_ms, p), "vs_sol": _r(x.get("vs_sol")),
        "duree_sol_s": round(duree_sol_ms / 1000.0, 1), "t_fin_roulage": fin_roulage, **_position(x),
    }


def detecter_contacts(a: Sequence[dict], sauts: Sequence[dict], p: Parametres):
    temps = [x["t"] for x in a]
    tranches = _tranches_air(a)
    qualifies = [(i_s, i_e) for i_s, i_e in tranches if _qualifie(a, i_s, i_e, p)]
    decollages, atterrissages = [], []
    for i_s, i_e in qualifies:
        if i_s > 0 and a[i_s - 1].get("sol") is True:
            if _sol_avant_envol_ms(a, i_s, p) >= p.sol_avant_decollage_min_s * 1000:
                decollages.append(_decollage(a, temps, i_s, p))
        if i_e < len(a) - 1 and a[i_e + 1].get("sol") is True:
            atterrissages.append(_atterrissage(a, temps, i_e + 1, qualifies, sauts, p))
    return decollages, atterrissages, tranches, qualifies
