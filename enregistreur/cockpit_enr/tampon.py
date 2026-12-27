"""Tampon local : tout est écrit sur disque AVANT d'être envoyé, et n'est effacé qu'une fois le vol entièrement reçu.

Disposition (un dossier par vol, nommé par l'UUID du vol) :
    tampon/<uuid>/en-tete.json        en-tête du vol (écrit en premier ; sa présence rend le vol visible)
    tampon/<uuid>/en-tete.envoye      marque : en-tête reçu par Cockpit
    tampon/<uuid>/lot-000000.json     lots, numérotés à partir de 0
    tampon/<uuid>/lot-000000.json.envoye   lot reçu par Cockpit (conservé jusqu'à la fin pour compter les lots)
    tampon/<uuid>/fin.json            fin du vol (écrite en dernier : tous les lots existent déjà)
    tampon/rejets/<uuid>/             vol refusé par Cockpit (erreur permanente), conservé pour examen

Toutes les écritures sont atomiques (fichier temporaire, fsync, remplacement) : une coupure de courant laisse un
fichier entier ou rien.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

ENTETE = "en-tete.json"
ENTETE_ENVOYEE = "en-tete.envoye"
FIN = "fin.json"
REJETS = "rejets"
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_LOT = re.compile(r"^lot-(\d{6})\.json$")


@dataclass(frozen=True)
class VolTampon:
    uuid: str
    dossier: Path
    debut_utc: int
    entete_envoyee: bool
    termine: bool  # fin.json présent au moment du listage : tous les lots sont alors écrits


class Tampon:
    def __init__(self, dossier: Path, journal: logging.Logger | None = None):
        self.dossier = Path(dossier)
        self.journal = journal or logging.getLogger("cockpit")
        self.dossier.mkdir(parents=True, exist_ok=True)

    # --- écriture -------------------------------------------------------------------------------------------
    @staticmethod
    def _ecrire_atomique(chemin: Path, contenu: dict) -> None:
        temporaire = chemin.with_name(chemin.name + ".tmp")
        octets = json.dumps(contenu, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with open(temporaire, "wb") as fichier:
            fichier.write(octets)
            fichier.flush()
            os.fsync(fichier.fileno())
        os.replace(temporaire, chemin)

    def creer_vol(self, uuid: str, entete: dict) -> None:
        dossier = self.dossier / uuid
        dossier.mkdir(parents=True, exist_ok=False)
        self._ecrire_atomique(dossier / ENTETE, entete)

    def ecrire_lot(self, uuid: str, numero: int, contenu: dict) -> None:
        self._ecrire_atomique(self.dossier / uuid / f"lot-{numero:06d}.json", contenu)

    def clore_vol(self, uuid: str, fin: dict) -> None:
        self._ecrire_atomique(self.dossier / uuid / FIN, fin)

    # --- lecture --------------------------------------------------------------------------------------------
    @staticmethod
    def lire_json(chemin: Path) -> dict:
        return json.loads(chemin.read_text(encoding="utf-8"))

    def vols(self) -> list[VolTampon]:
        """Vols présents, du plus ancien au plus récent. Un en-tête illisible est un vol rejeté, pas ignoré."""
        resultat = []
        for dossier in sorted(self.dossier.iterdir()):
            if not dossier.is_dir() or not _UUID.match(dossier.name) or not (dossier / ENTETE).exists():
                continue
            try:
                entete = self.lire_json(dossier / ENTETE)
                debut = int(entete["debut_utc"])
            except (OSError, ValueError, KeyError, TypeError) as erreur:
                self.rejeter_vol(dossier.name, f"en-tête illisible : {type(erreur).__name__}: {erreur}")
                continue
            resultat.append(VolTampon(
                uuid=dossier.name, dossier=dossier, debut_utc=debut,
                entete_envoyee=(dossier / ENTETE_ENVOYEE).exists(), termine=(dossier / FIN).exists()))
        resultat.sort(key=lambda vol: vol.debut_utc)
        return resultat

    def lots_a_envoyer(self, vol: VolTampon) -> list[tuple[int, Path]]:
        lots = []
        for chemin in sorted(vol.dossier.iterdir()):
            trouve = _LOT.match(chemin.name)
            if trouve:
                lots.append((int(trouve.group(1)), chemin))
        return lots

    def nombre_lots(self, uuid: str) -> int:
        return sum(1 for chemin in (self.dossier / uuid).iterdir() if chemin.name.startswith("lot-"))

    # --- état d'envoi ---------------------------------------------------------------------------------------
    def marquer_entete_envoyee(self, vol: VolTampon) -> None:
        (vol.dossier / ENTETE_ENVOYEE).touch()

    def marquer_lot_envoye(self, chemin: Path) -> None:
        os.replace(chemin, chemin.with_name(chemin.name + ".envoye"))

    def supprimer_vol(self, uuid: str) -> None:
        shutil.rmtree(self.dossier / uuid)

    def rejeter_vol(self, uuid: str, raison: str) -> None:
        """Erreur permanente : le vol quitte la file d'envoi mais reste sur le disque, avec la raison."""
        destination = self.dossier / REJETS
        destination.mkdir(exist_ok=True)
        cible = destination / uuid
        if cible.exists():
            shutil.rmtree(cible)
        shutil.move(str(self.dossier / uuid), str(cible))
        (cible / "raison.txt").write_text(raison + "\n", encoding="utf-8")
        self.journal.error("vol %s rejeté, déplacé dans %s : %s", uuid[:8], cible, raison)

    # --- reprise après arrêt brutal -------------------------------------------------------------------------
    def recuperer_orphelins(self) -> list[str]:
        """Vols sans fin.json (l'enregistreur s'est arrêté brutalement) : on les clôt, ce qui a été écrit est
        gardé, ce qui était encore en mémoire est perdu (au plus un lot)."""
        recuperes = []
        for vol in self.vols():
            if vol.termine:
                continue
            lots = [chemin for chemin in vol.dossier.iterdir() if chemin.name.startswith("lot-")]
            fin_utc = max([int(chemin.stat().st_mtime * 1000) for chemin in lots] or [vol.debut_utc])
            self.clore_vol(vol.uuid, {"lots": len(lots), "fin_utc": fin_utc, "cause": "enregistreur_interrompu",
                                      "interrompu": True})
            recuperes.append(vol.uuid)
            self.journal.warning("vol %s : enregistreur interrompu, clôturé avec %d lot(s)", vol.uuid[:8], len(lots))
        return recuperes

    def taille_octets(self) -> int:
        return sum(chemin.stat().st_size for chemin in self.dossier.rglob("*") if chemin.is_file())
