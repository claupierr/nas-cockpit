"""Tâche longue lancée depuis une page (mise à jour des aéroports, import FsHub) : un fil, un état que la page relit, un bilan.

Une seule tâche à la fois, toutes confondues : elles réécrivent les mêmes vols et copient la base avant.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

import stockage

journal = logging.getLogger("cockpit")


class Tache:
    _verrou = threading.Lock()
    _active: Tache | None = None

    def __init__(self, nom: str, etapes: dict[str, str], executer: Callable[[Tache], dict], message: Callable[[dict], str]):
        """`executer(tache)` fait le travail, annonce ses étapes par `tache.etape(clé)` et renvoie un bilan ; `message(bilan)` le met en phrase."""
        self.nom, self._etapes, self._executer, self._message = nom, etapes, executer, message
        self._etat: dict = {"en_cours": False, "etape": None, "avancement": None, "debut": None, "dernier": None}

    def etat(self) -> dict:
        with self._verrou:
            return {**self._etat, "libelle": self._etapes.get(self._etat["etape"])}

    def etape(self, cle: str, fait: int | None = None, total: int | None = None) -> None:
        with self._verrou:
            self._etat.update(etape=cle, avancement=None if total is None else {"fait": fait, "total": total})

    def lancer(self) -> str | None:
        """Démarre la tâche ; si une tâche est déjà en cours (celle-ci ou une autre), ne fait rien et renvoie son nom."""
        with Tache._verrou:
            if Tache._active is not None:
                return Tache._active.nom
            Tache._active = self
            self._etat.update(en_cours=True, etape=next(iter(self._etapes)), avancement=None, debut=stockage.maintenant_ms())
        threading.Thread(target=self._suivre, name=self.nom, daemon=True).start()
        return None

    def _suivre(self) -> None:
        try:
            bilan = self._executer(self)
            dernier = {"statut": "ok", **bilan, "message": self._message(bilan)}
            journal.info("%s : %s", self.nom, dernier["message"])
        except Exception as erreur:  # tout échec est journalisé en entier et montré dans la page ; rien n'est masqué
            journal.exception("%s en échec", self.nom)
            dernier = {"statut": "erreur", "message": f"{self.nom} en échec : {erreur}"}
        with Tache._verrou:
            Tache._active = None
            self._etat.update(en_cours=False, etape=None, avancement=None, dernier={**dernier, "fin": stockage.maintenant_ms()})
