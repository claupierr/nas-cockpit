"""Journal de l'enregistreur : un fichier tournant (5 × 1 Mo) et la console. Rien n'est supprimé en silence."""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path


def configurer(dossier: Path, verbeux: bool = False) -> logging.Logger:
    journal = logging.getLogger("cockpit")
    journal.setLevel(logging.DEBUG if verbeux else logging.INFO)
    if journal.handlers:  # appelé une seule fois par processus ; garde-fou pour les tests
        return journal
    dossier.mkdir(parents=True, exist_ok=True)
    format_ = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    fichier = logging.handlers.RotatingFileHandler(dossier / "enregistreur.log", maxBytes=1_000_000,
                                                   backupCount=5, encoding="utf-8")
    fichier.setFormatter(format_)
    console = logging.StreamHandler()
    console.setFormatter(format_)
    journal.addHandler(fichier)
    journal.addHandler(console)
    return journal
