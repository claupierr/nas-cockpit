"""Un seul enregistreur à la fois par dossier tampon.

Deux enregistreurs lancés ensemble (le `.bat` de MSFS et un double-clic, 27/11/2026) envoyaient chaque vol deux fois, et le
second « récupérait » au démarrage le vol en cours du premier comme s'il était orphelin. Le verrou est pris avant toute
lecture du tampon. C'est un verrou du système sur le fichier `.verrou` du tampon (msvcrt sous Windows, fcntl ailleurs) :
il disparaît avec le processus, même après un arrêt brutal ; le fichier, lui, peut rester sans gêner.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import BinaryIO

NOM = ".verrou"


class DejaLance(RuntimeError):
    """Un autre enregistreur tient déjà le tampon."""


def verrouiller(dossier_tampon: Path) -> BinaryIO:
    """Prend le verrou du tampon et renvoie le fichier ouvert, à garder ouvert jusqu'à la fin du programme
    (le fermer rend le verrou). Lève DejaLance si un autre enregistreur le tient."""
    dossier_tampon.mkdir(parents=True, exist_ok=True)
    fichier = open(dossier_tampon / NOM, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            fichier.seek(0)
            msvcrt.locking(fichier.fileno(), msvcrt.LK_NBLCK, 1)     # un octet suffit ; non bloquant
        else:
            import fcntl
            fcntl.flock(fichier.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as erreur:          # verrou tenu par un autre processus (Windows : PermissionError ; ailleurs : BlockingIOError)
        fichier.close()
        raise DejaLance(f"un autre enregistreur tourne déjà sur {dossier_tampon} ({type(erreur).__name__})") from None
    return fichier
