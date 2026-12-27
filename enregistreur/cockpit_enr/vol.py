"""Un vol en cours : accumule les échantillons et les événements, écrit un lot dans le tampon quand il est plein
ou assez ancien, et ferme le vol avec sa fin."""

from __future__ import annotations

import uuid as _uuid

from . import FORMAT
from .config import Configuration
from .tampon import Tampon


class SessionVol:
    def __init__(self, tampon: Tampon, config: Configuration, entete: dict, instant_s: float):
        self.uuid = str(_uuid.uuid4())
        self.tampon = tampon
        self.config = config
        self.avion = entete["avion"]
        self.debut_utc = entete["debut_utc"]
        self.numero_lot = 0
        self.nb_echantillons = 0
        self._echantillons: list[dict] = []
        self._evenements: list[dict] = []
        self._debut_lot_s = instant_s
        tampon.creer_vol(self.uuid, entete)

    def ajouter(self, echantillon: dict, instant_s: float) -> None:
        self._echantillons.append(echantillon)
        self.nb_echantillons += 1
        if (len(self._echantillons) >= self.config.lot_max_echantillons
                or instant_s - self._debut_lot_s >= self.config.lot_duree_s):
            self._ecrire_lot(instant_s)

    def evenement(self, evenement: dict) -> None:
        self._evenements.append(evenement)

    def _ecrire_lot(self, instant_s: float) -> None:
        if not self._echantillons and not self._evenements:
            return
        self.tampon.ecrire_lot(self.uuid, self.numero_lot, {
            "format": FORMAT, "echantillons": self._echantillons, "evenements": self._evenements})
        self.numero_lot += 1
        self._echantillons = []
        self._evenements = []
        self._debut_lot_s = instant_s

    def clore(self, cause: str, fin_ms: int, instant_s: float) -> bool:
        """Écrit le dernier lot puis la fin. Un vol sans aucun échantillon est effacé (rien à envoyer) : renvoie
        faux dans ce cas."""
        self._ecrire_lot(instant_s)
        if self.nb_echantillons == 0:
            self.tampon.supprimer_vol(self.uuid)
            return False
        self.tampon.clore_vol(self.uuid, {"lots": self.numero_lot, "fin_utc": fin_ms, "cause": cause})
        return True
