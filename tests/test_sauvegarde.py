"""Sauvegarde hebdomadaire : copie cohérente, vérifiée, compressée, 5 gardées."""

import gzip
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path

from aides import T0, vol_synthetique

import analyse
import sauvegarde
import stockage


def base_avec_un_vol(dossier: Path) -> Path:
    chemin = dossier / "cockpit.sqlite"
    stockage.initialiser(chemin)
    connexion = stockage.ouvrir(chemin)
    try:
        identifiant = str(uuid.uuid4())
        stockage.deposer_entete(connexion, identifiant, {
            "simulateur": "MSFS2024", "enregistreur": "0.1.0", "debut_utc": T0,
            "avion": {"titre": "C172", "nb_moteurs": 1}})
        stockage.deposer_lot(connexion, identifiant, 0, {"format": 1, "echantillons": vol_synthetique()[:50], "evenements": []})
        stockage.cloturer(connexion, identifiant, {"lots": 1, "fin_utc": T0 + 1000, "cause": "arret", "interrompu": False})
    finally:
        connexion.close()
    return chemin


class TestSauvegarde(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)
        self.base = base_avec_un_vol(self.dossier)
        self.cible = self.dossier / "sauvegardes"

    def tearDown(self):
        self._tmp.cleanup()

    def test_copie_lisible_et_complete(self):
        fichier = sauvegarde.sauvegarder(self.base, self.cible)
        self.assertTrue(fichier.name.startswith("cockpit-") and fichier.name.endswith(".sqlite.gz"))
        copie = self.dossier / "restaure.sqlite"
        copie.write_bytes(gzip.decompress(fichier.read_bytes()))
        connexion = sqlite3.connect(copie)
        try:
            self.assertEqual(connexion.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connexion.execute("SELECT COUNT(*) FROM vols").fetchone()[0], 1)
            self.assertEqual(connexion.execute("SELECT SUM(nb_echantillons) FROM lots").fetchone()[0], 50)
        finally:
            connexion.close()

    def test_aucun_fichier_temporaire_laisse(self):
        sauvegarde.sauvegarder(self.base, self.cible)
        self.assertEqual([p.name for p in self.cible.iterdir() if not p.name.endswith(".sqlite.gz")], [])

    def test_les_cinq_dernieres_sont_gardees(self):
        self.cible.mkdir()
        for jour in range(1, 8):
            (self.cible / f"cockpit-2026-01-{jour:02d}.sqlite.gz").write_bytes(b"x")
        sauvegarde.sauvegarder(self.base, self.cible)
        restantes = sorted(p.name for p in self.cible.glob("cockpit-*.sqlite.gz"))
        self.assertEqual(len(restantes), 5)
        self.assertNotIn("cockpit-2026-01-01.sqlite.gz", restantes)
        self.assertIn("cockpit-2026-01-04.sqlite.gz", restantes)

    def test_base_introuvable(self):
        with self.assertRaises(FileNotFoundError):
            sauvegarde.sauvegarder(self.dossier / "absente.sqlite", self.cible)

    def test_la_base_reste_utilisable_pendant_et_apres(self):
        sauvegarde.sauvegarder(self.base, self.cible)
        connexion = stockage.ouvrir(self.base)
        try:
            self.assertEqual(len(stockage.lister(connexion)), 1)
        finally:
            connexion.close()


if __name__ == "__main__":
    unittest.main()
