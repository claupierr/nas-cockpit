"""OurAirports : ajout du lieu (aéroport, piste, mesures) aux décollages et atterrissages d'une analyse, et au résumé du vol."""

from __future__ import annotations


from .index import Base


# --- Enrichissement d'une analyse ------------------------------------------------------------------------------

def arrondir(lieu: dict | None) -> dict | None:
    """Mesures en pieds entiers (la précision des positions ne justifie pas mieux) pour ce qu'on range dans une analyse."""
    if lieu is None:
        return None
    return {**lieu, **{c: (None if lieu[c] is None else int(round(lieu[c]))) for c in
                       ("distance_seuil_ft", "depuis_bout_ft", "ecart_axe_ft", "restant_ft", "seuil_decale_ft", "longueur_ft")}}


def enrichir(resultat: dict, base: Base) -> None:
    """Ajoute à chaque décollage et atterrissage de l'analyse son `lieu` (aéroport, piste, distance au seuil, écart à l'axe) et, au résumé, les
    aéroports de `depart` (premier décollage) et d'`arrivee` (dernier atterrissage, rebonds exclus). Modifie `resultat` sur place."""
    for genre in ("decollages", "atterrissages"):
        for x in resultat[genre]:
            x["lieu"] = None if x.get("lat") is None or x.get("lng") is None or x.get("type") == "rebond" \
                else arrondir(base.localiser(x["lat"], x["lng"], x.get("route")))
    resume = resultat["resume"]
    premier = next((x["lieu"] for x in resultat["decollages"] if x.get("lieu")), None)
    dernier = next((x["lieu"] for x in reversed(resultat["atterrissages"]) if x.get("lieu")), None)
    resume["depart"] = premier["aeroport"] if premier else None
    resume["arrivee"] = dernier["aeroport"] if dernier else None
