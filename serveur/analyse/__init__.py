"""Analyse d'un vol à partir de ses échantillons : pauses, sauts, décollages, atterrissages, phases, résumé.

Module PUR (ni base, ni réseau) : il reçoit des échantillons au format d'échange et renvoie
un dictionnaire JSON. Tout ce qui est calculé ici peut être recalculé à volonté (`reanalyser.py`) : c'est le sens de
la décision D2 (le serveur, pas l'enregistreur, calcule décollage, atterrissage et phases).

Règles tirées des vols réels (sondes et essais avec MSFS 2024) :
  - `sol` bascule plusieurs fois pendant un atterrissage doux (9 fois en 1,2 s) : seul compte le PREMIER contact
    qui suit un vrai vol (au moins `air_min_s` secondes en l'air) ;
  - le taux d'atterrissage de FsHub et LRM est la vitesse verticale au premier échantillon au sol (D10) ;
  - le g au toucher est une moyenne autour du contact (D11 : `Parametres`) ;
  - la route (direction suivie au sol) se lit sur la trace, pas sur le cap de l'avion : elle sert à reconnaître la piste ;
  - une session sans mouvement réel (écran de chargement) n'est pas un vol ; un vol peut commencer ou finir en l'air ;
  - un rebond violent n'est pas un décollage : un décollage suit une course au sol d'au moins `sol_avant_decollage_min_s` ;
    les battements de `sol` dans la seconde qui précède l'envol (roue qui frotte) n'interrompent pas cette course ;
  - en pause, tout est figé : drapeau `pause` de l'enregistreur, ou mesures identiques alors que l'avion devrait bouger.
"""

from __future__ import annotations

from .parametres import DEFAUT, KT_EN_MS, NM_EN_M, Parametres, RAYON_TERRE_M, VERSION_ANALYSE  # noqa: F401
from .outils import _num, _r, distance_m, nettoyer  # noqa: F401
from .pauses import _cle_figee, _devrait_bouger, detecter_pauses  # noqa: F401
from .sauts import detecter_sauts  # noqa: F401
from .contacts import _atterrissage, _debut_sol, _decollage, _envol, _qualifie, _tranches_air, detecter_contacts, route  # noqa: F401
from .phases import _serie_1hz, _vz_lisse, calculer_phases  # noqa: F401
from .resume import _duree_chevauchement, _resume  # noqa: F401
from .entree import analyser, analyser_complet  # noqa: F401
from .immobilite import immobile, mouvement  # noqa: F401
