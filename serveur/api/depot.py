"""Routes de dépôt des vols par l'enregistreur : en-tête, lots, fin du vol."""

import sqlite3

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi import Path as ParamChemin
from fastapi.responses import JSONResponse

import reception
import stockage
import traitement
from api.commun import base, _invalide, UUID

routeur = APIRouter()


@routeur.put("/api/vols/{uuid}")
def deposer_entete(uuid: str = ParamChemin(pattern=UUID), corps=Body(...),
                   connexion: sqlite3.Connection = Depends(base)):
    try:
        entete = reception.valider_entete(corps)
    except reception.ErreurValidation as erreur:
        raise _invalide(erreur) from None
    try:
        return {"statut": stockage.deposer_entete(connexion, uuid, entete)}
    except stockage.Conflit as erreur:
        raise HTTPException(409, str(erreur)) from None


@routeur.put("/api/vols/{uuid}/lots/{numero}")
def deposer_lot(uuid: str = ParamChemin(pattern=UUID), numero: int = ParamChemin(ge=0, le=100_000), corps=Body(...),
                connexion: sqlite3.Connection = Depends(base)):
    try:
        lot = reception.valider_lot(corps)
    except reception.ErreurValidation as erreur:
        raise _invalide(erreur) from None
    try:
        return {"statut": stockage.deposer_lot(connexion, uuid, numero, lot)}
    except stockage.Introuvable as erreur:
        raise HTTPException(404, str(erreur)) from None
    except stockage.Conflit as erreur:
        raise HTTPException(409, str(erreur)) from None


@routeur.post("/api/vols/{uuid}/fin")
def terminer_vol(uuid: str = ParamChemin(pattern=UUID), corps=Body(...),
                 connexion: sqlite3.Connection = Depends(base)):
    try:
        fin = reception.valider_fin(corps)
    except reception.ErreurValidation as erreur:
        raise _invalide(erreur) from None
    try:
        statut, vol_id = stockage.cloturer(connexion, uuid, fin)
    except stockage.Introuvable as erreur:
        raise HTTPException(404, str(erreur)) from None
    except stockage.Conflit as erreur:
        detail = {"erreur": str(erreur)}
        if erreur.manquants is not None:
            detail["manquants"] = erreur.manquants
        return JSONResponse(detail, status_code=409)
    suite = traitement.apres_fin(connexion, uuid, vol_id, statut)
    if suite == "ecarte":                       # session sans mouvement : supprimée (l'enregistreur efface sa copie : réponse 200)
        return {"statut": "ecarte", "analyse": None}
    return {"statut": statut, "analyse": suite}
