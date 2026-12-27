"""Prise de contact avec Cockpit au lancement : l'enregistreur se présente et reçoit ses réglages, saisis sur le site (Paramètres,
Enregistreur Windows).

Les derniers réglages reçus sont gardés dans `reglages-site.json` : si Cockpit est injoignable au lancement, ils servent encore, et les
vols attendent dans le tampon. Ni un site injoignable, ni une réponse inattendue n'empêchent d'enregistrer ; c'est toujours écrit au journal.
"""

from __future__ import annotations

import http.client
import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path

from . import VERSION
from .config import Configuration, ErreurConfiguration, appliquer_reglages_site

NOM_CACHE = "reglages-site.json"
DELAI_S = 5.0


def prendre_contact(url: str, delai_s: float = DELAI_S) -> dict:
    """Réponse du site : {version, reglages}. Lève OSError, HTTPException ou ValueError si elle n'arrive pas ou n'a pas cette forme."""
    requete = urllib.request.Request(f"{url}/api/enregistreur/contact", data=json.dumps({"version": VERSION}).encode("utf-8"),
                                     method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=delai_s) as reponse:
        corps = json.loads(reponse.read())
    if not isinstance(corps, dict) or not isinstance(corps.get("reglages"), dict):
        raise ValueError("réponse inattendue : cette adresse est-elle bien celle de Cockpit ?")
    return corps


def _ecrire(chemin: Path, reglages: dict) -> None:
    temporaire = chemin.with_name(chemin.name + ".tmp")
    temporaire.write_text(json.dumps(reglages), encoding="utf-8")
    os.replace(temporaire, chemin)


def _lire(chemin: Path, journal: logging.Logger) -> dict:
    try:
        reglages = json.loads(chemin.read_text(encoding="utf-8"))
        if not isinstance(reglages, dict):
            raise ValueError("dictionnaire attendu")
        return reglages
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as erreur:
        journal.warning("%s illisible (%s) : réglages d'origine", chemin.name, erreur)
        return {}


def configurer(config: Configuration, dossier: Path, journal: logging.Logger) -> Configuration:
    """Configuration complétée par les réglages du site (à défaut, les derniers reçus, sinon ceux d'origine)."""
    cache = dossier / NOM_CACHE
    try:
        reponse = prendre_contact(config.url)
    except urllib.error.HTTPError as erreur:
        erreur.close()
        journal.warning("Cockpit répond à %s mais refuse la prise de contact (HTTP %s) : le mettre à jour et le redémarrer", config.url, erreur.code)
        reglages = _lire(cache, journal)
    except (OSError, http.client.HTTPException, ValueError) as erreur:
        journal.warning("Cockpit injoignable à %s (%s) : vérifier que le serveur est allumé et l'adresse COCKPIT_URL du fichier .env. "
                        "Les vols sont gardés sur ce PC et partiront plus tard", config.url, erreur)
        reglages = _lire(cache, journal)
    else:
        reglages = reponse["reglages"]
        journal.info("relié à Cockpit (%s)", config.url)
        if reponse.get("version") not in (None, VERSION):
            journal.warning("le site fournit l'enregistreur %s, celui-ci est le %s : le télécharger de nouveau (Paramètres, Enregistreur Windows)",
                            reponse["version"], VERSION)
        try:
            _ecrire(cache, reglages)
        except OSError as erreur:
            journal.warning("%s non écrit (%s)", cache.name, erreur)
    try:
        return appliquer_reglages_site(config, reglages)
    except ErreurConfiguration as erreur:
        journal.warning("réglages du site refusés (%s) : réglages d'origine", erreur)
        return config
