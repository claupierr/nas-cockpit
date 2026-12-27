"""Routes du compte FsHub (page Paramètres) : clé, import de l'historique. La clé entre, elle ne ressort jamais."""

import sqlite3

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import JSONResponse

import stockage
from api.commun import base, lancer_tache
from sources.fshub import compte, mise_a_jour
from sources.fshub.client import ErreurFsHub

routeur = APIRouter()


def _etat(connexion: sqlite3.Connection, code: int = 200) -> JSONResponse:
    return JSONResponse({"compte": compte.public(), "vols": stockage.nombre_importes(connexion), "tache": mise_a_jour.TACHE.etat()},
                        status_code=code, headers={"Cache-Control": "no-store"})


@routeur.get("/api/fshub")
def etat_fshub(connexion: sqlite3.Connection = Depends(base)):
    """Compte relié (nom, jamais la clé), vols importés présents dans la base, import en cours ou dernier terminé."""
    return _etat(connexion)


@routeur.put("/api/fshub/cle")
def enregistrer_cle(corps: dict = Body(...), connexion: sqlite3.Connection = Depends(base)):
    try:
        compte.enregistrer(corps.get("cle"))
    except compte.CleInvalide as erreur:
        raise HTTPException(422, str(erreur)) from None
    except ErreurFsHub as erreur:
        raise HTTPException(502, f"Clé non vérifiée, donc non enregistrée : FsHub ne répond pas comme prévu ({erreur})") from None
    return _etat(connexion)


@routeur.delete("/api/fshub/cle")
def oublier_cle(connexion: sqlite3.Connection = Depends(base)):
    compte.oublier()
    return _etat(connexion)


@routeur.post("/api/fshub/import")
def importer(connexion: sqlite3.Connection = Depends(base)):
    """Lance l'import dans un fil (202) ; la page suit ensuite GET /api/fshub."""
    if compte.public() is None:
        raise HTTPException(422, "Enregistrez d'abord une clé FsHub")
    lancer_tache(mise_a_jour.TACHE)
    return _etat(connexion, 202)
