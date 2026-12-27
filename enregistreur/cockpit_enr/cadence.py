"""Cadence de lecture (D3) : 1 Hz, sauf en phase critique où la boucle lit sans attendre (≈ 37 Hz, sonde v4).

Phase critique : en l'air sous `seuil_altitude_ft` au-dessus du sol, ou au sol à plus de `seuil_vitesse_entree_kt`
(course de décollage, roulage d'atterrissage) ; on en sort sous `seuil_vitesse_sortie_kt` (hystérésis : sans elle,
le roulage autour de 30 kt fait osciller le mode) ; maintien `calme_s` secondes après la fin de la phase.
Simulateur en pause : les mesures sont figées, une lecture par seconde suffit.
"""

from __future__ import annotations

from typing import Any, Mapping

from . import champs


class Cadence:
    def __init__(self, seuil_altitude_ft: float, seuil_vitesse_entree_kt: float,
                 seuil_vitesse_sortie_kt: float, calme_s: float):
        self.seuil_altitude_ft = seuil_altitude_ft
        self.seuil_vitesse_entree_kt = seuil_vitesse_entree_kt
        self.seuil_vitesse_sortie_kt = seuil_vitesse_sortie_kt
        self.calme_s = calme_s
        self._roulage_rapide = False
        self._fin_rapide = float("-inf")

    def rapide(self, brut: Mapping[str, Any], pause: bool, instant_s: float) -> bool:
        """Vrai : lire sans attendre. `instant_s` : horloge monotone."""
        if pause:
            self._roulage_rapide = False
            return False
        sol = champs.booleen(brut.get("sol"))
        altitude = champs.nombre(brut.get("alt_sol"))
        vitesse = champs.nombre(brut.get("vs_sol"))
        critique = False
        if sol is not None and altitude is not None and vitesse is not None:
            if sol:
                seuil = self.seuil_vitesse_sortie_kt if self._roulage_rapide else self.seuil_vitesse_entree_kt
                self._roulage_rapide = vitesse > seuil
                critique = self._roulage_rapide
            else:
                self._roulage_rapide = False
                critique = altitude < self.seuil_altitude_ft
        if critique:
            self._fin_rapide = instant_s + self.calme_s
        return instant_s < self._fin_rapide
