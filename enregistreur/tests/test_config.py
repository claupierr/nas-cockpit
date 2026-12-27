import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from cockpit_enr.config import Configuration, ErreurConfiguration, appliquer_reglages_site, charger


class TestConfiguration(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)
        self.env = self.dossier / ".env"

    def tearDown(self):
        self._tmp.cleanup()

    def ecrire(self, texte):
        self.env.write_text(texte, encoding="utf-8")

    def test_valeurs_par_defaut_sans_fichier(self):
        c = charger(None, environ={}, base=self.dossier)
        self.assertEqual(c.url, "http://127.0.0.1:8102")
        self.assertEqual(c.seuil_altitude_ft, 100.0)
        self.assertEqual(c.dossier_tampon, self.dossier / "tampon")

    def test_fichier_env(self):
        self.ecrire("# commentaire\n\nCOCKPIT_URL = 'http://192.168.1.20:8102/'\nCOCKPIT_DOSSIER_TAMPON=D:\\vols\n")
        c = charger(self.env, environ={})
        self.assertEqual(c.url, "http://192.168.1.20:8102")         # guillemets et « / » final retirés

    def test_anciens_reglages_du_env_acceptes_sans_effet(self):
        """Le `.env` d'un enregistreur 0.2.0 nommait tous les réglages : il n'empêche pas le lancement et ne masque pas ceux du site."""
        self.ecrire("COCKPIT_URL=http://a:1\nCOCKPIT_SEUIL_ALTITUDE_FT=150\nCOCKPIT_CALME_S=cinq\n")
        self.assertEqual(charger(self.env, environ={}).seuil_altitude_ft, 100.0)

    def test_dossier_relatif_resolu_par_rapport_au_env(self):
        self.ecrire("COCKPIT_DOSSIER_JOURNAL=logs\n")
        self.assertEqual(charger(self.env, environ={}).dossier_journal, self.dossier / "logs")

    def test_environnement_prioritaire(self):
        self.ecrire("COCKPIT_URL=http://a:1\n")
        c = charger(self.env, environ={"COCKPIT_URL": "http://b:2"})
        self.assertEqual(c.url, "http://b:2")

    def test_cle_inconnue_est_une_erreur(self):
        self.ecrire("COCKPIT_SEUIL_ALTITUD_FT=150\n")
        with self.assertRaisesRegex(ErreurConfiguration, "SEUIL_ALTITUD_FT"):
            charger(self.env, environ={})

    def test_ligne_mal_formee(self):
        self.ecrire("COCKPIT_URL http://x\n")
        with self.assertRaisesRegex(ErreurConfiguration, "ligne 1"):
            charger(self.env, environ={})

    def test_reglages_du_site(self):
        c = appliquer_reglages_site(Configuration(), {"seuil_altitude_ft": 150, "lot_max_echantillons": 300, "cle_future": "x"})
        self.assertEqual((c.seuil_altitude_ft, c.lot_max_echantillons), (150.0, 300))
        for cle, valeur in (("lot_max_echantillons", 601), ("calme_s", "cinq"), ("calme_s", True), ("calme_s", None), ("calme_s", float("nan"))):
            with self.subTest(cle=cle, valeur=valeur), self.assertRaisesRegex(ErreurConfiguration, cle):
                appliquer_reglages_site(Configuration(), {cle: valeur})

    def test_url_sans_schema(self):
        self.ecrire("COCKPIT_URL=nas:8102\n")
        with self.assertRaisesRegex(ErreurConfiguration, "http"):
            charger(self.env, environ={})

    def test_sortie_superieure_a_entree(self):
        with self.assertRaisesRegex(ErreurConfiguration, "sortie"):
            appliquer_reglages_site(Configuration(), {"seuil_vitesse_entree_kt": 30, "seuil_vitesse_sortie_kt": 40})

    def test_l_exemple_fourni_est_valide(self):
        exemple = Path(__file__).resolve().parent.parent / ".env.example"
        c = charger(exemple, environ={})
        self.assertEqual(c, replace(Configuration(), dossier_tampon=exemple.parent / "tampon", dossier_journal=exemple.parent / "journal"))


if __name__ == "__main__":
    unittest.main()
