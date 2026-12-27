"""Compte FsHub de l'utilisateur : clé vérifiée auprès de FsHub, puis gardée dans le coffre (coffre.py). Elle ne revient jamais au navigateur."""

from __future__ import annotations

import logging
import re

import configuration
import stockage
from coffre import Coffre
from sources.fshub import client as source_fshub

CLE_COFFRE = "fshub"
journal = logging.getLogger("cockpit")


class CleInvalide(ValueError):
    """Clé vide, mal copiée ou refusée par FsHub."""


def _client(cle: str, **options) -> source_fshub.Client:
    return source_fshub.Client(cle, base_url=configuration.FSHUB_URL or source_fshub.BASE_URL, **options)


def enregistrer(cle) -> None:
    """Demande à FsHub à qui est la clé, puis la garde ; refusée ou invérifiable, elle n'est pas gardée et l'ancienne reste."""
    cle = cle.strip() if isinstance(cle, str) else ""
    if not re.fullmatch(r"[\x21-\x7e]{8,4000}", cle):
        raise CleInvalide("Clé FsHub attendue : copiez-la en entier, sans espace")
    try:
        titulaire = _client(cle, essais=1, delai_s=15, dormir=lambda _s: None, journal=journal.debug).utilisateur()  # la page attend : un seul essai
    except source_fshub.JetonRefuse:
        raise CleInvalide("FsHub refuse cette clé : vérifiez la copie, ou créez-en une nouvelle") from None
    if not isinstance(titulaire, dict) or not isinstance(titulaire.get("id"), int):
        raise source_fshub.ErreurFsHub("titulaire de la clé inconnu")
    compte = {"cle": cle, "pilote": titulaire["id"], "nom": str(titulaire.get("name") or ""), "enregistree": stockage.maintenant_ms()}
    Coffre(configuration.COFFRE).modifier(lambda contenu: {**contenu, CLE_COFFRE: compte})


def oublier() -> None:
    Coffre(configuration.COFFRE).modifier(lambda contenu: {k: v for k, v in contenu.items() if k != CLE_COFFRE})


def public() -> dict | None:
    """Ce que la page peut montrer : à qui est la clé et depuis quand, jamais la clé."""
    compte = Coffre(configuration.COFFRE).lire().get(CLE_COFFRE)
    return compte and {cle: compte[cle] for cle in ("pilote", "nom", "enregistree")}


def ouvrir() -> tuple[source_fshub.Client, int]:
    """(client prêt, identifiant du pilote) ; CleInvalide si aucune clé n'est enregistrée."""
    compte = Coffre(configuration.COFFRE).lire().get(CLE_COFFRE)
    if compte is None:
        raise CleInvalide("Aucune clé FsHub enregistrée")
    return _client(compte["cle"], journal=journal.info), compte["pilote"]
