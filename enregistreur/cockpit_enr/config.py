"""Réglages de l'enregistreur : l'adresse de Cockpit et les dossiers viennent du `.env` à côté du programme (surchargé par les variables
d'environnement), tout le reste du site, lu au lancement (liaison.py).

Aucun secret ici (Cockpit n'a pas de mot de passe). Une clé inconnue du fichier est une erreur : une faute de frappe ne doit pas être
ignorée sans bruit.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Mapping

PREFIXE = "COCKPIT_"


class ErreurConfiguration(ValueError):
    """Réglage mal écrit ou hors limites : le message nomme la clé."""


# Fichier `.env` : clé (sans préfixe), type, défaut
_SPEC_LOCAL = [
    ("URL", str, "http://127.0.0.1:8102"),
    ("DOSSIER_TAMPON", Path, "tampon"),
    ("DOSSIER_JOURNAL", Path, "journal"),
]
# Réglages du site (page Paramètres) : type, minimum, maximum ; mêmes bornes que serveur/reglages_application.py (égalité testée)
SPEC_SITE = {
    "seuil_altitude_ft": (float, 10, 2000),
    "seuil_vitesse_entree_kt": (float, 5, 200),
    "seuil_vitesse_sortie_kt": (float, 1, 200),
    "calme_s": (float, 0, 120),
    "pause_max_s": (float, 10, 86400),
    "lot_duree_s": (float, 1, 300),
    "lot_max_echantillons": (int, 10, 600),
    "reconnexion_s": (float, 1, 300),
    "envoi_intervalle_s": (float, 0.5, 60),
    "envoi_delai_s": (float, 1, 120),
    "tampon_max_mo": (int, 10, 100000),
}
# Réglables dans le `.env` jusqu'à la version 0.2.0 : acceptés et sans effet, pour qu'un ancien fichier n'empêche pas le lancement
ANCIENNES_CLES = {PREFIXE + cle.upper() for cle in SPEC_SITE}


@dataclass(frozen=True)
class Configuration:
    url: str = "http://127.0.0.1:8102"
    dossier_tampon: Path = Path("tampon")
    dossier_journal: Path = Path("journal")
    seuil_altitude_ft: float = 100.0
    seuil_vitesse_entree_kt: float = 30.0
    seuil_vitesse_sortie_kt: float = 25.0
    calme_s: float = 5.0
    pause_max_s: float = 600.0
    lot_duree_s: float = 30.0
    lot_max_echantillons: int = 500
    reconnexion_s: float = 5.0
    envoi_intervalle_s: float = 2.0
    envoi_delai_s: float = 10.0
    tampon_max_mo: int = 500


def lire_fichier_env(chemin: Path) -> dict[str, str]:
    """Lignes `CLE=valeur` ; `#` commence un commentaire ; guillemets facultatifs autour de la valeur."""
    valeurs: dict[str, str] = {}
    for numero, ligne in enumerate(chemin.read_text(encoding="utf-8").splitlines(), start=1):
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if "=" not in ligne:
            raise ErreurConfiguration(f"{chemin} ligne {numero} : « {ligne} » n'est pas de la forme CLE=valeur")
        cle, valeur = ligne.split("=", 1)
        cle, valeur = cle.strip(), valeur.strip()
        if len(valeur) >= 2 and valeur[0] == valeur[-1] and valeur[0] in "\"'":
            valeur = valeur[1:-1]
        valeurs[cle] = valeur
    return valeurs


def charger(chemin_env: Path | None = None, environ: Mapping[str, str] | None = None,
            base: Path | None = None) -> Configuration:
    """Adresse et dossiers : fichier `.env` (s'il existe), puis variables d'environnement par-dessus ; chemins relatifs résolus
    par rapport à `base` (dossier du `.env` par défaut). Les réglages du site s'ajoutent par `appliquer_reglages_site`."""
    environ = os.environ if environ is None else environ
    connues = {PREFIXE + cle for cle, *_ in _SPEC_LOCAL}
    brut: dict[str, str] = {}
    if chemin_env is not None and chemin_env.exists():
        fichier = lire_fichier_env(chemin_env)
        inconnues = sorted(cle for cle in fichier if cle not in connues | ANCIENNES_CLES)
        if inconnues:
            raise ErreurConfiguration(f"{chemin_env} : clé(s) inconnue(s) {', '.join(inconnues)}")
        brut.update({cle: valeur for cle, valeur in fichier.items() if cle in connues})
        if base is None:
            base = chemin_env.parent
    for cle in connues:
        if cle in environ:
            brut[cle] = environ[cle]
    base = base or Path.cwd()

    valeurs: dict[str, object] = {}
    for cle, type_, defaut in _SPEC_LOCAL:
        valeur = type_(brut.get(PREFIXE + cle, defaut))
        if type_ is Path and not valeur.is_absolute():
            valeur = base / valeur
        valeurs[cle.lower()] = valeur

    url = str(valeurs["url"]).rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ErreurConfiguration(f"{PREFIXE}URL = « {url} » : doit commencer par http:// ou https://")
    valeurs["url"] = url
    return Configuration(**valeurs)


def appliquer_reglages_site(config: Configuration, reglages: Mapping[str, object]) -> Configuration:
    """Réglages reçus du site par-dessus ceux d'origine. Une clé inconnue est ignorée (site plus récent que l'enregistreur) ; une valeur
    illisible ou hors limites est une erreur qui nomme la clé."""
    valeurs = {}
    for cle, (type_, minimum, maximum) in SPEC_SITE.items():
        if cle not in reglages:
            continue
        valeur = reglages[cle]
        if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not minimum <= valeur <= maximum:
            raise ErreurConfiguration(f"{cle} = {valeur!r} : nombre entre {minimum} et {maximum} attendu")
        valeurs[cle] = type_(valeur)
    nouvelle = replace(config, **valeurs)
    if nouvelle.seuil_vitesse_sortie_kt > nouvelle.seuil_vitesse_entree_kt:
        raise ErreurConfiguration("seuil_vitesse_sortie_kt ne peut pas dépasser seuil_vitesse_entree_kt")
    return nouvelle
