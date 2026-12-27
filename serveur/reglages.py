"""Réglages de Cockpit, gardés sur le serveur (communs à tous les appareils) : interface ici, fonctionnement dans reglages_application.py.

Module pur : valeurs par défaut et validation. Un seul jeu de réglages (pas de compte).
Une clé absente d'un enregistrement ancien prend sa valeur par défaut ; une valeur invalide est refusée (422) et le
message nomme le réglage en cause. Rien ici n'est secret.
"""

import re
from datetime import date

from reglages_application import DEFAUT_APPLICATION, DEFAUT_ENREGISTREUR, verifier_application, verifier_enregistreur

TEINTES_PALIERS = ("#C00000", "#FF0000", "#FFC000", "#FFFF00", "#92D050", "#00B050", "#00B0F0", "#0070C0")
# Carnet, comme tracker : période glissante (1 mois à 2 ans), une année, un mois, ou tout ; filtre de distance en milles nautiques
MODES_PERIODE = ("glissante", "annee", "mois", "tout")
GLISSANTES = ("30j", "3m", "6m", "1a", "2a")                 # pastilles « 1m 3m 6m 1a 2a »
SEUILS_DISTANCE = (10, 50, 100, 200)                         # NM
ANCIENNES_PERIODES = {"30": "30j", "90": "3m", "180": "6m", "365": "1a"}   # réglage d'avant le 24/11/2026 (chaîne) → période glissante
PERIODES_TABLEAU = ("6", "12", "24", "tout")                # tableau de bord : mois, ou tout
CARTES_TABLEAU = ("evolution", "comparaison", "avions", "classes", "aeroports", "taux")    # cartes repliables du tableau de bord
METRIQUES_TABLEAU = ("vols", "heures", "distance", "atterrissages")     # grandeur des graphiques Évolution et Comparaison
TYPES_AERONEFS = ("leger", "turbo", "jet", "ligne", "militaire", "voltige", "amphibie", "historique", "helico", "planeur", "autre")   # aeronefs.TYPES
EVOLUTION_JOURS = (56, 10958)            # vue glissante de l'Évolution : de 8 semaines à 30 ans
COMPARAISON_JOURS_MIN = 28               # vue de la Comparaison : de 4 semaines à l'année
SERIES_PROFIL = ("alt_mer", "terrain", "vs_sol", "vz", "g")   # terrain = altitude − hauteur sol (27/11/2026) ; réduites le 19/12/2026
COLORATIONS = ("alt_mer", "alt_sol", "vs_sol", "vz", "g")      # variables qui peuvent colorer la trace
MAX_AVIONS_MASQUES = 1000
PROJECTIONS = ("mercator", "globe")      # vue de la carte de la page Vols : à plat ou globe
# Fonds Relief (altitudes en dégradé) et Pente (classes) : page d'un vol seulement (web/js/config/relief.js, mêmes bornes que tracker).
# Seuils : bornes (exclues pour la pente), nombre ; couleurs : une par seuil (relief), une de plus que de seuils (pente).
BORNES_RELIEF = {
    "relief": {"min": 0, "max": 9000, "exclus": False, "nombre": (2, 12), "couleurs_en_plus": 0},
    "pente": {"min": 0, "max": 90, "exclus": True, "nombre": (1, 12), "couleurs_en_plus": 1},
}
FONDS_VOL_SEULS = tuple(BORNES_RELIEF)
COULEUR_HEX = re.compile(r"#[0-9a-fA-F]{6}")
EXAGERATION = (1, 5, 0.5)                # vue 3D de la page d'un vol : exagération du relief, de ×1 à ×5 par pas de 0,5 (web/js/rendu/vol-3d.js)

