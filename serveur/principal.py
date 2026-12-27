"""Serveur web de Cockpit : application, garde de sécurité, cycle de vie (clôture des vols restés ouverts) et pages ; les routes de l'API
sont dans le paquet api/ (dépôt des vols par l'enregistreur, lecture, réglages, aéroports, enregistreur Windows, compte FsHub).

Sans mot de passe : réservé à un réseau privé (réseau local de confiance, VPN). L'enregistreur n'est pas un navigateur : il n'envoie pas
`Sec-Fetch-Site`, ce qui est accepté ; une écriture venue d'un autre site (navigateur) est refusée.
"""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

import configuration
import stockage
import traitement
from api import aeroports, depot, enregistreur, fshub, reglages, vols
from reglages_application import BORNES_APPLICATION

journal = logging.getLogger("cockpit")
PERIODE_CLOTURE_S = 60.0
MO = 1024 * 1024


def _boucle_cloture(arret: threading.Event) -> None:
    """Clôt les vols restés ouverts, toutes les minutes (le simulateur a planté, le PC s'est éteint…)."""
    while not arret.is_set():
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            traitement.cloturer_inactifs(connexion, stockage.lire_reglages(connexion)["application"]["inactif_min"] * 60_000)
        except Exception:  # le fil ne doit pas mourir sans trace : on journalise et on réessaie à la période suivante
            journal.exception("erreur pendant la clôture des vols inactifs")
        finally:
            connexion.close()
        arret.wait(PERIODE_CLOTURE_S)


@asynccontextmanager
async def cycle_de_vie(_app):
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    stockage.initialiser(configuration.BASE)
    traitement.precharger_aeroports()
    connexion = stockage.ouvrir(configuration.BASE)
    try:
        reussies, echecs = traitement.reanalyser(connexion)   # analyses absentes ou d'une version plus ancienne
        if reussies or echecs:
            journal.info("analyses recalculées au démarrage : %d réussie(s), %d en échec", reussies, echecs)
    finally:
        connexion.close()
    arret = threading.Event()
    fil = threading.Thread(target=_boucle_cloture, args=(arret,), name="cloture", daemon=True)
    fil.start()
    yield
    arret.set()


# Défense en profondeur : scripts et styles du site seulement (MapLibre : fils en blob:), tuiles de fonds de plan en
# https:, aucune inclusion de la page dans un cadre (comme tracker).
ENTETES_SECURITE = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "img-src 'self' data: blob: https:; connect-src 'self' https:; worker-src blob:; "
                               "child-src blob:; object-src 'none'; base-uri 'none'; form-action 'self'; "
                               "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=cycle_de_vie)
app.add_middleware(GZipMiddleware, minimum_size=1024)


def _corps_max_mo() -> int:
    connexion = stockage.ouvrir(configuration.BASE)
    try:
        return stockage.lire_reglages(connexion)["application"]["corps_max_mo"]
    finally:
        connexion.close()


def _limite_depassee(longueur: str | None) -> int | None:
    """Limite (Mo) que dépasse un corps de cette longueur, sinon None. Le réglage n'est lu que pour un corps plus gros que sa plus petite
    valeur possible : les lots de l'enregistreur (≈ 250 Ko) ne coûtent aucune lecture."""
    if longueur is None or not longueur.isdigit() or int(longueur) <= BORNES_APPLICATION["corps_max_mo"][1] * MO:
        return None
    limite = _corps_max_mo()
    return limite if int(longueur) > limite * MO else None


@app.middleware("http")
async def garde(request: Request, appel):
    if request.method not in ("GET", "HEAD") and \
            request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return PlainTextResponse("Requête venue d'un autre site : refusée", status_code=403)
    limite = _limite_depassee(request.headers.get("content-length"))
    if limite is not None:
        return PlainTextResponse(f"Corps de plus de {limite} Mo : refusé", status_code=413)
    reponse = await appel(request)
    reponse.headers.update(ENTETES_SECURITE)
    if not request.url.path.startswith("/api/"):
        reponse.headers["Cache-Control"] = "no-cache"  # pages et scripts revalidés à chaque chargement
    return reponse


# --- Routes de l'API (paquet api/), dans l'ordre d'avant le découpage, puis les pages ---------------------------------
for module in (vols, depot, reglages, aeroports, enregistreur, fshub):
    app.include_router(module.routeur)

# --- Pages (toujours en dernier : les routes de l'API passent avant) ------------------------------------------
configuration.WEB.mkdir(exist_ok=True)
app.mount("/", StaticFiles(directory=configuration.WEB, html=True), name="web")
