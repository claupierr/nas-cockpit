"""Aéroports et pistes d'OurAirports (données publiques, domaine public) : reconnaître l'aéroport et la piste d'un décollage ou d'un
atterrissage, et mesurer la distance au seuil et l'écart à l'axe. Module pur (le téléchargement est à part) : testable sans réseau.

    python serveur/ourairports.py telecharger     # (re)télécharge airports.csv et runways.csv dans data/ourairports/

Ce que les données permettent, et ce qu'elles ne permettent pas
  - Sur 48 445 pistes, 15 605 seulement ont les **coordonnées de leurs deux seuils** : pour elles, la position le long de la piste et l'écart
    à l'axe se calculent par projection locale. Les autres n'ont qu'un cap : la piste se reconnaît par le cap, **sans distance ni écart**
    (`fiable` = faux) ; on n'invente pas de mesure.
  - Un code d'aéroport du simulateur ou de FsHub peut ne pas exister dans OurAirports : on prend alors l'aéroport le plus proche.
  - Distance au seuil : mesurée depuis le **seuil d'atterrissage**, c'est-à-dire l'extrémité de la piste décalée du seuil décalé
    (`displaced_threshold_ft`) quand il y en a un ; elle est négative si l'on touche avant. Le seuil décalé est aussi renvoyé.
    (La référence FsHub n'indique pas laquelle des deux conventions elle utilise : à comparer sur un vol.)
"""

from __future__ import annotations

from .modele import Aeroport, CASE_DEG, ECART_AXE_MAX_M, ECART_CAP_MAX, Extremite, FICHIERS, FT_PAR_M, MARGE_APRES_M, MARGE_AVANT_M, Piste, RANG_TYPE, RAYON_AEROPORT_ATTENDU_KM, RAYON_AEROPORT_KM, RAYON_TERRE_M, TYPES_IGNORES, URL, _COLONNES_PISTE, _extremite, _mesure, _nombre, _piste, _plan, cap_de_piste, distance_km, ecart_cap  # noqa: F401
from .index import Base  # noqa: F401
from .enrichissement import arrondir, enrichir  # noqa: F401
from .fichiers import _colonnes, charger, telecharger  # noqa: F401
