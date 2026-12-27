import unittest

from cockpit_enr import champs
from outils.faux_simulateur import brut_base


class TestConversions(unittest.TestCase):
    def test_nombre_refuse_ce_qui_n_est_pas_une_mesure(self):
        self.assertIsNone(champs.nombre(None))
        self.assertIsNone(champs.nombre(True))
        self.assertIsNone(champs.nombre("3"))
        self.assertIsNone(champs.nombre(float("nan")))
        self.assertIsNone(champs.nombre(float("inf")))
        self.assertEqual(champs.nombre(3), 3.0)

    def test_booleen_recu_en_flottant(self):
        self.assertIs(champs.booleen(1.0), True)
        self.assertIs(champs.booleen(0.0), False)
        self.assertIsNone(champs.booleen(None))

    def test_texte_bytes_vide_et_nul(self):
        self.assertEqual(champs.texte(b"F-BOFN"), "F-BOFN")
        self.assertEqual(champs.texte(b"F-BOFN\x00\x00"), "F-BOFN")
        self.assertIsNone(champs.texte(b""))
        self.assertIsNone(champs.texte(b"   "))
        self.assertIsNone(champs.texte(None))

    def test_texte_octets_invalides_ne_plantent_pas(self):
        self.assertIn("�", champs.texte(b"F-\xff\xfeBOFN"))


class TestEchantillon(unittest.TestCase):
    def test_mesures_gardees_et_arrondies(self):
        brut = brut_base(lat=46.1800004, lng=-1.19, alt_mer=680.04, alt_sol=17.44, vs_sol=61.26, vz=-171.96, g=1.056, sol=0.0)
        self.assertEqual(champs.construire_echantillon(brut, 1_795_000_000_000, pause=False),
                         {"t": 1_795_000_000_000, "lat": 46.18, "lng": -1.19, "alt_mer": 680.0, "alt_sol": 17.4, "vs_sol": 61.3, "vz": -172.0,
                          "g": 1.06, "sol": False, "pause": False})

    def test_pas_de_zero_negatif(self):
        e = champs.construire_echantillon(brut_base(vz=-0.01), 0, False)
        self.assertEqual(str(e["vz"]), "0.0")

    def test_mesure_absente_reste_none(self):
        e = champs.construire_echantillon({"lat": 46.0, "lng": -1.0, "sol": 1.0}, 0, True)
        self.assertIsNone(e["vz"])
        self.assertIsNone(e["alt_mer"])
        self.assertIs(e["pause"], True)

    def test_serialisable_en_json(self):
        import json
        json.dumps(champs.construire_echantillon(brut_base(), 0, False), allow_nan=False)


class TestLectureValide(unittest.TestCase):
    def test_valide(self):
        self.assertTrue(champs.lecture_valide(brut_base()))

    def test_position_nulle_ou_hors_limites(self):
        self.assertFalse(champs.lecture_valide(brut_base(lat=0.0, lng=0.0)))
        self.assertFalse(champs.lecture_valide(brut_base(lat=91.0)))
        self.assertFalse(champs.lecture_valide(brut_base(lng=-181.0)))
        self.assertFalse(champs.lecture_valide(brut_base(lat=None)))

    def test_avion_inconnu(self):
        self.assertFalse(champs.lecture_valide(brut_base(titre=b"")))
        self.assertFalse(champs.lecture_valide(brut_base(titre=None)))

    def test_hauteur_sol_absente(self):
        self.assertFalse(champs.lecture_valide(brut_base(alt_sol=None)))


class TestAvion(unittest.TestCase):
    def test_extraction(self):
        avion = champs.extraire_avion(brut_base())
        self.assertEqual(avion["titre"], "C172SP G1000 Cargo")
        self.assertEqual(avion["modele_brut"], "ATCCOM.AC_MODEL C172.0.text")
        self.assertEqual(avion["immatriculation"], "F-BOFN")
        self.assertIsNone(avion["compagnie"])


if __name__ == "__main__":
    unittest.main()
