"""Réglages de fonctionnement, saisis dans la page Paramètres (jadis dans des fichiers `.env`) : ceux du serveur (groupe
`application`) et ceux que l'enregistreur Windows lit à chaque lancement (groupe `enregistreur`).

Module pur : valeurs par défaut, bornes et validation ; `reglages.py` l'appelle comme pour les réglages d'interface.
Les mêmes bornes sont écrites dans web/js/config/application.js et enregistreur/cockpit_enr/config.py (égalité testée).
"""

import math

# clé : (valeur par défaut, minimum, maximum) ; une valeur par défaut entière n'accepte que des entiers
BORNES_APPLICATION = {
    "inactif_min": (30, 1, 1440),       # un vol resté ouvert (simulateur planté, PC éteint) est clos après ce délai sans lot reçu (minutes)
    "corps_max_mo": (2, 1, 64),         # taille maximale d'une requête d'écriture (un lot de 600 échantillons pèse ≈ 250 Ko)
}
BORNES_ENREGISTREUR = {
    "seuil_altitude_ft": (100.0, 10, 2000),
    "seuil_vitesse_entree_kt": (30.0, 5, 200),
    "seuil_vitesse_sortie_kt": (25.0, 1, 200),
    "calme_s": (5.0, 0, 120),
    "pause_max_s": (600.0, 10, 86400),
    "lot_duree_s": (30.0, 1, 300),
    "lot_max_echantillons": (500, 10, 600),
    "reconnexion_s": (5.0, 1, 300),
    "envoi_intervalle_s": (2.0, 0.5, 60),
    "envoi_delai_s": (10.0, 1, 120),
    "tampon_max_mo": (500, 10, 100000),
}
DEFAUT_APPLICATION = {cle: defaut for cle, (defaut, _, _) in BORNES_APPLICATION.items()}
DEFAUT_ENREGISTREUR = {cle: defaut for cle, (defaut, _, _) in BORNES_ENREGISTREUR.items()}


def _nombres(groupe: str, valeur, bornes: dict) -> dict:
    if not isinstance(valeur, dict) or set(valeur) != set(bornes):
        raise ValueError(f"{groupe} : {', '.join(bornes)} attendus")
    propres = {}
    for cle, (defaut, minimum, maximum) in bornes.items():
        v = valeur[cle]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not minimum <= v <= maximum:
            raise ValueError(f"{groupe}.{cle} : nombre entre {minimum} et {maximum} attendu")
        if isinstance(defaut, int) and v != int(v):
            raise ValueError(f"{groupe}.{cle} : nombre entier attendu")
        propres[cle] = type(defaut)(v)
    return propres


def verifier_application(valeur) -> dict:
    return _nombres("application", valeur, BORNES_APPLICATION)


def verifier_enregistreur(valeur) -> dict:
    propres = _nombres("enregistreur", valeur, BORNES_ENREGISTREUR)
    if propres["seuil_vitesse_sortie_kt"] > propres["seuil_vitesse_entree_kt"]:
        raise ValueError("enregistreur : la vitesse de sortie ne peut pas dépasser la vitesse d'entrée")
    return propres
