"""Routes de la page Paramètres : état et mise à jour des aéroports et pistes (OurAirports)."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from api.commun import lancer_tache
from sources.ourairports import mise_a_jour as aeroports_maj

routeur = APIRouter()


@routeur.get("/api/aeroports")
def etat_aeroports():
    """Date et taille des fichiers, nombre d'aéroports et de pistes chargés, mise à jour en cours ou dernière terminée."""
    return JSONResponse(aeroports_maj.etat(), headers={"Cache-Control": "no-store"})


@routeur.post("/api/aeroports/mise-a-jour")
def mettre_a_jour_aeroports():
    """Lance la mise à jour dans un fil (202) ; 409 si elle est déjà en cours, 423 si un import FsHub l'est. La page suit ensuite GET /api/aeroports."""
    lancer_tache(aeroports_maj.TACHE)
    return JSONResponse(aeroports_maj.etat(), status_code=202, headers={"Cache-Control": "no-store"})
