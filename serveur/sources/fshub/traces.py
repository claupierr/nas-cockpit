"""Traces FsHub : lecture de la géométrie et mesures simples (distances, sauts). Module pur.

La trace d'un vol FsHub (`data.track` de /flight/{id}/geo) est une FeatureCollection GeoJSON : deux points (départ, arrivée) et une
ligne (le trajet) en [longitude, latitude], **sans altitude ni heure** (sources/fshub/client.py).
"""

import math
import statistics

KM_PAR_NM = 1.852
RAYON_TERRE_KM = 6371.0


def points(geo) -> list[list[float]]:
    """Points [longitude, latitude] de la ligne parcourue, dans l'ordre ; [] si le vol n'a pas de trace."""
    coords = []
    for entite in (((geo or {}).get("track") or {}).get("features") or []):
        geometrie = entite.get("geometry") or {}
        if geometrie.get("type") == "LineString":
            coords.extend(geometrie.get("coordinates") or [])
        elif geometrie.get("type") == "MultiLineString":
            for ligne in geometrie.get("coordinates") or []:
                coords.extend(ligne)
    return [[float(c[0]), float(c[1])] for c in coords
            if isinstance(c, (list, tuple)) and len(c) >= 2 and isinstance(c[0], (int, float)) and isinstance(c[1], (int, float))
            and not isinstance(c[0], bool) and -180 <= c[0] <= 180 and -90 <= c[1] <= 90]


def distance_km(a, b) -> float:
    """Grand cercle entre deux points [longitude, latitude]."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * RAYON_TERRE_KM * math.asin(min(1.0, math.sqrt(h)))


def ecarts_km(pts) -> list[float]:
    """Distance entre points consécutifs (len(pts) − 1 valeurs)."""
    return [distance_km(p, q) for p, q in zip(pts, pts[1:])]


def longueur_nm(pts) -> float:
    return sum(ecarts_km(pts)) / KM_PAR_NM


# Un SAUT n'est pas un écart grand en valeur absolue (un avion rapide, ou un simulateur accéléré, donne des écarts réguliers de
# 15 à 40 km) mais un écart ISOLÉ : sur les 693 vols de l'utilisateur, les vrais sauts (téléportation, vols collés bout à bout) font
# au moins 44 fois l'écart habituel de leurs voisins, les vols rapides au plus 16 fois. Règle : au moins SAUT_MIN_KM ET au moins
# SAUT_RAPPORT fois la médiane des écarts voisins (±VOISINS points : un saut isolé ne la déplace pas, et une trace entièrement rapide
# garde une médiane élevée), avec un plancher MEDIANE_MIN_KM.
SAUT_MIN_KM = 30.0
SAUT_RAPPORT = 20.0
VOISINS = 8
MEDIANE_MIN_KM = 0.5
FANTOME_KM = 1.0                # tronçon qui se déplace de moins que cela au total : un avion à l'arrêt, pas un vol
INTERVALLE_DEFAUT_S = 19.0      # FsHub enregistre un point toutes les 19 s environ (médiane 18,9 s sur 585 vols sans saut)


def sauts(pts) -> list[tuple[int, float]]:
    """Coupures de la trace : (i, km) quand le déplacement du point i au point i+1 est un saut (téléportation, ou deux vols que FsHub a
    collés bout à bout) : au moins SAUT_MIN_KM et SAUT_RAPPORT fois l'écart habituel des voisins."""
    ecarts = ecarts_km(pts)
    candidats = {i for i, km in enumerate(ecarts) if km >= SAUT_MIN_KM}
    resultat = []
    for i in sorted(candidats):
        voisins = [ecarts[j] for j in range(max(0, i - VOISINS), min(len(ecarts), i + VOISINS + 1)) if j != i]
        habituel = max(statistics.median(voisins) if voisins else 0.0, MEDIANE_MIN_KM)
        if ecarts[i] >= SAUT_RAPPORT * habituel:
            resultat.append((i, ecarts[i]))
    return resultat


def intervalle_s(duree_s, nb_points: int) -> float:
    """Intervalle estimé entre deux points : durée du vol ÷ (points − 1), borné à 10-30 s (FsHub échantillonne à intervalle régulier) ;
    19 s si la durée manque."""
    if isinstance(duree_s, (int, float)) and duree_s > 0 and nb_points > 1:
        return min(30.0, max(10.0, duree_s / (nb_points - 1)))
    return INTERVALLE_DEFAUT_S


def troncons(pts, duree_s=None, piece_min_s: float = 120.0) -> list[dict]:
    """Découpe une trace aux sauts. Chaque tronçon : `debut` et `fin` (indices inclus dans `pts`), `n` points, `longueur_km`, `duree_s`
    estimée ((n − 1) intervalles), `vitesse_kt` moyenne (None si la durée est nulle) et `statut` :
      fantome : se déplace de moins de FANTOME_KM au total (avion à l'arrêt : pas un vol, à écarter) ;
      court   : dure moins de `piece_min_s` ;
      garde   : tronçon retenu."""
    if not pts:
        return []
    dt = intervalle_s(duree_s, len(pts))
    coupures = [i for i, _ in sauts(pts)]
    bornes = [0] + [i + 1 for i in coupures] + [len(pts)]
    resultat = []
    for debut, suite in zip(bornes, bornes[1:]):
        morceau = pts[debut:suite]
        longueur = sum(ecarts_km(morceau))
        duree = (len(morceau) - 1) * dt
        statut = "fantome" if longueur < FANTOME_KM else "court" if duree < piece_min_s else "garde"
        resultat.append({"debut": debut, "fin": suite - 1, "n": len(morceau), "longueur_km": longueur, "duree_s": duree,
                         "vitesse_kt": (longueur / KM_PAR_NM) / (duree / 3600) if duree > 0 else None, "statut": statut})
    return resultat


def resume_ecarts(pts) -> dict:
    """Médiane et maximum des écarts entre points consécutifs, en km (pour calibrer le seuil de saut)."""
    ecarts = ecarts_km(pts)
    return {"mediane_km": statistics.median(ecarts) if ecarts else 0.0, "max_km": max(ecarts, default=0.0)}
