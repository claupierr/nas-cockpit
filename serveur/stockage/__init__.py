"""Base SQLite de Cockpit : vols, lots reçus (JSON compressé) et analyses.

Journal de transactions classique (`journal_mode=DELETE`), comme tracker : hors écriture le fichier est toujours
cohérent, donc copiable à chaud par le miroir ; la sauvegarde hebdomadaire passe par l'API de sauvegarde de SQLite.

Les lots sont gardés dès la réception, réduits aux mesures utiles (reception.alleger) et compressés : l'analyse se refait à volonté depuis eux (`reanalyser.py`), et
renvoyer un lot déjà reçu est reconnu par son empreinte (200 s'il est identique, 409 s'il diffère).
"""

from __future__ import annotations

from .base import Conflit, ENREGISTREUR_IMPORT, Introuvable, MIGRATION_V2, SCHEMA, VERSION_SCHEMA, _json, _nouvelle_version, ecriture, initialiser, maintenant_ms, ouvrir, version  # noqa: F401
from .reglages_interface import lire_reglages, modifier_reglages  # noqa: F401
from .enregistreur import enregistreur_vu, noter_enregistreur  # noqa: F401
from .allegement import alleger_vol, importes_a_alleger, lots_allegeables, vols_enregistres  # noqa: F401
from .base import Conflit, ENREGISTREUR_IMPORT, Introuvable, MIGRATION_V2, SCHEMA, VERSION_SCHEMA, _json, _nouvelle_version, ecriture, initialiser, maintenant_ms, ouvrir, version  # noqa: F401
from .depot import cloturer, deposer_entete, deposer_lot  # noqa: F401
from .lecture import _SELECTION, _analyse, _vol, detail, echantillons_evenements, identifiant, lister, supprimer  # noqa: F401
from .importes import fshub_connus, importer_vols, nombre_importes  # noqa: F401
from .analyses import a_analyser, derive, enregistrer_analyse, tous_les_clos, traces  # noqa: F401
from .ouverts import cloturer_inactif, inactifs  # noqa: F401
