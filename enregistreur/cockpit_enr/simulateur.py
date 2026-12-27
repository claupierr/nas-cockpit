"""Accès à MSFS 2024 par la bibliothèque `SimConnect` (PyPI 0.4.26) : SEUL module qui la touche.

Ce qu'ont établi les sondes v1 à v4 et que ce module applique :
  - lecture GROUPÉE : toutes les requêtes partent d'un coup, une seule attente (≈ 27 ms en tout, contre ≈ 28 ms PAR champ
    en lecture une par une) ;
  - les événements SimStart / SimStop sont captés AVEC leur heure (le drapeau `running` de la bibliothèque est faux
    au démarrage et un SimStop suivi d'un SimStart en 1 s n'y laisse aucune trace) ;
  - `paused` est tenu par la bibliothèque à partir des événements Paused / Unpaused ; il ne connaît que ce qui
    arrive après la connexion ;
  - en pause ou dans un menu, les lectures renvoient des valeurs figées, sans erreur ni None.
Ce module utilise des éléments internes de la bibliothèque (`_deff_test`, `request_data`, `outData`) : à revérifier
si la bibliothèque est mise à jour (`pip install -U`).
"""

from __future__ import annotations

import collections
import logging

from .horloge import Horloge


class SimulateurIndisponible(Exception):
    """MSFS n'est pas lancé ou ne répond pas encore : situation normale, on réessaiera."""


class ErreurInstallation(Exception):
    """Bibliothèque absente ou incompatible : inutile de réessayer tant qu'on n'a pas corrigé."""


class PerteConnexion(Exception):
    """La connexion SimConnect était établie et ne répond plus (MSFS fermé, planté, ou muet)."""


# clé interne -> nom de variable dans la liste de la bibliothèque
VARIABLES = {
    "lat": "PLANE_LATITUDE",
    "lng": "PLANE_LONGITUDE",
    "alt_mer": "PLANE_ALTITUDE",
    "alt_sol": "PLANE_ALT_ABOVE_GROUND",
    "vs_sol": "GROUND_VELOCITY",
    "vz": "VERTICAL_SPEED",
    "g": "G_FORCE",
    "sol": "SIM_ON_GROUND",
    "titre": "TITLE",
    "modele": "ATC_MODEL",
    "immatriculation": "ATC_ID",
    "compagnie": "ATC_AIRLINE",
    "numero_vol": "ATC_FLIGHT_NUMBER",
}

ESSENTIELS = ("lat", "lng", "sol")  # aucun ne répond : le simulateur est muet


class SimulateurMSFS:
    def __init__(self, horloge: Horloge | None = None, journal: logging.Logger | None = None):
        self._h = horloge or Horloge()
        self.journal = journal or logging.getLogger("cockpit")
        self._sm = None
        self._objets: dict = {}
        self._evenements: collections.deque = collections.deque()

    # --- connexion ------------------------------------------------------------------------------------------
    def connecter(self) -> None:
        try:
            from SimConnect import AircraftRequests, SimConnect
        except ImportError as erreur:
            raise ErreurInstallation(
                "bibliothèque SimConnect absente : « pip install SimConnect » pour le Python utilisé "
                "(64 bits)") from erreur
        try:
            self._sm = SimConnect()
        except (ConnectionError, OSError) as erreur:
            raise SimulateurIndisponible(str(erreur)) from erreur
        if not self._sm.ok:
            raise SimulateurIndisponible("connexion SimConnect non établie")
        self._capter_evenements()
        requetes = AircraftRequests(self._sm, _time=0)
        for cle, nom in VARIABLES.items():
            objet = requetes.find(nom)
            if objet is None:
                raise ErreurInstallation(f"variable inconnue de la bibliothèque SimConnect : {nom}")
            self._objets[cle] = objet

    def _capter_evenements(self) -> None:
        sm = self._sm
        original = sm.handle_id_event
        identifiants = sm.dll.EventID

        def capter(evenement):
            original(evenement)  # la bibliothèque tient ainsi à jour `paused`
            t_ms = self._h.epoch_ms()
            if evenement.uEventID == identifiants.EVENT_SIM_START:
                self._evenements.append(("sim_start", t_ms))
            elif evenement.uEventID == identifiants.EVENT_SIM_STOP:
                self._evenements.append(("sim_stop", t_ms))

        sm.handle_id_event = capter  # attribut d'instance : prioritaire sur la méthode de la classe

    # --- lecture --------------------------------------------------------------------------------------------
    def lire(self, delai_max_s: float = 1.0) -> dict | None:
        """Une lecture groupée. None si le simulateur ne répond pas du tout ; sinon un dict où une mesure restée
        sans réponse vaut None."""
        debut = self._h.maintenant()
        attendus = []
        for cle, requete in self._objets.items():
            if not requete._deff_test():  # déclare la définition auprès du simulateur
                continue
            self._sm.request_data(requete)  # envoi sans attente ; la réponse arrive par le fil de la bibliothèque
            attendus.append(cle)
        limite = debut + delai_max_s
        while self._h.maintenant() < limite and any(self._objets[c].outData is None for c in attendus):
            self._h.dormir(0.001)
        brut = {cle: (self._objets[cle].outData if cle in attendus else None) for cle in self._objets}
        if all(brut.get(cle) is None for cle in ESSENTIELS):
            return None
        return brut

    def evenements(self) -> list[tuple[str, int]]:
        """Événements ('sim_start' | 'sim_stop', heure en ms) arrivés depuis le dernier appel."""
        recus = []
        while self._evenements:
            recus.append(self._evenements.popleft())
        return recus

    @property
    def en_pause(self) -> bool:
        return bool(self._sm.paused)

    @property
    def vivant(self) -> bool:
        return self._sm is not None and not self._sm.quit

    def fermer(self) -> None:
        if self._sm is not None:
            self._sm.exit()
            self._sm = None