REGLAGES_DEFAUT = {
    "periode": {"mode": "tout"},          # Carnet : {mode, valeur (glissante), annee, mois}
    "distance": {"mode": "toutes", "seuil": 50},   # Carnet : toutes, moins de, plus de (seuil en NM)
    "avions_masques": [],                 # sous-types d'avions masqués sur la page Vols : « type/famille/sous-type » (aeronefs.py)
    "filtres_replie": False,              # bloc Filtres de la carte
    "fond": "plan-ign",                   # fond de plan de la page Vols
    "fond_vol": "plan-ign",               # fond de plan de la page d'un vol
    "projection": "mercator",             # vue de la carte de la page Vols : à plat (mercator) ou globe
    "fonds_reglages": {},                 # par fond : gamma (0,4 à 4), saturation, luminosite, contraste (−1 à 1)
    "table": {"hauteur": 0.33, "repliee": False},   # table de la page Vols : part de la hauteur, repliée
    "cadrage": None,                      # emprise [ouest, sud, est, nord] retenue ; None : cadrer sur les traces
    "vol": {                              # page d'un vol
        "variables": ["alt_mer", "terrain", "vs_sol"],   # courbes du profil
        "couleur": "vs_sol",              # variable qui colore la trace, ou « aucune »
        "mode": "continu",                # dégradé continu (jet) ou paliers
        "paliers": {},                    # par variable : seuils (croissants)
        "couleurs_paliers": {},           # par variable : couleur de chaque palier, parmi TEINTES_PALIERS
        "legende_masquee": False,
        "panneau_replie": False, "profil_replie": False, "profil_hauteur": 0.34,
        "synchro": True,                  # zoom synchronisé carte ↔ profil (bouton Sync)
        "abscisse": "temps",              # abscisse du profil : temps ou distance
        "exageration": 1,                 # vue 3D : exagération du relief, de la trace et des rideaux
        "en3d": False,                    # dernière vue choisie (plan ou 3D) : la page s'y ouvre
    },
    "tableau": {"periode": "12", "replies": [], "metrique": "heures", "types_masques": [],
                "evolution": {"jours": 365, "fin": None},                       # vue glissante : jours affichés, dernier jour (None : aujourd'hui)
                "comparaison": {"masquees": [], "vue": {"debut": 0, "jours": 365}}},   # années masquées ; fenêtre de l'axe des jours
    "application": DEFAUT_APPLICATION,    # fonctionnement du serveur (reglages_application.py)
    "enregistreur": DEFAUT_ENREGISTREUR,  # réglages que l'enregistreur Windows lit à son lancement (idem)
}


def _nombre(valeur, minimum: float, maximum: float, nom: str) -> float:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not minimum <= valeur <= maximum:
        raise ValueError(f"{nom} : nombre entre {minimum} et {maximum} attendu")
    return float(valeur)


def _booleen(valeur, nom: str) -> bool:
    if not isinstance(valeur, bool):
        raise ValueError(f"{nom} : vrai ou faux attendu")
    return valeur


def _fond(valeur) -> str:
    if not isinstance(valeur, str) or not valeur or len(valeur) > 30 or not valeur.replace("-", "").isalnum():
        raise ValueError("Fond de plan invalide")
    return valeur


def fusionner(enregistres: dict) -> dict:
    """Réglages enregistrés complétés par les valeurs par défaut (clés ajoutées depuis l'enregistrement)."""
    reglages = {cle: enregistres.get(cle, defaut) for cle, defaut in REGLAGES_DEFAUT.items()}
    for cle in ("table", "vol", "tableau", "application", "enregistreur"):
        reglages[cle] = {**REGLAGES_DEFAUT[cle], **(reglages[cle] if isinstance(reglages[cle], dict) else {})}
    # réglage retiré (dernier jour importé de FsHub, jusqu'au 21/12/2026) : oublié, sinon le prochain enregistrement du groupe serait refusé
    reglages["application"] = {cle: reglages["application"][cle] for cle in DEFAUT_APPLICATION}
    # ancienne période (chaîne « 30 », « 365 », « tout »…) : convertie en période de la forme actuelle
    if isinstance(reglages["periode"], str):
        ancienne = reglages["periode"]
        reglages["periode"] = {"mode": "glissante", "valeur": ANCIENNES_PERIODES[ancienne]} if ancienne in ANCIENNES_PERIODES else {"mode": "tout"}
    # courbe « Hauteur sol » remplacée par « Terrain » (27/11/2026) : le choix enregistré suit (une seule fois si les deux y sont)
    variables = reglages["vol"].get("variables")
    if isinstance(variables, list) and "alt_sol" in variables:
        reglages["vol"]["variables"] = list(dict.fromkeys("terrain" if v == "alt_sol" else v for v in variables))
    _oublier_mesures_retirees(reglages["vol"])
    # fonds Relief et Pente : un réglage d'une forme antérieure (couleurs et ombrage vrais ou faux, jusqu'au 19/12/2026) est
    # oublié ; sinon le prochain enregistrement de fonds_reglages, qui les renvoie tous, serait refusé
    reglages["fonds_reglages"] = {fond: r for fond, r in reglages["fonds_reglages"].items()
                                  if fond not in FONDS_VOL_SEULS or _relief_valide(fond, r)}
    # carte disparue (« heures », remplacée par « evolution » le 24/11/2026) : son repli enregistré est oublié
    reglages["tableau"]["replies"] = [c for c in reglages["tableau"].get("replies", []) if c in CARTES_TABLEAU]
    return reglages


