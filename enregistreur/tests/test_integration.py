"""Enregistreur -> tampon -> expéditeur -> faux serveur : le vol arrive entier, identique, et le tampon se vide."""

import logging
import tempfile
import unittest

from aides import executer
from cockpit_enr.envoi import Expediteur
from outils.faux_serveur import FauxServeur
from outils.faux_simulateur import vol_court

logging.getLogger("cockpit").setLevel(logging.CRITICAL)


class TestDeBoutEnBout(unittest.TestCase):
    def test_vol_recu_a_l_identique(self):
        with tempfile.TemporaryDirectory() as tmp:
            tampon, enregistreur, _ = executer([vol_court()], tmp, lot_max_echantillons=150)
            vol = tampon.vols()[0]
            attendu = {n: tampon.lire_json(chemin) for n, chemin in tampon.lots_a_envoyer(vol)}
            self.assertGreater(len(attendu), 1)
            serveur = FauxServeur().demarrer()
            try:
                expediteur = Expediteur(tampon, serveur.url, delai_s=3.0)
                self.assertEqual(expediteur.cycle(), "ok")
                recu = serveur.vols[vol.uuid]
                self.assertEqual(recu["lots"], attendu)                       # octet pour octet, lot par lot
                self.assertEqual(recu["fin"]["lots"], len(attendu))
                self.assertEqual(recu["fin"]["cause"], "deconnexion")
                self.assertEqual(recu["entete"]["avion"]["immatriculation"], "F-BOFN")
                self.assertEqual(tampon.vols(), [])
                self.assertEqual(serveur.evenements(vol.uuid), [])
                self.assertEqual(expediteur.cycle(), "rien")
            finally:
                serveur.arreter()

    def test_coupure_du_nas_en_cours_de_route_aucun_echantillon_perdu(self):
        with tempfile.TemporaryDirectory() as tmp:
            tampon, _, _ = executer([vol_court()], tmp, lot_max_echantillons=150)
            vol = tampon.vols()[0]
            total = sum(len(tampon.lire_json(c)["echantillons"]) for _, c in tampon.lots_a_envoyer(vol))
            serveur = FauxServeur(panne=3).demarrer()                          # trois refus 503 d'affilée
            try:
                expediteur = Expediteur(tampon, serveur.url, delai_s=3.0)
                etats = [expediteur.cycle() for _ in range(5)]
                self.assertEqual(etats[:3], ["indisponible"] * 3)
                self.assertEqual(etats[3], "ok")
                self.assertEqual(len(serveur.echantillons(vol.uuid)), total)
                self.assertEqual(tampon.vols(), [])
            finally:
                serveur.arreter()


if __name__ == "__main__":
    unittest.main()
