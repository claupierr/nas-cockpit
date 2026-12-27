"""OurAirports : lecture des fichiers airports.csv et runways.csv, et leur téléchargement (écriture atomique)."""

from __future__ import annotations

import csv
import urllib.request
from collections import defaultdict
from pathlib import Path

from .index import Base
from .modele import Aeroport, FICHIERS, TYPES_IGNORES, URL, _COLONNES_PISTE, _nombre


# --- Chargement et téléchargement ----------------------------------------------------------------------------

def _colonnes(entete: list[str], noms) -> list[int]:
    return [entete.index(n) for n in noms]


def charger(dossier: Path) -> Base:
    """Lit airports.csv et runways.csv ; FileNotFoundError s'ils manquent (lancer `telecharger`). Les aéroports fermés et les ballons sont ignorés.
    Lecture par colonnes et conversion paresseuse : environ 2 s au lieu de 8."""
    dossier = Path(dossier)
    pistes: dict[str, list[tuple]] = defaultdict(list)
    with open(dossier / "runways.csv", encoding="utf-8", newline="") as f:
        lecteur = csv.reader(f)
        entete = next(lecteur)
        ident, cols = entete.index("airport_ident"), _colonnes(entete, _COLONNES_PISTE)
        for ligne in lecteur:
            pistes[ligne[ident]].append(tuple(ligne[c] for c in cols))
    aeroports = []
    with open(dossier / "airports.csv", encoding="utf-8", newline="") as f:
        lecteur = csv.reader(f)
        entete = next(lecteur)
        (i_ident, i_type, i_nom, i_lat, i_lng, i_alt, i_pays, i_ville, i_icao, i_iata) = _colonnes(
            entete, ("ident", "type", "name", "latitude_deg", "longitude_deg", "elevation_ft", "iso_country", "municipality", "icao_code", "iata_code"))
        for ligne in lecteur:
            if ligne[i_type] in TYPES_IGNORES:
                continue
            lat, lng = _nombre(ligne[i_lat]), _nombre(ligne[i_lng])
            if lat is None or lng is None:
                continue
            aeroports.append(Aeroport(ident=ligne[i_ident], nom=ligne[i_nom], type=ligne[i_type], lat=lat, lng=lng, altitude_ft=_nombre(ligne[i_alt]),
                                      pays=ligne[i_pays], ville=ligne[i_ville], icao=ligne[i_icao], iata=ligne[i_iata], brutes=tuple(pistes.get(ligne[i_ident], ()))))
    return Base(aeroports)


def telecharger(dossier: Path, journal=print, url: str = URL) -> None:
    """Télécharge les deux fichiers (écriture atomique : un téléchargement interrompu ne laisse pas un fichier à moitié écrit)."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    for nom in FICHIERS:
        cible = dossier / f"{nom}.csv"
        partiel = cible.with_suffix(".csv.part")
        demande = urllib.request.Request(url.format(nom), headers={"User-Agent": "cockpit-ourairports/1.0"})
        with urllib.request.urlopen(demande, timeout=120) as reponse, open(partiel, "wb") as sortie:
            taille = 0
            while bloc := reponse.read(1 << 20):
                sortie.write(bloc)
                taille += len(bloc)
        if taille < 100_000:
            partiel.unlink(missing_ok=True)
            raise RuntimeError(f"{nom}.csv : {taille} octets seulement, téléchargement refusé")
        partiel.replace(cible)
        journal(f"{nom}.csv : {taille / 1e6:.1f} Mo")
