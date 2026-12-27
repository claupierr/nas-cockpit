"""Routes de lecture : santé du service, liste des vols, détail, traces de la carte, série du profil ; suppression d'un vol."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi import Path as ParamChemin
from fastapi.responses import JSONResponse, PlainTextResponse, Response

import geometrie
import stockage
import traitement
from api.commun import base, UUID

routeur = APIRouter()


@routeur.get("/sante", response_class=PlainTextResponse)
def sante(connexion: sqlite3.Connection = Depends(base)):
    stockage.version(connexion)
    return "ok"


@routeur.get("/api/vols")
def lister_vols(request: Request, limite: int = 200, connexion: sqlite3.Connection = Depends(base)):
    if not 1 <= limite <= 5000:
        raise HTTPException(400, "limite : entre 1 et 5000")
    etiquette = f'"v{stockage.version(connexion)}-{limite}"'
    if request.headers.get("if-none-match") == etiquette:
        return Response(status_code=304, headers={"ETag": etiquette})
    return JSONResponse({"vols": stockage.lister(connexion, limite)},
                        headers={"ETag": etiquette, "Cache-Control": "no-cache"})


@routeur.get("/api/vols/{uuid}")
def lire_vol(uuid: str = ParamChemin(pattern=UUID), connexion: sqlite3.Connection = Depends(base)):
    vol = stockage.detail(connexion, uuid)
    if vol is None:
        raise HTTPException(404, "Vol introuvable")
    return vol


@routeur.get("/api/traces")
def lister_traces(request: Request, niveau: int = 1, connexion: sqlite3.Connection = Depends(base)):
    """Traces de tous les vols clos pour la carte de la page Vols : niveau 0 (large) à 3 (tous les points)."""
    if not 0 <= niveau < geometrie.NIVEAUX:
        raise HTTPException(400, f"niveau : entre 0 et {geometrie.NIVEAUX - 1}")
    etiquette = f'"t{stockage.version(connexion)}-{niveau}"'
    if request.headers.get("if-none-match") == etiquette:
        return Response(status_code=304, headers={"ETag": etiquette})
    return JSONResponse({"niveau": niveau, "traces": stockage.traces(connexion, niveau)},
                        headers={"ETag": etiquette, "Cache-Control": "no-cache"})


@routeur.get("/api/vols/{uuid}/serie")
def lire_serie(request: Request, uuid: str = ParamChemin(pattern=UUID),
               connexion: sqlite3.Connection = Depends(base)):
    """Ce que la page d'un vol trace : série à 1 Hz, fenêtres à pleine cadence autour des contacts, emprise de la
    trace. Un vol encore ouvert est calculé à la volée (`provisoire` : l'analyse définitive est celle de la clôture)."""
    vol = stockage.detail(connexion, uuid)
    if vol is None:
        raise HTTPException(404, "Vol introuvable")
    vol_id = stockage.identifiant(connexion, uuid)
    etiquette = f'"s{stockage.version(connexion)}"'
    if vol["statut"] != "ouvert" and request.headers.get("if-none-match") == etiquette:
        return Response(status_code=304, headers={"ETag": etiquette})
    serie = stockage.derive(connexion, vol_id, "serie")
    if serie is not None:
        trace = stockage.derive(connexion, vol_id, "traces")
        corps = {"provisoire": False, "serie": serie, "fenetres": stockage.derive(connexion, vol_id, "fenetres") or [],
                 "emprise": None if trace is None else trace["emprise"]}
    elif vol["statut"] == "ouvert":
        aperçu = traitement.derives_a_la_volee(connexion, vol_id)
        trace = aperçu.get("traces")
        corps = {"provisoire": True, "serie": aperçu["serie"], "fenetres": aperçu["fenetres"],
                 "emprise": None if trace is None else trace["emprise"], "analyse": aperçu["analyse"]}
    else:
        raise HTTPException(404, "Vol pas encore analysé")
    return JSONResponse(corps, headers={"ETag": etiquette, "Cache-Control": "no-cache"})


@routeur.delete("/api/vols/{uuid}")
def supprimer_vol(uuid: str = ParamChemin(pattern=UUID), connexion: sqlite3.Connection = Depends(base)):
    if not stockage.supprimer(connexion, uuid):
        raise HTTPException(404, "Vol introuvable")
    return {"statut": "supprime"}
