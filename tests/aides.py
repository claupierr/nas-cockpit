"""Aides communes : vols réels de référence, vols synthétiques, accès aux modules du serveur."""

import gzip
import json
import logging
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

# Les tests ne polluent pas la sortie : le cycle de vie du serveur n'installe alors pas son propre journal
logging.getLogger().addHandler(logging.NullHandler())
logging.getLogger("httpx").setLevel(logging.WARNING)
sys.path.insert(0, str(RACINE / "serveur"))

DONNEES = RACINE / "tests" / "donnees"
T0 = 1_795_400_000_000  # 2026-11-23, en millisecondes UTC
KT_EN_MS = 0.514444


def vol_reel(nom: str):
    """Vol enregistré en vrai par MSFS 2024 (format du faux serveur) : (en-tête, échantillons, événements, fin, lots)."""
    return _deplier(_lire(nom))


def sessions_f18():
    """F-18 du 15/12/2026 : les cinq sessions ouvertes par MSFS pour UN vol lancé en l'air et quitté sans atterrir. Même forme que
    `vol_reel`, dans l'ordre : deux écrans de chargement, le vol (indice F18_VOL), deux autres écrans."""
    return [_deplier(session) for session in _lire("f18_en_vol")["sessions"]]


F18_VOL = 2


def _lire(nom: str) -> dict:
    with gzip.open(DONNEES / f"{nom}.json.gz", "rt", encoding="utf-8") as fichier:
        return json.load(fichier)


def _deplier(vol: dict):
    numeros = sorted(vol["lots"], key=int)
    return (vol["entete"], [e for n in numeros for e in vol["lots"][n]["echantillons"]],
            [e for n in numeros for e in vol["lots"][n]["evenements"]], vol["fin"], vol["lots"])


def sans_lieux(resultat: dict) -> dict:
    """Analyse sans ce qu'y ajoute OurAirports (lieu de chaque contact, aéroports de départ et d'arrivée) : l'analyse pure du vol, comparable à
    `analyse.analyser`. Ne modifie pas l'original."""
    import copy
    pur = copy.deepcopy(resultat)
    for genre in ("decollages", "atterrissages"):
        for x in pur[genre]:
            x.pop("lieu", None)
    pur["resume"].pop("depart", None)
    pur["resume"].pop("arrivee", None)
    return pur


def echantillon(t, **valeurs):
    """Un échantillon au format d'échange ; par défaut, avion posé à l'arrêt."""
    e = {"t": t, "lat": 46.0, "lng": 1.0, "alt_mer": 80.0, "alt_sol": 4.0, "vs_sol": 0.0, "vz": 0.0, "g": 1.0,
         "sol": True, "pause": False}
    e.update(valeurs)
    return e


class Constructeur:
    """Assemble un vol segment par segment ; la position avance vers le nord à la vitesse sol de chaque échantillon."""

    def __init__(self, debut=T0, lat=46.0):
        self.t = debut
        self.lat = lat
        self.echantillons = []

    def segment(self, duree_s, pas_ms=1000, **champs):
        """Valeurs constantes ou fonctions du temps écoulé dans le segment (secondes)."""
        debut = self.t
        fin = debut + int(round(duree_s * 1000))
        while self.t < fin:
            local = (self.t - debut) / 1000.0
            valeurs = {cle: (v(local) if callable(v) else v) for cle, v in champs.items()}
            self.echantillons.append(echantillon(self.t, **{"lat": self.lat, **valeurs}))
            self.lat += (valeurs.get("vs_sol", 0.0) or 0.0) * KT_EN_MS * (pas_ms / 1000.0) / 111_320.0
            self.t += pas_ms
        return self


def vol_synthetique(vz_contact=-120.0, avec_decollage=True, avec_rebond=True):
    """Parking 10 s, course 8 s (0 → 64 kt), montée 250 s jusqu'à ≈ 3 000 ft, croisière 60 s, descente 150 s,
    contact à `vz_contact` ft/min avec un rebond de 0,3 s, roulage, arrêt. Le contact a lieu à T0 + 480 s
    (T0 + 462 s sans décollage). Toujours vers le nord : route 0°."""
    c = Constructeur()
    if avec_decollage:
        c.segment(10, 1000, sol=True)
        c.segment(8, 100, sol=True, vs_sol=lambda l: 8.0 * l)
        c.segment(250, 1000, sol=False, alt_sol=lambda l: 4.0 + 12.0 * l, alt_mer=lambda l: 84.0 + 12.0 * l,
                  vs_sol=70.0, vz=720.0)
    else:
        c.segment(10, 1000, sol=False, alt_sol=3000.0, alt_mer=3080.0, vs_sol=90.0)
    c.segment(60, 1000, sol=False, alt_sol=3000.0, alt_mer=3080.0, vs_sol=90.0, vz=0.0)
    c.segment(150, 1000, sol=False, alt_sol=lambda l: 3000.0 - 19.9 * l, alt_mer=lambda l: 3080.0 - 19.9 * l,
              vs_sol=70.0, vz=-1190.0)
    c.segment(2, 100, sol=False, alt_sol=lambda l: 20.0 - 8.0 * l, vs_sol=60.0, vz=vz_contact, g=0.97)
    c.segment(0.2, 100, sol=True, alt_sol=4.0, vs_sol=60.0, vz=vz_contact, g=1.1)
    if avec_rebond:
        c.segment(0.3, 100, sol=False, alt_sol=6.0, vs_sol=60.0, vz=30.0, g=1.0)
        c.segment(0.5, 100, sol=True, vs_sol=59.0, vz=-20.0, g=1.2)
    c.segment(15, 1000, sol=True, vs_sol=lambda l: max(0.0, 58.0 - 4.0 * l))
    c.segment(10, 1000, sol=True, vs_sol=0.0)
    return c.echantillons
