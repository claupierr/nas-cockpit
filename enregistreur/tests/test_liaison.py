"""Prise de contact au lancement : réglages du site, dernier jeu reçu si Cockpit est injoignable, jamais d'arrêt."""

import json
import logging
import tempfile
import unittest
from pathlib import Path

from cockpit_enr import VERSION, liaison
from cockpit_enr.config import Configuration
from outils.faux_serveur import FauxServeur

journal = logging.getLogger("cockpit.test-liaison")
ETEINT = "http://127.0.0.1:9"                       # port « discard » : personne n'écoute


class TestLiaison(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dossier = Path(tmp.name)

    def site(self, reglages, version=VERSION):
        serveur = FauxServeur().demarrer()
        self.addCleanup(serveur.arreter)
        serveur.reglages, serveur.version = reglages, version
        return serveur

    def configurer(self, url):
        with self.assertLogs(journal, "INFO") as messages:
            config = liaison.configurer(Configuration(url=url), self.dossier, journal)
        return config, "\n".join(messages.output)

    def test_reglages_recus_et_version_annoncee(self):
        serveur = self.site({"seuil_altitude_ft": 250, "lot_max_echantillons": 300})
        config, messages = self.configurer(serveur.url)
        self.assertEqual((config.seuil_altitude_ft, config.lot_max_echantillons, config.calme_s), (250.0, 300, 5.0))
        self.assertEqual(serveur.contacts, [{"version": VERSION}])
        self.assertIn("relié à Cockpit", messages)
        self.assertNotIn("télécharger", messages)

    def test_site_injoignable_derniers_reglages_recus(self):
        self.configurer(self.site({"pause_max_s": 900}).url)
        config, messages = self.configurer(ETEINT)
        self.assertEqual(config.pause_max_s, 900.0)
        self.assertIn("injoignable", messages)
        self.assertIn("COCKPIT_URL", messages)

    def test_site_injoignable_au_tout_premier_lancement(self):
        config, _ = self.configurer(ETEINT)
        self.assertEqual(config, Configuration(url=ETEINT))

    def test_autre_version_fournie_par_le_site(self):
        _, messages = self.configurer(self.site({}, version="9.9.9").url)
        self.assertIn("9.9.9", messages)

    def test_site_trop_ancien(self):
        serveur = self.site(None)                   # route absente : 404
        config, messages = self.configurer(serveur.url)
        self.assertEqual(config, Configuration(url=serveur.url))
        self.assertIn("404", messages)

    def test_reglages_hors_limites_refuses_en_entier(self):
        config, messages = self.configurer(self.site({"pause_max_s": 900, "lot_max_echantillons": 5000}).url)
        self.assertEqual((config.pause_max_s, config.lot_max_echantillons), (600.0, 500))
        self.assertIn("lot_max_echantillons", messages)

    def test_cache_abime(self):
        (self.dossier / liaison.NOM_CACHE).write_text("{", encoding="utf-8")
        config, messages = self.configurer(ETEINT)
        self.assertEqual(config.pause_max_s, 600.0)
        self.assertIn("illisible", messages)
        (self.dossier / liaison.NOM_CACHE).write_text(json.dumps([1]), encoding="utf-8")
        self.assertIn("illisible", self.configurer(ETEINT)[1])


if __name__ == "__main__":
    unittest.main()
