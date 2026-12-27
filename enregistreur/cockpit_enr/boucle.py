"""Boucle principale : connexion à MSFS (réessayée en boucle), lecture, découpage en vols, lots.

Règles de vol :
  - un vol COMMENCE à `sim_start`, ou à la première lecture valide si l'enregistreur démarre en plein vol ;
    il ne démarre jamais pendant une pause (menus, chargement) ;
  - il FINIT à `sim_stop`, au changement d'avion (titre ou immatriculation, deux lectures de suite), après
    `pause_max_s` de pause continue (dans le menu principal `sim_stop` n'arrive qu'au chargement du vol suivant),
    à la perte de la connexion ou à l'arrêt de l'enregistreur ;
  - après un `sim_stop`, un nouveau vol attend un `sim_start` (ou 30 s de lectures valides sans pause : filet si
    l'événement s'était perdu) ;
  - un crash ne coupe pas le vol (aucune variable ne le signale, sonde v4) : c'est le serveur qui coupe la trace.
Le décollage, l'atterrissage, les phases et les pauses sont calculés par le SERVEUR à partir des échantillons.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

from . import FORMAT, VERSION, champs
from .cadence import Cadence
from .config import Configuration
from .horloge import Horloge
from .simulateur import ErreurInstallation, PerteConnexion, SimulateurIndisponible
from .tampon import Tampon
from .vol import SessionVol


IDENTIQUE, DOUTE, CHANGE = 0, 1, 2


class Enregistreur:
    DELAI_SANS_REPONSE_S = 10.0   # simulateur muet au-delà : on considère la connexion perdue
    ATTENTE_SIM_START_MAX_S = 30.0

    def __init__(self, config: Configuration, tampon: Tampon, creer_simulateur: Callable,
                 horloge: Horloge | None = None, journal: logging.Logger | None = None):
        self.config = config
        self.tampon = tampon
        self.creer_simulateur = creer_simulateur
        self.horloge = horloge or Horloge()
        self.journal = journal or logging.getLogger("cockpit")
        self._vol: SessionVol | None = None
        self._attend_start_depuis: float | None = None
        self._evenements_en_attente: list[dict] = []
        self._pause_depuis: float | None = None
        self._avion_different = 0
        self.vols_ecrits = 0

    # --- connexion ------------------------------------------------------------------------------------------
    def executer(self, arret: threading.Event) -> None:
        h = self.horloge
        attente_signalee = False
        while not arret.is_set():
            simulateur = self.creer_simulateur()
            try:
                simulateur.connecter()
            except SimulateurIndisponible as erreur:
                if not attente_signalee:
                    self.journal.info("MSFS 2024 injoignable (%s) : nouvel essai toutes les %.0f s",
                                      erreur, self.config.reconnexion_s)
                    attente_signalee = True
                h.dormir(self.config.reconnexion_s, arret)
                continue
            attente_signalee = False
            self.journal.info("connecté à MSFS 2024")
            cause = "deconnexion"
            try:
                self._session(simulateur, arret)
            except PerteConnexion as erreur:
                self.journal.warning("connexion perdue : %s", erreur)
            except KeyboardInterrupt:
                cause = "arret"
                arret.set()
                raise
            except ErreurInstallation:
                raise
            except Exception:  # bug : on le journalise en entier, on ferme proprement et on se reconnecte
                self.journal.exception("erreur inattendue pendant la session ; reconnexion")
                h.dormir(self.config.reconnexion_s, arret)
            finally:
                self._clore_vol("arret" if arret.is_set() else cause)
                try:
                    simulateur.fermer()
                except Exception:
                    self.journal.exception("erreur à la fermeture de SimConnect")

    # --- session --------------------------------------------------------------------------------------------
    def _session(self, simulateur, arret: threading.Event) -> None:
        h = self.horloge
        cfg = self.config
        cadence = Cadence(cfg.seuil_altitude_ft, cfg.seuil_vitesse_entree_kt, cfg.seuil_vitesse_sortie_kt, cfg.calme_s)
        sans_reponse_depuis: float | None = None
        prochaine = h.maintenant()
        while not arret.is_set():
            if not simulateur.vivant:
                raise PerteConnexion("SimConnect a signalé la fermeture de MSFS")
            debut = h.maintenant()
            debut_ms = h.epoch_ms()
            brut = simulateur.lire()
            t_ms = debut_ms + int((h.maintenant() - debut) * 500)  # milieu de la lecture
            evenements = simulateur.evenements()
            if brut is None:
                self._traiter_evenements(evenements, t_ms, debut)
                if sans_reponse_depuis is None:
                    sans_reponse_depuis = debut
                elif debut - sans_reponse_depuis >= self.DELAI_SANS_REPONSE_S:
                    raise PerteConnexion(f"aucune réponse du simulateur depuis {self.DELAI_SANS_REPONSE_S:.0f} s")
                h.dormir(1.0, arret)
                continue
            sans_reponse_depuis = None
            rapide = self._traiter(brut, t_ms, simulateur.en_pause, evenements, debut, cadence)
            if rapide:
                prochaine = debut  # sans attente : la durée de la lecture (≈ 27 ms) donne le rythme
                continue
            # une lecture par seconde, comptée depuis la précédente (la dernière rapide ou la dernière lente),
            # sans rattrapage d'un éventuel retard
            prochaine = max(prochaine + 1.0, debut + 0.5)
            h.dormir(prochaine - h.maintenant(), arret)

    def _traiter(self, brut: dict, t_ms: int, pause: bool, evenements: list, instant: float,
                 cadence: Cadence) -> bool:
        """Une lecture : événements, début ou fin de vol, échantillon. Renvoie vrai si la lecture suivante doit
        suivre sans attendre."""
        self._traiter_evenements(evenements, t_ms, instant)
        if pause:
            if self._pause_depuis is None:
                self._pause_depuis = instant
        else:
            self._pause_depuis = None
        valide = champs.lecture_valide(brut)
        if self._vol is not None and self._pause_depuis is not None \
                and instant - self._pause_depuis >= self.config.pause_max_s:
            self._clore_vol("pause_longue", t_ms, instant)
        douteux = False
        if self._vol is not None and valide:
            etat_avion = self._etat_avion(brut)
            if etat_avion == CHANGE:
                self._clore_vol("avion", t_ms, instant)
            elif etat_avion == DOUTE:
                douteux = True  # peut-être un autre avion : cet échantillon n'est attribué à aucun vol
        if self._vol is None and valide and not pause and self._peut_demarrer(instant):
            self._ouvrir_vol(brut, t_ms, instant)
        if self._vol is not None and valide and not douteux:
            self._vol.ajouter(champs.construire_echantillon(brut, t_ms, pause), instant)
        return cadence.rapide(brut, pause, instant)

    def _traiter_evenements(self, evenements: list, t_ms: int, instant: float) -> None:
        for type_, quand_ms in evenements:
            if type_ == "sim_stop":
                if self._vol is not None:
                    self._vol.evenement({"t": quand_ms, "type": "sim_stop"})
                    self._clore_vol("sim_stop", quand_ms, instant)
                self._attend_start_depuis = instant
            elif type_ == "sim_start":
                if self._vol is not None:
                    self._clore_vol("rechargement", quand_ms, instant)
                self._attend_start_depuis = None
                self._evenements_en_attente.append({"t": quand_ms, "type": "sim_start"})

    def _peut_demarrer(self, instant: float) -> bool:
        if self._attend_start_depuis is None:
            return True
        return instant - self._attend_start_depuis >= self.ATTENTE_SIM_START_MAX_S

    def _etat_avion(self, brut: dict) -> int:
        """IDENTIQUE, DOUTE (première lecture différente) ou CHANGE (deux de suite : on ne coupe pas sur une
        lecture isolée)."""
        titre, immat = champs.texte(brut.get("titre")), champs.texte(brut.get("immatriculation"))
        courant = self._vol.avion
        if titre is None or (titre == courant["titre"] and (immat is None or immat == courant["immatriculation"])):
            self._avion_different = 0
            return IDENTIQUE
        self._avion_different += 1
        return CHANGE if self._avion_different >= 2 else DOUTE

    # --- vols -----------------------------------------------------------------------------------------------
    def _ouvrir_vol(self, brut: dict, t_ms: int, instant: float) -> None:
        avion = champs.extraire_avion(brut)
        entete = {"format": FORMAT, "simulateur": "MSFS2024", "enregistreur": VERSION, "debut_utc": t_ms,
                  "avion": avion}
        self._vol = SessionVol(self.tampon, self.config, entete, instant)
        for evenement in self._evenements_en_attente:
            self._vol.evenement(evenement)
        self._evenements_en_attente = []
        self._avion_different = 0
        self._attend_start_depuis = None
        self.journal.info("vol %s démarré : %s %s", self._vol.uuid[:8], avion["titre"], avion["immatriculation"] or "")
        taille = self.tampon.taille_octets()
        if taille > self.config.tampon_max_mo * 1024 * 1024:
            self.journal.warning("le tampon dépasse %d Mo (%.0f Mo) : Cockpit ne reçoit plus ? rien n'est effacé",
                                 self.config.tampon_max_mo, taille / 1024 / 1024)

    def _clore_vol(self, cause: str, t_ms: int | None = None, instant: float | None = None) -> None:
        vol = self._vol
        if vol is None:
            return
        self._vol = None
        t_ms = self.horloge.epoch_ms() if t_ms is None else t_ms
        instant = self.horloge.maintenant() if instant is None else instant
        if vol.clore(cause, t_ms, instant):
            self.vols_ecrits += 1
            self.journal.info("vol %s terminé (%s) : %d échantillons, %d lot(s)",
                              vol.uuid[:8], cause, vol.nb_echantillons, vol.numero_lot)
        else:
            self.journal.info("vol %s sans échantillon (%s) : effacé", vol.uuid[:8], cause)