def _oublier_mesures_retirees(vol: dict) -> None:
    """Mesures abandonnées le 19/12/2026 (vitesses air, tangage, roulis) : les choix enregistrés qui les nomment sont oubliés."""
    if isinstance(vol.get("variables"), list):
        vol["variables"] = [v for v in vol["variables"] if v in SERIES_PROFIL]
    if vol.get("couleur") not in (*COLORATIONS, "aucune"):
        vol["couleur"] = REGLAGES_DEFAUT["vol"]["couleur"]
    for cle in ("paliers", "couleurs_paliers"):
        if isinstance(vol.get(cle), dict):
            vol[cle] = {v: choix for v, choix in vol[cle].items() if v in COLORATIONS}


def _verifier_relief(fond: str, reglage) -> dict:
    """Réglages d'un fond Relief ou Pente : opacité de l'ombrage ; seuils et couleurs facultatifs (valeurs par défaut du
    navigateur s'ils manquent). Repris de tracker."""
    if not isinstance(reglage, dict):
        raise ValueError(f"fonds_reglages : ombrage, seuils et couleurs du fond {fond} attendus")
    bornes = BORNES_RELIEF[fond]
    propres = {"ombrage": round(_nombre(reglage.get("ombrage", 0.55), 0, 1, "ombrage"), 2)}
    seuils = reglage.get("seuils")
    if seuils is not None:
        minimum, maximum = bornes["nombre"]
        if not isinstance(seuils, list) or not minimum <= len(seuils) <= maximum:
            raise ValueError(f"fonds_reglages : de {minimum} à {maximum} seuils pour le fond {fond}")
        nombres = [_nombre(v, bornes["min"], bornes["max"], "seuil") for v in seuils]
        if bornes["exclus"] and any(v in (bornes["min"], bornes["max"]) for v in nombres):
            raise ValueError(f"fonds_reglages : seuils strictement entre {bornes['min']} et {bornes['max']} pour le fond {fond}")
        if any(a >= b for a, b in zip(nombres, nombres[1:])):
            raise ValueError(f"fonds_reglages : seuils croissants attendus pour le fond {fond}")
        propres["seuils"] = [int(v) if v.is_integer() else v for v in nombres]
    couleurs = reglage.get("couleurs")
    if couleurs is not None:
        attendu = len(propres["seuils"]) + bornes["couleurs_en_plus"] if "seuils" in propres else None
        if (not isinstance(couleurs, list) or not 2 <= len(couleurs) <= 13
                or not all(isinstance(c, str) and COULEUR_HEX.fullmatch(c) for c in couleurs)
                or (attendu is not None and len(couleurs) != attendu)):
            raise ValueError(f"fonds_reglages : couleurs « #rrggbb » du fond {fond}, une par classe")
        propres["couleurs"] = [c.lower() for c in couleurs]
    return propres


def _relief_valide(fond: str, reglage) -> bool:
    try:
        _verifier_relief(fond, reglage)
    except ValueError:
        return False
    return True


