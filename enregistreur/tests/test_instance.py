"""Un seul enregistreur à la fois : le verrou du tampon (cockpit_enr/instance.py) et le refus du lanceur."""

import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


from cockpit_enr.instance import DejaLance, verrouiller

RACINE = Path(__file__).resolve().parents[1]


def tenir_dans_un_autre_processus(dossier: Path) -> subprocess.Popen:
    """Un autre processus prend le verrou, écrit « pris » puis attend qu'on ferme son entrée standard."""
    code = textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {str(RACINE)!r})
        from pathlib import Path
        from cockpit_enr.instance import verrouiller
        f = verrouiller(Path({str(dossier)!r}))
        print("pris", flush=True)
        sys.stdin.read()
    """)
    autre = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert autre.stdout.readline().strip() == "pris"
    return autre


class TestVerrou(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name) / "tampon"

    def tearDown(self):
        self._tmp.cleanup()

    def test_le_premier_prend_le_verrou_et_cree_le_dossier(self):
        f = verrouiller(self.dossier)
        self.addCleanup(f.close)
        self.assertTrue((self.dossier / ".verrou").exists())

    def test_un_second_enregistreur_est_refuse(self):
        autre = tenir_dans_un_autre_processus(self.dossier)
        try:
            with self.assertRaises(DejaLance):
                verrouiller(self.dossier)
        finally:
            autre.communicate("")

    def test_le_verrou_est_rendu_a_la_fin_du_processus_meme_sans_rien_effacer(self):
        autre = tenir_dans_un_autre_processus(self.dossier)
        autre.kill()                                   # arrêt brutal : le fichier reste, le verrou disparaît
        autre.wait()
        self.assertTrue((self.dossier / ".verrou").exists())
        f = verrouiller(self.dossier)
        f.close()

    def test_le_lanceur_s_arrete_avec_le_code_4_sans_toucher_au_tampon(self):
        env = Path(self._tmp.name) / ".env"
        env.write_text(f"COCKPIT_URL=http://127.0.0.1:9\nCOCKPIT_DOSSIER_TAMPON={self.dossier}\nCOCKPIT_DOSSIER_JOURNAL={Path(self._tmp.name) / 'journal'}\n",
                       encoding="utf-8")
        autre = tenir_dans_un_autre_processus(self.dossier)
        try:
            resultat = subprocess.run([sys.executable, str(RACINE / "lancer_enregistreur.py"), "--env", str(env)],
                                      capture_output=True, text=True, timeout=60)
        finally:
            autre.communicate("")
        self.assertEqual(resultat.returncode, 4, resultat.stdout + resultat.stderr)
        self.assertIn("Un enregistreur tourne déjà", resultat.stdout + resultat.stderr)
        self.assertEqual(sorted(p.name for p in self.dossier.iterdir()), [".verrou"], "le tampon n'est pas touché")


if __name__ == "__main__":
    unittest.main()
