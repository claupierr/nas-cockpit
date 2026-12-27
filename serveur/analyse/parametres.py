"""Analyse d'un vol : version de l'analyse, constantes et paramètres réglables (décalages D11, seuils des phases…)."""

from __future__ import annotations

from dataclasses import dataclass


VERSION_ANALYSE = 6     # 6 : mesures réduites (altitude, terrain, vitesse sol, taux vertical, g), route lue sur la trace, vols commencés ou finis en l'air ; 5 : battements de `sol` à l'envol, début de course cherché depuis l'envol ; 4 : aéroport, piste, distance au seuil et écart à l'axe (OurAirports) ; 3 : D11 recalé sur trois vols ; 2 : g moyenné autour du contact

KT_EN_MS = 0.514444
NM_EN_M = 1852.0
RAYON_TERRE_M = 6_371_000.0


@dataclass(frozen=True)
class Parametres:
    # vol en l'air : durée et hauteur minimales pour compter comme un vrai vol
    air_min_s: float = 10.0
    air_alt_min_ft: float = 30.0
    # un décollage suit une course au sol d'au moins cette durée (écarte rebonds et faux départs au chargement)
    sol_avant_decollage_min_s: float = 3.0
    envol_battement_max_s: float = 1.0     # battements de `sol` dans ce délai avant l'envol : la roue frotte, la course continue
    # atterrissage
    confirmation_s: float = 3.0            # `sol` vrai sans interruption pendant ce temps : posé
    touch_and_go_max_s: float = 30.0       # remise de gaz dans ce délai après le contact
    violent_vz_ft_min: float = -1500.0     # contact plus dur que ça : « violent »
    violent_g: float = 3.5
    saut_fenetre_s: float = 3.0            # un saut de position dans ce délai après un contact violent : crash
    # D11 : g au toucher, recalé sur TROIS vols (Toulouse et île de Ré en C172, Lyon-Corbas en Optica) comparés à FsHub et LRM
    atterrissage_g: str = "moyenne"                # 'moyenne' (fenêtre ci-dessous), 'avant' (dernier échantillon en l'air),
                                                   # 'contact' ou 'max_300ms'
    g_fenetre_avant_ms: int = 150                  # moyenne de g sur [contact − 150 ms ; contact + 100 ms] :
    g_fenetre_apres_ms: int = 100                  # écart maximal aux deux références : 0,024 g
    course_debut_kt: float = 20.0                  # début de la course au décollage
    # route suivie au sol, lue sur la trace : décollage, de la course à l'envol ; atterrissage, autour du contact
    route_avant_ms: int = 1000
    route_apres_ms: int = 500
    route_distance_min_m: float = 5.0              # déplacement plus court : pas de route
    # pauses et sauts
    fige_min_s: float = 5.0
    saut_facteur: float = 3.0
    saut_marge_m: float = 50.0
    saut_alt_marge_ft: float = 300.0
    # phases
    lissage_s: float = 10.0
    taux_montee_fpm: float = 300.0
    approche_alt_ft: float = 1500.0
    approche_max_s: float = 240.0
    decollage_fin_alt_ft: float = 50.0
    parking_kt: float = 1.0
    roulage_rapide_kt: float = 30.0
    phase_min_s: float = 10.0
    # une session est un vol si l'avion a RÉELLEMENT bougé (immobilite.py) ; sinon elle est écartée à la clôture
    mouvement_distance_min_m: float = 50.0         # déplacements cumulés, téléportations exclues
    mouvement_duree_min_s: float = 10.0            # temps passé à bouger
    mouvement_vitesse_min_ms: float = 0.5          # entre deux positions : en dessous, l'avion est à l'arrêt


DEFAUT = Parametres()
