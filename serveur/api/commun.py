"""Outils partagés par les routes : connexion à la base par requête, format des identifiants de vol, erreur de validation → 422, lancement d'une tâche."""

from fastapi import HTTPException

import configuration
import reception
import stockage
from tache_de_fond import Tache


def base():
    connexion = stockage.ouvrir(configuration.BASE)
    try:
        yield connexion
    finally:
        connexion.close()


def _invalide(erreur: reception.ErreurValidation) -> HTTPException:
    return HTTPException(422, str(erreur))


def lancer_tache(tache: Tache) -> None:
    """409 si elle tourne déjà (la page la suit alors) ; 423 si une autre tâche occupe la base."""
    occupee = tache.lancer()
    if occupee is not None:
        raise HTTPException(409 if occupee == tache.nom else 423, f"{occupee} : déjà en cours, réessayez quand ce sera fini")


UUID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
