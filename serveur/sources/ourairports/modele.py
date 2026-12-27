"""OurAirports : constantes, aéroports, pistes et extrémités (lecture des lignes CSV), géométrie locale et mesure d'un point sur une piste."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field


URL = "https://davidmegginson.github.io/ourairports-data/{}.csv"
FICHIERS = ("airports", "runways")
FT_PAR_M = 3.28084
RAYON_TERRE_M = 6_371_000.0
CASE_DEG = 0.25                       # grille de recherche : environ 28 km de côté
TYPES_IGNORES = {"closed", "balloonport"}
RANG_TYPE = {"large_airport": 0, "medium_airport": 1, "small_airport": 2, "seaplane_base": 3, "heliport": 4}

# Reconnaissance d'une piste à partir d'un point (toucher des roues ou envol) et d'un cap vrai
RAYON_AEROPORT_KM = 6.0               # au-delà, aucun aéroport n'est associé au point
RAYON_AEROPORT_ATTENDU_KM = 20.0      # même chose quand l'aéroport est donné (FsHub) : on le préfère s'il est proche
ECART_CAP_MAX = 30.0                  # écart maximal entre le cap de l'avion et celui de la piste
MARGE_AVANT_M = 450.0                 # un point peut précéder le seuil (toucher très court, envol depuis un parking en bout de piste)
MARGE_APRES_M = 450.0
ECART_AXE_MAX_M = 150.0               # au-delà, le point n'est pas sur cette piste


@dataclass(frozen=True)
class Extremite:
    ident: str
    lat: float | None
    lng: float | None
    cap: float | None                 # cap vrai (°)
    decale_ft: float                  # seuil décalé : distance entre l'extrémité de la piste et le seuil d'atterrissage


@dataclass(frozen=True)
class Piste:
    longueur_ft: float | None
    largeur_ft: float | None
    surface: str
    fermee: bool
    a: Extremite
    b: Extremite

    @property
    def avec_coordonnees(self) -> bool:
        return all(v is not None for v in (self.a.lat, self.a.lng, self.b.lat, self.b.lng))


@dataclass(frozen=True)
class Aeroport:
    ident: str
    nom: str
    type: str
    lat: float
    lng: float
    altitude_ft: float | None
    pays: str
    ville: str
    icao: str
    iata: str
    brutes: tuple = field(default=(), compare=False, repr=False)      # lignes de runways.csv ; converties en Piste seulement à la demande

    def bref(self) -> dict:
        """Ce qu'on garde dans une analyse : de quoi afficher l'aéroport, sans dépendre de la base pour le relire."""
        return {"ident": self.ident, "nom": self.nom, "ville": self.ville, "pays": self.pays, "iata": self.iata or None,
                "lat": round(self.lat, 5), "lng": round(self.lng, 5), "altitude_ft": self.altitude_ft}


def cap_de_piste(extremite: Extremite) -> float | None:
    """Cap de piste : celui d'OurAirports (vrai), à défaut le numéro de la piste × 10 (« 18L » → 180° : magnétique, à quelques degrés près du vrai,
    ce que tolère ECART_CAP_MAX). Les identifiants sans numéro (« H1 », « N ») n'ont pas de cap."""
    if extremite.cap is not None:
        return extremite.cap
    trouve = re.match(r"^(\d{1,2})[LRCW]?$", extremite.ident)
    return (int(trouve.group(1)) % 36) * 10.0 if trouve and 1 <= int(trouve.group(1)) <= 36 else None


def _nombre(texte: str) -> float | None:
    try:
        return float(texte) if texte not in ("", None) else None
    except ValueError:
        return None


# Colonnes de runways.csv : longueur, largeur, surface, fermée, puis pour chaque extrémité (le, he) : ident, lat, lng, élévation, cap vrai, seuil décalé.
_COLONNES_PISTE = ("length_ft", "width_ft", "surface", "closed", "le_ident", "le_latitude_deg", "le_longitude_deg", "le_elevation_ft", "le_heading_degT",
                   "le_displaced_threshold_ft", "he_ident", "he_latitude_deg", "he_longitude_deg", "he_elevation_ft", "he_heading_degT", "he_displaced_threshold_ft")


def _extremite(brut: tuple) -> Extremite:
    ident, lat, lng, _, cap, decale = brut
    return Extremite(ident=ident.strip(), lat=_nombre(lat), lng=_nombre(lng), cap=_nombre(cap), decale_ft=_nombre(decale) or 0.0)


def _piste(brut: tuple) -> Piste:
    return Piste(longueur_ft=_nombre(brut[0]), largeur_ft=_nombre(brut[1]), surface=brut[2], fermee=brut[3] == "1", a=_extremite(brut[4:10]), b=_extremite(brut[10:16]))


# --- Géométrie locale --------------------------------------------------------------------------------------

def _plan(origine_lat: float, origine_lng: float, lat: float, lng: float) -> tuple[float, float]:
    """(est, nord) en mètres du point par rapport à l'origine : projection locale, exacte à quelques centimètres sur quelques kilomètres."""
    nord = math.radians(lat - origine_lat) * RAYON_TERRE_M
    est = math.radians(lng - origine_lng) * RAYON_TERRE_M * math.cos(math.radians((lat + origine_lat) / 2))
    return est, nord


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * RAYON_TERRE_M / 1000 * math.asin(min(1.0, math.sqrt(a)))


def ecart_cap(a: float, b: float) -> float:
    """Écart angulaire entre deux caps, de 0 à 180°."""
    return abs((a - b + 180) % 360 - 180)


def _mesure(piste: Piste, de: Extremite, vers: Extremite, lat: float, lng: float) -> dict:
    """Position d'un point par rapport à une piste prise dans le sens de `de` vers `vers` : distance le long de l'axe depuis l'extrémité,
    écart à l'axe (positif à droite dans ce sens), longueur de la piste mesurée sur les coordonnées."""
    ux, uy = _plan(de.lat, de.lng, vers.lat, vers.lng)
    longueur = math.hypot(ux, uy)
    ux, uy = ux / longueur, uy / longueur
    px, py = _plan(de.lat, de.lng, lat, lng)
    return {"le_long_m": px * ux + py * uy, "droite_m": px * uy - py * ux, "longueur_m": longueur,
            "cap_piste": math.degrees(math.atan2(ux, uy)) % 360}