def verifier(cle: str, valeur):
    """Valeur validée et normalisée d'un réglage ; ValueError (message pour l'utilisateur) sinon."""
    if cle == "periode":
        return _verifier_periode(valeur)
    if cle == "distance":
        if not isinstance(valeur, dict) or valeur.get("mode") not in ("toutes", "moins", "plus") or valeur.get("seuil") not in SEUILS_DISTANCE:
            raise ValueError(f"distance : mode (toutes, moins, plus) et seuil ({', '.join(map(str, SEUILS_DISTANCE))} NM) attendus")
        return {"mode": valeur["mode"], "seuil": valeur["seuil"]}
    if cle == "avions_masques":
        if not isinstance(valeur, list) or len(valeur) > MAX_AVIONS_MASQUES \
                or not all(isinstance(v, str) and 0 < len(v) <= 200 for v in valeur):
            raise ValueError("avions_masques : liste de sous-types d'avions attendue")
        return sorted(set(valeur))
    if cle == "filtres_replie":
        return _booleen(valeur, "filtres_replie")
    if cle in ("fond", "fond_vol"):
        _fond(valeur)
        if cle == "fond" and valeur in FONDS_VOL_SEULS:
            raise ValueError("fond : les fonds Relief et Pente n'existent que sur la page d'un vol")
        return valeur
    if cle == "projection":
        if valeur not in PROJECTIONS:
            raise ValueError(f"{cle} : {' ou '.join(PROJECTIONS)} attendu")
        return valeur
    if cle == "fonds_reglages":
        if not isinstance(valeur, dict) or len(valeur) > 20:
            raise ValueError("fonds_reglages : dictionnaire par fond attendu")
        propres = {}
        for fond, reglage in valeur.items():
            _fond(fond)
            if fond in FONDS_VOL_SEULS:
                propres[fond] = _verifier_relief(fond, reglage)
                continue
            if not isinstance(reglage, dict):
                raise ValueError("fonds_reglages : gamma, saturation, luminosité et contraste attendus")
            propres[fond] = {"gamma": round(_nombre(reglage.get("gamma", 1), 0.4, 4, "gamma"), 2),
                             **{c: round(_nombre(reglage.get(c, 0), -1, 1, c), 2) for c in ("saturation", "luminosite", "contraste")}}
        return propres
    if cle == "table":
        if not isinstance(valeur, dict):
            raise ValueError("table : hauteur et repliee attendus")
        return {"hauteur": round(_nombre(valeur.get("hauteur"), 0.1, 0.9, "hauteur"), 3), "repliee": _booleen(valeur.get("repliee"), "repliee")}
    if cle == "cadrage":
        if valeur is None:
            return None
        if not isinstance(valeur, list) or len(valeur) != 4:
            raise ValueError("cadrage : emprise [ouest, sud, est, nord] attendue")
        ouest, sud, est, nord = (round(_nombre(v, -180, 180, "cadrage"), 6) for v in valeur)
        if not (ouest < est and -90 <= sud < nord <= 90):
            raise ValueError("cadrage : emprise incohérente")
        return [ouest, sud, est, nord]
    if cle == "vol":
        return _verifier_vol(valeur)
    if cle == "application":
        return verifier_application(valeur)
    if cle == "enregistreur":
        return verifier_enregistreur(valeur)
    if cle == "tableau":
        if not isinstance(valeur, dict) or valeur.get("periode") not in PERIODES_TABLEAU:
            raise ValueError(f"tableau : periode parmi {', '.join(PERIODES_TABLEAU)}")
        replies = valeur.get("replies", [])
        if not isinstance(replies, list) or not all(isinstance(c, str) and c in CARTES_TABLEAU for c in replies):
            raise ValueError(f"tableau : cartes repliées parmi {', '.join(CARTES_TABLEAU)}")
        return {"periode": valeur["periode"], "replies": [c for c in CARTES_TABLEAU if c in replies], **_verifier_graphiques(valeur)}
    raise ValueError(f"Réglage inconnu : {cle}")


def _verifier_periode(valeur) -> dict:
    if not isinstance(valeur, dict) or valeur.get("mode") not in MODES_PERIODE:
        raise ValueError(f"periode : mode parmi {', '.join(MODES_PERIODE)}")
    mode = valeur["mode"]
    if mode == "glissante":
        if valeur.get("valeur") not in GLISSANTES:
            raise ValueError(f"periode : durée glissante parmi {', '.join(GLISSANTES)}")
        return {"mode": mode, "valeur": valeur["valeur"]}
    if mode == "annee":
        return {"mode": mode, "annee": _entier(valeur.get("annee"), 1990, 2200, "periode.annee")}
    if mode == "mois":
        return {"mode": mode, "annee": _entier(valeur.get("annee"), 1990, 2200, "periode.annee"), "mois": _entier(valeur.get("mois"), 1, 12, "periode.mois")}
    return {"mode": "tout"}


def _entier(valeur, minimum: int, maximum: int, nom: str) -> int:
    if isinstance(valeur, bool) or not isinstance(valeur, int) or not minimum <= valeur <= maximum:
        raise ValueError(f"{nom} : entier entre {minimum} et {maximum} attendu")
    return valeur


