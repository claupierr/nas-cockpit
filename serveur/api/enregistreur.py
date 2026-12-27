"""Routes de l'enregistreur Windows : téléchargement du programme (déjà réglé sur l'adresse du site) et prise de contact à son lancement."""

import re
import sqlite3

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import JSONResponse, Response

import paquet_enregistreur
import stockage
from api.commun import base

routeur = APIRouter()


@routeur.get("/api/enregistreur")
def etat_enregistreur(connexion: sqlite3.Connection = Depends(base)):
    """Version fournie par ce serveur et dernier lancement connu sur le PC : la page Paramètres s'en sert pour dire « relié »."""
    return JSONResponse({"version": paquet_enregistreur.version(), "vu": stockage.enregistreur_vu(connexion)},
                        headers={"Cache-Control": "no-store"})


@routeur.post("/api/enregistreur/contact")
def prendre_contact(corps: dict = Body(...), connexion: sqlite3.Connection = Depends(base)):
    """L'enregistreur se présente à son lancement et reçoit ses réglages, saisis dans la page Paramètres."""
    version = corps.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9A-Za-z.+-]{1,20}", version):
        raise HTTPException(422, "version de l'enregistreur attendue")
    stockage.noter_enregistreur(connexion, version)
    return {"version": paquet_enregistreur.version(), "reglages": stockage.lire_reglages(connexion)["enregistreur"]}


@routeur.get(f"/api/enregistreur/{paquet_enregistreur.NOM_ZIP}")
def telecharger_enregistreur(adresse: str):
    try:
        contenu = paquet_enregistreur.construire(adresse)
    except ValueError as erreur:
        raise HTTPException(422, str(erreur)) from None
    return Response(contenu, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{paquet_enregistreur.NOM_ZIP}"', "Cache-Control": "no-store"})
