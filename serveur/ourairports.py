"""Commande : (re)télécharger les fichiers d'OurAirports (aéroports et pistes) dans data/ourairports/.

    python serveur/ourairports.py telecharger

Le code est dans le paquet sources/ourairports/ ; la mise à jour complète (avec le recalcul des vols) se fait depuis la page Paramètres.
"""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from configuration import OURAIRPORTS
    from sources.ourairports import telecharger

    if sys.argv[1:] != ["telecharger"]:
        sys.exit(__doc__)
    telecharger(OURAIRPORTS)
