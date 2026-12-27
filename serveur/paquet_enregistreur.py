"""Archive de l'enregistreur Windows, prête à l'emploi : le dossier `enregistreur/` de ce serveur et un `.env` qui porte déjà l'adresse
du site. Construite à la demande, en mémoire : la version téléchargée est toujours celle que ce serveur attend.
"""

import io
import re
import zipfile
from pathlib import Path

import configuration

DOSSIER = configuration.RACINE / "enregistreur"
RACINE_ZIP = "Cockpit-Enregistreur"         # dossier créé sur le PC à l'extraction
NOM_ZIP = "cockpit-enregistreur.zip"
SUFFIXES = {".py", ".bat", ".txt"}           # liste positive : ni .env local, ni journal, ni vols en attente ne peuvent partir
DOSSIERS = ("cockpit_enr", "outils")         # outils : le faux simulateur de l'essai sans MSFS
# adresse écrite dans un fichier lu par l'enregistreur : pas d'espace, de saut de ligne, de guillemet ni d'identifiants
ADRESSE = re.compile(r"https?://(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(?::\d{1,5})?(?:/[A-Za-z0-9._~/-]*)?")


def version() -> str:
    """Version de l'enregistreur fourni par ce serveur."""
    return re.search(r'^VERSION = "([^"]+)"', (DOSSIER / "cockpit_enr" / "__init__.py").read_text(encoding="utf-8"), re.M).group(1)


def verifier_adresse(adresse: str) -> str:
    if len(adresse) > 200 or not ADRESSE.fullmatch(adresse):
        raise ValueError("Adresse du site attendue, par exemple http://192.168.1.20:8102")
    return adresse.rstrip("/")


def _fichiers() -> list[Path]:
    trouves = [p for p in DOSSIER.iterdir() if p.is_file()]
    for nom in DOSSIERS:
        trouves += [p for p in (DOSSIER / nom).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return sorted(p for p in trouves if p.suffix in SUFFIXES)


def construire(adresse: str) -> bytes:
    adresse = verifier_adresse(adresse)
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as archive:
        for chemin in _fichiers():
            archive.write(chemin, f"{RACINE_ZIP}/{chemin.relative_to(DOSSIER).as_posix()}")
        archive.writestr(f"{RACINE_ZIP}/.env", "# Adresse du site Cockpit. Les autres reglages se font sur le site : Parametres, Enregistreur.\r\n"
                                               f"COCKPIT_URL={adresse}\r\n")
    return tampon.getvalue()
