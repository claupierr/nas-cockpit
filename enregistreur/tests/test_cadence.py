import unittest

from cockpit_enr.cadence import Cadence


def lecture(sol, alt_sol, vs_sol):
    return {"sol": 1.0 if sol else 0.0, "alt_sol": alt_sol, "vs_sol": vs_sol}


class TestCadence(unittest.TestCase):
    def setUp(self):
        self.c = Cadence(seuil_altitude_ft=100, seuil_vitesse_entree_kt=30, seuil_vitesse_sortie_kt=25, calme_s=5)

    def test_croisiere_et_parking_restent_lents(self):
        self.assertFalse(self.c.rapide(lecture(False, 3000, 110), False, 0.0))
        self.assertFalse(self.c.rapide(lecture(True, 4, 0), False, 1.0))
        self.assertFalse(self.c.rapide(lecture(True, 4, 20), False, 2.0))  # roulage lent

    def test_course_de_decollage_passe_en_rapide(self):
        self.assertFalse(self.c.rapide(lecture(True, 4, 29), False, 0.0))
        self.assertTrue(self.c.rapide(lecture(True, 4, 31), False, 1.0))

    def test_sous_le_seuil_d_altitude(self):
        self.assertTrue(self.c.rapide(lecture(False, 99, 70), False, 0.0))
        self.assertFalse(self.c.rapide(lecture(False, 101, 70), False, 100.0))

    def test_maintien_apres_la_phase(self):
        self.assertTrue(self.c.rapide(lecture(False, 50, 70), False, 10.0))
        self.assertTrue(self.c.rapide(lecture(False, 300, 70), False, 14.9))   # encore dans les 5 s
        self.assertFalse(self.c.rapide(lecture(False, 300, 70), False, 15.1))

    def test_hysteresis_du_roulage(self):
        self.assertTrue(self.c.rapide(lecture(True, 4, 31), False, 0.0))
        # entre 25 et 30 kt on RESTE en phase critique (pas d'oscillation) ...
        t = 1.0
        for vitesse in (29, 27, 26):
            self.assertTrue(self.c.rapide(lecture(True, 4, vitesse), False, t))
            t += 1.0
        # ... sous 25 kt la phase finit, le maintien de 5 s court encore, puis lent
        self.assertTrue(self.c.rapide(lecture(True, 4, 24), False, t))
        self.assertFalse(self.c.rapide(lecture(True, 4, 24), False, t + 6.0))
        # et entre 25 et 30 on n'y rentre plus tant qu'on n'a pas dépassé 30
        self.assertFalse(self.c.rapide(lecture(True, 4, 28), False, t + 7.0))

    def test_pause_force_le_lent(self):
        self.assertFalse(self.c.rapide(lecture(False, 20, 70), True, 0.0))

    def test_mesure_absente_ne_declenche_pas(self):
        self.assertFalse(self.c.rapide({"sol": None, "alt_sol": 10.0, "vs_sol": 50.0}, False, 0.0))
        self.assertFalse(self.c.rapide({}, False, 1.0))


if __name__ == "__main__":
    unittest.main()