def _verifier_graphiques(valeur: dict) -> dict:
    """Métrique, types masqués et vues des graphiques Évolution et Comparaison (valeurs par défaut si absentes)."""
    defaut = REGLAGES_DEFAUT["tableau"]
    metrique = valeur.get("metrique", defaut["metrique"])
    if metrique not in METRIQUES_TABLEAU:
        raise ValueError(f"tableau : metrique parmi {', '.join(METRIQUES_TABLEAU)}")
    types = valeur.get("types_masques", [])
    if not isinstance(types, list) or not all(t in TYPES_AERONEFS for t in types):
        raise ValueError("tableau : types masqués parmi les types d'aéroplanes")
    evolution = valeur.get("evolution", defaut["evolution"])
    if not isinstance(evolution, dict):
        raise ValueError("tableau : evolution {jours, fin} attendu")
    jours = _entier(evolution.get("jours"), *EVOLUTION_JOURS, "evolution.jours")
    fin = evolution.get("fin")
    if fin is not None:
        try:
            fin = date.fromisoformat(fin).isoformat() if isinstance(fin, str) and len(fin) == 10 else None
        except ValueError:
            fin = None
        if fin is None:
            raise ValueError("evolution.fin : date AAAA-MM-JJ ou rien attendu")
    comparaison = valeur.get("comparaison", defaut["comparaison"])
    if not isinstance(comparaison, dict) or not isinstance(comparaison.get("vue"), dict):
        raise ValueError("tableau : comparaison {masquees, vue} attendu")
    masquees = comparaison.get("masquees", [])
    if not isinstance(masquees, list) or len(masquees) > 100:
        raise ValueError("comparaison.masquees : liste d'années attendue")
    annees = sorted({_entier(a, 1900, 2200, "année masquée") for a in masquees})
    vue = comparaison["vue"]
    largeur = _entier(vue.get("jours"), COMPARAISON_JOURS_MIN, 365, "comparaison.vue.jours")
    debut = _nombre(vue.get("debut"), 0, 365 - largeur, "comparaison.vue.debut")
    return {"metrique": metrique, "types_masques": [t for t in TYPES_AERONEFS if t in types], "evolution": {"jours": jours, "fin": fin},
            "comparaison": {"masquees": annees, "vue": {"debut": round(debut, 3), "jours": largeur}}}


def _verifier_vol(valeur) -> dict:
    if not isinstance(valeur, dict):
        raise ValueError("vol : dictionnaire attendu")
    variables, paliers = valeur.get("variables"), valeur.get("paliers")
    if isinstance(variables, list):           # « alt_sol » d'une page restée ouverte avec l'ancien code : c'est le terrain désormais
        variables = list(dict.fromkeys("terrain" if v == "alt_sol" else v for v in variables))
    if (valeur.get("couleur") not in (*COLORATIONS, "aucune") or valeur.get("mode") not in ("continu", "paliers")
            or not isinstance(variables, list) or not set(variables) <= set(SERIES_PROFIL)
            or not isinstance(paliers, dict) or not set(paliers) <= set(COLORATIONS)):
        raise ValueError("vol : couleur, mode, variables et paliers attendus")
    seuils_propres = {}
    for variable, seuils in paliers.items():
        if not isinstance(seuils, list) or not 1 <= len(seuils) <= 12:
            raise ValueError("paliers : de 1 à 12 seuils par variable")
        nombres = [_nombre(v, -1e6, 1e6, "seuil") for v in seuils]
        if nombres != sorted(set(nombres)):
            raise ValueError("paliers : seuils croissants attendus")
        seuils_propres[variable] = nombres
    couleurs = valeur.get("couleurs_paliers", {})
    if (not isinstance(couleurs, dict) or not set(couleurs) <= set(COLORATIONS)
            or not all(isinstance(liste, list) and 2 <= len(liste) <= 13 and all(
                isinstance(c, str) and c.upper() in TEINTES_PALIERS for c in liste) for liste in couleurs.values())):
        raise ValueError("vol : couleurs des paliers à choisir parmi les huit teintes")
    booleens = {c: _booleen(valeur.get(c, False), c) for c in ("legende_masquee", "panneau_replie", "profil_replie", "en3d")}
    booleens["synchro"] = _booleen(valeur.get("synchro", True), "synchro")
    if valeur.get("abscisse", "temps") not in ("temps", "distance"):
        raise ValueError("abscisse : temps ou distance attendu")
    minimum, maximum, pas = EXAGERATION
    exageration = _nombre(valeur.get("exageration", 1), minimum, maximum, "exageration")
    if (exageration / pas) % 1:
        raise ValueError(f"exageration : multiple de {pas} attendu")
    return {"variables": [v for v in SERIES_PROFIL if v in variables], "couleur": valeur["couleur"], "mode": valeur["mode"],
            "paliers": seuils_propres, **booleens, "abscisse": valeur.get("abscisse", "temps"),
            "profil_hauteur": round(_nombre(valeur.get("profil_hauteur", 0.34), 0.1, 0.8, "profil_hauteur"), 3), "exageration": exageration,
            "couleurs_paliers": {v: [c.upper() for c in liste] for v, liste in couleurs.items()}}
