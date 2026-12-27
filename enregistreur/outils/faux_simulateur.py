"""Faux simulateur piloté par un scénario, pour les tests et pour `lancer_enregistreur.py --simule`.

Il imite l'interface de `SimulateurMSFS` et renvoie des valeurs BRUTES, dans les formes de SimConnect (bytes, flottants
pour les booléens), comme le vrai. L'avion avance vers le nord à la vitesse sol de chaque segment, sauf en pause. Rien ici ne prouve le comportement de MSFS : seules les
sondes sur le PC le font.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from cockpit_enr.simulateur import PerteConnexion, SimulateurIndisponible


KT_EN_MS = 0.514444
METRES_PAR_DEGRE = 111_195.0


class HorlogeFausse:
    """Temps simulé : `dormir` avance l'horloge sans attendre, ce qui rend les tests instantanés et exacts."""

    def __init__(self, epoch_ms_depart: int = 1_795_000_000_000):
        self._t = 0.0
        self._epoch_depart = epoch_ms_depart

    def maintenant(self) -> float:
        return self._t

    def epoch_ms(self) -> int:
        return self._epoch_depart + int(self._t * 1000)

    def dormir(self, secondes: float, arret=None) -> None:
        if secondes > 0:
            self._t += secondes


def brut_base(**surcharges) -> dict:
    """Une lecture au sol, à l'arrêt, C172 de La Rochelle ; les surcharges portent sur les clés internes."""
    brut = {
        "lat": 46.18, "lng": -1.19, "alt_mer": 80.0, "alt_sol": 4.0, "vs_sol": 0.0, "vz": 0.0, "g": 1.0, "sol": 1.0,
        "titre": b"C172SP G1000 Cargo", "modele": b"ATCCOM.AC_MODEL C172.0.text", "immatriculation": b"F-BOFN",
        "compagnie": b"", "numero_vol": b"TEA7910",
    }
    brut.update(surcharges)
    return brut


@dataclass
class Segment:
    duree: float
    valeurs: dict | Callable[[float], dict] = field(default_factory=dict)  # surcharges, ou f(secondes écoulées dans le segment)
    pause: bool = False
    evenements: tuple = ()          # ('sim_stop',) ou ('sim_start',) émis à l'entrée dans le segment
    sans_reponse: bool = False      # `lire()` renvoie None (simulateur muet)


class SimulateurScenario:
    def __init__(self, horloge, segments: list[Segment], duree_lecture: float = 0.027,
                 apres: str = "perte", arret=None):
        self._h = horloge
        self._segments = segments
        self._duree_lecture = duree_lecture
        self._apres = apres      # 'perte' : `vivant` devient faux ; 'arret' : lève l'événement d'arrêt
        self._arret = arret
        self._t0 = None
        self._indice = -1
        self._file: list[tuple[str, int]] = []
        self.lectures = 0
        self._nord_m = 0.0         # chemin parcouru, intégré de la vitesse sol
        self._derniere = None

    def connecter(self) -> None:
        self._t0 = self._h.maintenant()

    def _segment(self):
        ecoule = self._h.maintenant() - self._t0
        debut = 0.0
        for indice, segment in enumerate(self._segments):
            if ecoule < debut + segment.duree:
                return indice, segment, ecoule - debut
            debut += segment.duree
        return None, None, ecoule - debut

    def lire(self, delai_max_s: float = 1.0) -> dict | None:
        self._h.dormir(self._duree_lecture)
        indice, segment, local = self._segment()
        if segment is None:
            if self._apres == "arret" and self._arret is not None:
                self._arret.set()
            return None
        if indice != self._indice:
            self._indice = indice
            self._file.extend((type_, self._h.epoch_ms()) for type_ in segment.evenements)
        if segment.sans_reponse:
            return None
        self.lectures += 1
        valeurs = segment.valeurs(local) if callable(segment.valeurs) else segment.valeurs
        brut = brut_base(**valeurs)
        maintenant = self._h.maintenant()
        if self._derniere is not None and not segment.pause:
            self._nord_m += brut["vs_sol"] * KT_EN_MS * (maintenant - self._derniere)
        self._derniere = maintenant
        if "lat" not in valeurs:
            brut["lat"] += self._nord_m / METRES_PAR_DEGRE
        return brut

    def evenements(self) -> list[tuple[str, int]]:
        recus, self._file = self._file, []
        return recus

    @property
    def en_pause(self) -> bool:
        _, segment, _ = self._segment()
        return bool(segment and segment.pause)

    @property
    def vivant(self) -> bool:
        if self._apres != "perte":
            return True
        indice, _, _ = self._segment()
        return indice is not None

    def fermer(self) -> None:
        pass


class SimulateurAbsent:
    """MSFS pas lancé : `connecter` échoue comme le vrai."""

    def connecter(self) -> None:
        raise SimulateurIndisponible("Did not find Flight Simulator running.")

    def fermer(self) -> None:
        pass


def vol_court() -> list[Segment]:
    """Un vol complet d'environ 80 s : parking, course, décollage, montée, croisière, descente, atterrissage à
    −172 ft/min, roulage, arrêt."""
    def course(local):
        return {"sol": 1.0, "vs_sol": 5.0 + 11.0 * local}

    def montee(local):
        return {"sol": 0.0, "alt_sol": 4.0 + 74.0 * local, "alt_mer": 84.0 + 74.0 * local, "vs_sol": 60.0 + local,
                "vz": 700.0}

    def croisiere(local):
        return {"sol": 0.0, "alt_sol": 600.0, "alt_mer": 680.0, "vs_sol": 90.0, "vz": 0.0}

    def descente(local):
        return {"sol": 0.0, "alt_sol": max(4.1, 600.0 - 73.0 * local), "alt_mer": 680.0 - 73.0 * local,
                "vs_sol": 70.0, "vz": -900.0 if local < 7.0 else -172.0}

    atterri = {"sol": 1.0, "alt_sol": 4.0}
    return [
        Segment(5.0, {}),
        Segment(6.0, course),
        Segment(8.0, montee),
        Segment(20.0, croisiere),
        Segment(8.0, descente),
        Segment(10.0, lambda local: {**atterri, "vs_sol": max(0.0, 55.0 - 6.0 * local)}),
        Segment(6.0, {**atterri, "vs_sol": 0.0}),
    ]
