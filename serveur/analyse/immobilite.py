"""Session sans mouvement : l'avion n'a jamais réellement bougé (écrans de chargement de MSFS, changement de livrée dans le menu).

MSFS 2024 ouvre une session de simulation à chaque chargement : l'enregistreur en fait un vol, de quelques secondes à une
minute. Seules les POSITIONS disent si l'avion a bougé : pendant un chargement en vol, la vitesse affichée est figée à sa
valeur de départ (474 et 526 kt, F-18 du 15/12/2026) et l'avion est téléporté à sa place (1 675 m d'un coup). Relevé du
19/12/2026 : 0 m et 0 s de mouvement pour ces sessions, au moins 3 900 m et 82 s pour les vrais vols, y compris ceux qui
commencent ou finissent en l'air. Un roulage sans décollage bouge : il reste un vol.
"""

from __future__ import annotations

from typing import Sequence

from .outils import distance_m, nettoyer
from .parametres import DEFAUT, Parametres
from .sauts import detecter_sauts


def mouvement(echantillons: Sequence[dict], p: Parametres = DEFAUT) -> tuple[float, float]:
    """(mètres parcourus, secondes passées à bouger) d'après les positions, téléportations exclues."""
    s = nettoyer(echantillons)
    instants_saut = {x["t"] for x in detecter_sauts(s, p)}
    metres = secondes = 0.0
    for x, y in zip(s, s[1:]):
        if y["t"] in instants_saut:
            continue
        duree = (y["t"] - x["t"]) / 1000.0
        distance = distance_m(x["lat"], x["lng"], y["lat"], y["lng"])
        metres += distance
        if distance > p.mouvement_vitesse_min_ms * duree:
            secondes += duree
    return metres, secondes


def immobile(echantillons: Sequence[dict], p: Parametres = DEFAUT) -> bool:
    """Vrai si la session n'est pas un vol : moins de `mouvement_distance_min_m` parcourus, ou moins de `mouvement_duree_min_s`
    en mouvement. Sans échantillon : vrai (rien n'a bougé)."""
    metres, secondes = mouvement(echantillons, p)
    return metres < p.mouvement_distance_min_m or secondes < p.mouvement_duree_min_s
