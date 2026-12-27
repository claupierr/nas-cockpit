"""Routes des réglages d'interface, gardés sur le serveur : communs à tous les appareils."""

import sqlite3

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import JSONResponse

import stockage
from api.commun import base

routeur = APIRouter()


@routeur.get("/api/reglages")
def lire_reglages(connexion: sqlite3.Connection = Depends(base)):
    return JSONResponse(stockage.lire_reglages(connexion), headers={"Cache-Control": "no-store"})


@routeur.patch("/api/reglages")
def modifier_reglages(corps: dict = Body(...), connexion: sqlite3.Connection = Depends(base)):
    """Modifie une ou plusieurs clés ; renvoie tous les réglages. 422 (message en français) si une valeur est invalide."""
    try:
        return JSONResponse(stockage.modifier_reglages(connexion, corps), headers={"Cache-Control": "no-store"})
    except ValueError as erreur:
        raise HTTPException(422, str(erreur)) from None
