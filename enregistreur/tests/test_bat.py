"""Le lanceur Windows ne peut pas être exécuté ici : on vérifie au moins ce qui le fait échouer en silence."""

import re
import unittest
from pathlib import Path

BAT = Path(__file__).resolve().parent.parent / "lancer_enregistreur.bat"


class TestLanceurWindows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.octets = BAT.read_bytes()
        cls.texte = cls.octets.decode("ascii")      # lève si un caractère n'est pas ASCII

    def test_ascii_pur(self):
        # cmd lit en page de code OEM : un accent UTF-8 deviendrait du bruit dans les messages et les chemins
        self.assertTrue(all(b < 128 for b in self.octets))

    def test_fins_de_ligne_windows(self):
        self.assertNotIn(b"\n", self.octets.replace(b"\r\n", b""))

    def test_lance_le_bon_script_depuis_son_dossier(self):
        self.assertIn('cd /d "%~dp0"', self.texte)
        self.assertIn('"%PY%" lancer_enregistreur.py %*', self.texte)

    def test_python_impose_sinon_environnement_propre(self):
        self.assertIn('set "PY=%COCKPIT_PYTHON%"', self.texte)
        self.assertIn(r'set "PY=%~dp0.venv\Scripts\python.exe"', self.texte)
        self.assertIn('%BASE% -m venv ".venv"', self.texte)
        self.assertIn('-m pip install --disable-pip-version-check -r requirements.txt', self.texte)
        self.assertRegex((BAT.parent / "requirements.txt").read_text(encoding="utf-8"), r"(?m)^SimConnect==[\d.]+$")

    def test_chaque_etiquette_visee_existe_une_fois(self):
        visees = set(re.findall(r"\bgoto (\w+)", self.texte))
        posees = re.findall(r"^:(\w+)\r$", self.texte, re.M)
        self.assertEqual(sorted(visees), sorted(posees))

    def test_rien_de_propre_a_une_installation(self):
        self.assertNotRegex(self.texte, r"VENV\\|conda|100\.\d+\.\d+\.\d+")

    def test_erreurs_visibles_avant_fermeture_de_la_fenetre(self):
        # sans « pause », une fenêtre lancée par double-clic se ferme avant qu'on lise l'erreur
        self.assertGreaterEqual(len(re.findall(r"^\s*pause\s*$", self.texte, re.M)), 3)
        self.assertIn("exit /b %CODE%", self.texte)

    def test_parentheses_equilibrees_hors_echappement(self):
        sans_echappees = self.texte.replace("^(", "").replace("^)", "")
        self.assertEqual(sans_echappees.count("("), sans_echappees.count(")"))

    def test_aucune_parenthese_de_regroupement_echappee(self):
        self.assertNotIn("^(echo", self.texte)       # « (echo » serait cherchée comme une commande

    def test_redirection_sans_chiffre_colle(self):
        # « 8102>.env » redirigerait le flux d'erreur (descripteur 2) : la redirection doit précéder la commande
        self.assertNotRegex(self.texte, r"\d>(?!&1)|\S\d>&1")
        self.assertIn('>".env" echo COCKPIT_URL=%ADRESSE%', self.texte)

    def test_ne_modifie_aucun_autre_fichier(self):
        # le lanceur n'écrit que le `.env` manquant et son environnement `.venv` : ni suppression, ni copie, ni mise à jour automatique
        for interdit in ("del ", "erase ", "rmdir", "robocopy", "xcopy", "copy "):
            self.assertNotIn(interdit, self.texte.lower())


if __name__ == "__main__":
    unittest.main()
