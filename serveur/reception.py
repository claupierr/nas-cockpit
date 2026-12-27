"""Validation des corps reçus de l'enregistreur et empreinte d'un lot.

On valide ce dont le serveur dépend (types, bornes, tailles) et on ne garde QUE les champs connus : une clé en plus est
tolérée, mais jamais enregistrée (allègement du 19/12/2026 : un enregistreur plus ancien envoie encore vitesses air,
assiette, vent, carburant, moteurs). Le tri est fait AVANT l'empreinte : un lot renvoyé reste reconnu. Une erreur de
validation devient une réponse 422 qui nomme le champ.
"""

from __future__ import annotations

import hashlib
import json
import math

FORMAT = 1
ECHANTILLONS_MAX = 600
EVENEMENTS_MAX = 500
TEXTE_MAX = 200
HEURE_MIN, HEURE_MAX = 1_000_000_000_000, 4_000_000_000_000   # millisecondes Unix (2001 à 2096)

CHAMPS_NOMBRE = ("lat", "lng", "alt_mer", "alt_sol", "vs_sol", "vz", "g")
CHAMPS_BOOLEEN = ("sol", "pause")
CHAMPS_ECHANTILLON = ("t", *CHAMPS_NOMBRE, *CHAMPS_BOOLEEN)
EVENEMENTS_IGNORES = ("toucher",)          # mesures du simulateur au toucher (enregistreur 0.1) : abandonnées
CHAMPS_AVION = ("titre", "modele_brut", "immatriculation", "compagnie", "numero_vol")


class ErreurValidation(ValueError):
    """Corps invalide : le message nomme le champ en cause."""


def _objet(valeur, nom: str) -> dict:
    if not isinstance(valeur, dict):
        raise ErreurValidation(f"{nom} : objet attendu")
    return valeur


def _entier(valeur, nom: str, minimum: int, maximum: int) -> int:
    if isinstance(valeur, bool) or not isinstance(valeur, int) or not minimum <= valeur <= maximum:
        raise ErreurValidation(f"{nom} : entier entre {minimum} et {maximum} attendu")
    return valeur


def _texte(valeur, nom: str, obligatoire: bool = False) -> str | None:
    if valeur is None and not obligatoire:
        return None
    if not isinstance(valeur, str) or len(valeur) > TEXTE_MAX or (obligatoire and not valeur):
        raise ErreurValidation(f"{nom} : texte de {TEXTE_MAX} caractères au plus attendu")
    return valeur


def _format(corps: dict, nom: str) -> None:
    if corps.get("format") != FORMAT:
        raise ErreurValidation(f"{nom}.format : {FORMAT} attendu (reçu {corps.get('format')!r})")


def valider_entete(corps) -> dict:
    """Renvoie l'en-tête normalisé (clés connues seulement)."""
    corps = _objet(corps, "en-tête")
    _format(corps, "en-tête")
    avion = _objet(corps.get("avion"), "avion")
    return {
        "format": FORMAT,
        "simulateur": _texte(corps.get("simulateur"), "simulateur", obligatoire=True),
        "enregistreur": _texte(corps.get("enregistreur"), "enregistreur", obligatoire=True),
        "debut_utc": _entier(corps.get("debut_utc"), "debut_utc", HEURE_MIN, HEURE_MAX),
        "avion": {cle: _texte(avion.get(cle), f"avion.{cle}") for cle in CHAMPS_AVION},
    }


def alleger(lot: dict) -> dict:
    """Le lot réduit à ce que Cockpit garde : champs connus de chaque échantillon (null s'ils manquent), événements utiles.
    Un lot déjà allégé ressort identique. Sert à la réception et au nettoyage des vols déjà enregistrés (alleger.py)."""
    return {"format": lot["format"],
            "echantillons": [{cle: e.get(cle) for cle in CHAMPS_ECHANTILLON} for e in lot["echantillons"]],
            "evenements": [e for e in lot["evenements"] if e["type"] not in EVENEMENTS_IGNORES]}


def valider_lot(corps) -> dict:
    corps = _objet(corps, "lot")
    _format(corps, "lot")
    echantillons, evenements = corps.get("echantillons"), corps.get("evenements", [])
    if not isinstance(echantillons, list) or len(echantillons) > ECHANTILLONS_MAX:
        raise ErreurValidation(f"echantillons : liste de {ECHANTILLONS_MAX} éléments au plus attendue")
    if not isinstance(evenements, list) or len(evenements) > EVENEMENTS_MAX:
        raise ErreurValidation(f"evenements : liste de {EVENEMENTS_MAX} éléments au plus attendue")
    for i, e in enumerate(echantillons):
        nom = f"echantillons[{i}]"
        e = _objet(e, nom)
        _entier(e.get("t"), f"{nom}.t", HEURE_MIN, HEURE_MAX)
        for cle in CHAMPS_NOMBRE:
            v = e.get(cle)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)):
                raise ErreurValidation(f"{nom}.{cle} : nombre fini ou null attendu")
        for cle in CHAMPS_BOOLEEN:
            if e.get(cle) is not None and not isinstance(e[cle], bool):
                raise ErreurValidation(f"{nom}.{cle} : booléen ou null attendu")
        if e.get("lat") is not None and not -90 <= e["lat"] <= 90:
            raise ErreurValidation(f"{nom}.lat : entre -90 et 90 attendu")
        if e.get("lng") is not None and not -180 <= e["lng"] <= 180:
            raise ErreurValidation(f"{nom}.lng : entre -180 et 180 attendu")
    for i, e in enumerate(evenements):
        nom = f"evenements[{i}]"
        e = _objet(e, nom)
        _entier(e.get("t"), f"{nom}.t", HEURE_MIN, HEURE_MAX)
        _texte(e.get("type"), f"{nom}.type", obligatoire=True)
    return alleger({"format": FORMAT, "echantillons": echantillons, "evenements": evenements})


def valider_fin(corps) -> dict:
    corps = _objet(corps, "fin")
    interrompu = corps.get("interrompu", False)
    if not isinstance(interrompu, bool):
        raise ErreurValidation("interrompu : booléen attendu")
    return {
        "lots": _entier(corps.get("lots"), "lots", 0, 100_000),
        "fin_utc": _entier(corps.get("fin_utc"), "fin_utc", HEURE_MIN, HEURE_MAX),
        "cause": _texte(corps.get("cause"), "cause"),
        "interrompu": interrompu,
    }


def empreinte(objet) -> str:
    """SHA-256 du JSON canonique : deux lots identiques ont la même empreinte, quel que soit l'ordre des clés."""
    canonique = json.dumps(objet, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonique.encode("utf-8")).hexdigest()
