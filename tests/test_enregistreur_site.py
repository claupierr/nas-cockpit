"""Enregistreur vu du site : réglages de fonctionnement, prise de contact, archive téléchargée prête à l'emploi."""

import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from aides import RACINE

from fastapi.testclient import TestClient

import configuration
import paquet_enregistreur
import principal
import reglages
import reglages_application
import stockage

sys.path.insert(0, str(RACINE / "enregistreur"))
from cockpit_enr import VERSION  # noqa: E402
from cockpit_enr.config import SPEC_SITE, Configuration, appliquer_reglages_site, charger  # noqa: E402

ZIP = "/api/enregistreur/cockpit-enregistreur.zip"


class TestReglagesDeFonctionnement(unittest.TestCase):
    def test_bornes_et_defauts_identiques_dans_l_enregistreur(self):
        self.assertEqual({cle: (type(defaut), mini, maxi) for cle, (defaut, mini, maxi) in reglages_application.BORNES_ENREGISTREUR.items()}, SPEC_SITE)
        self.assertEqual(appliquer_reglages_site(Configuration(), reglages.REGLAGES_DEFAUT["enregistreur"]), Configuration())

    def test_valeurs_refusees(self):
        for groupe, cle, valeurs in (("application", "inactif_min", (0, 1441, 1.5, True, "30", None, float("nan"))),
                                     ("application", "corps_max_mo", (0, 65)),
                                     ("enregistreur", "lot_max_echantillons", (9, 601, 10.5)),
                                     ("enregistreur", "seuil_vitesse_sortie_kt", (31,))):         # au-dessus de la vitesse d'entrée
            for valeur in valeurs:
                with self.subTest(cle=cle, valeur=valeur), self.assertRaisesRegex(ValueError, groupe):
                    reglages.verifier(groupe, {**reglages.REGLAGES_DEFAUT[groupe], cle: valeur})

    def test_groupe_incomplet_refuse_plutot_que_remis_a_l_origine(self):
        with self.assertRaises(ValueError):
            reglages.verifier("application", {"inactif_min": 45})

    def test_ancien_dernier_jour_fshub_oublie(self):
        """Réglage retiré le 21/12/2026 : encore présent dans une base, il est oublié et le groupe reste enregistrable."""
        application = reglages.fusionner({"application": {"inactif_min": 45, "fshub_dernier_jour": "2026-11-22"}})["application"]
        self.assertEqual(application, {**reglages.REGLAGES_DEFAUT["application"], "inactif_min": 45})
        self.assertEqual(reglages.verifier("application", application), application)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(mock.patch.object(configuration, "BASE", Path(tmp.name) / "cockpit.sqlite"))
        self.client = self.enterContext(TestClient(principal.app))

    def regler(self, groupe, **valeurs):
        reponse = self.client.patch("/api/reglages", json={groupe: {**reglages.REGLAGES_DEFAUT[groupe], **valeurs}})
        self.assertEqual(reponse.status_code, 200, reponse.text)


class TestContact(Base):
    def test_jamais_vu_puis_vu(self):
        self.assertEqual(self.client.get("/api/enregistreur").json(), {"version": VERSION, "vu": None})
        self.regler("enregistreur", seuil_altitude_ft=250)
        recu = self.client.post("/api/enregistreur/contact", json={"version": "0.3.0"}).json()
        self.assertEqual((recu["version"], recu["reglages"]["seuil_altitude_ft"]), (VERSION, 250))
        vu = self.client.get("/api/enregistreur").json()["vu"]
        self.assertEqual(vu["version"], "0.3.0")
        self.assertLess(abs(stockage.maintenant_ms() - vu["date"]), 60_000)

    def test_version_invalide(self):
        for corps in ({}, {"version": 3}, {"version": "<b>"}, {"version": "1" * 21}):
            self.assertEqual(self.client.post("/api/enregistreur/contact", json=corps).status_code, 422)
        self.assertIsNone(self.client.get("/api/enregistreur").json()["vu"])


class TestLimites(Base):
    def test_taille_maximale_suivie_sans_redemarrage(self):
        envoyer = lambda mo: self.client.patch("/api/reglages", content=b"x" * (mo * 1024 * 1024), headers={"Content-Type": "application/json"}).status_code  # noqa: E731
        self.assertEqual(envoyer(3), 413)
        self.regler("application", corps_max_mo=4)
        self.assertEqual(envoyer(3), 422)              # accepté par la garde, refusé ensuite : ce n'est pas du JSON


class TestArchive(Base):
    def archive(self, adresse="http://192.168.1.20:8102"):
        reponse = self.client.get(ZIP, params={"adresse": adresse})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertIn("attachment", reponse.headers["content-disposition"])
        return zipfile.ZipFile(io.BytesIO(reponse.content))

    def test_contenu(self):
        noms = {n.removeprefix("Cockpit-Enregistreur/") for n in self.archive().namelist()}
        attendus = {"lancer_enregistreur.bat", "lancer_enregistreur.py", "requirements.txt", ".env", "cockpit_enr/liaison.py", "outils/faux_simulateur.py"}
        self.assertLessEqual(attendus, noms)
        self.assertFalse([n for n in noms if n.startswith("tests/") or "__pycache__" in n or "journal" in n and not n.endswith(".py")])

    def test_rien_de_personnel_ne_part(self):
        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp)
            for nom in ("cockpit_enr/__init__.py", ".env", "reglages-site.json", "tampon/rejets/x/raison.txt", "journal/enregistreur.log", ".venv/Lib/a.py"):
                (dossier / nom).parent.mkdir(parents=True, exist_ok=True)
                (dossier / nom).write_text("prive", encoding="utf-8")
            with mock.patch.object(paquet_enregistreur, "DOSSIER", dossier):
                archive = zipfile.ZipFile(io.BytesIO(paquet_enregistreur.construire("http://nas:8102")))
        self.assertEqual(set(archive.namelist()), {"Cockpit-Enregistreur/cockpit_enr/__init__.py", "Cockpit-Enregistreur/.env"})
        self.assertNotIn(b"prive", archive.read("Cockpit-Enregistreur/.env"))

    def test_le_env_est_lu_par_l_enregistreur_et_le_bat_garde_ses_fins_de_ligne(self):
        archive = self.archive("http://mon-nas.local:8102/")
        with tempfile.TemporaryDirectory() as tmp:
            archive.extractall(tmp)
            dossier = Path(tmp) / "Cockpit-Enregistreur"
            self.assertEqual(charger(dossier / ".env", environ={}).url, "http://mon-nas.local:8102")
            self.assertEqual((dossier / "lancer_enregistreur.bat").read_bytes(), (RACINE / "enregistreur" / "lancer_enregistreur.bat").read_bytes())

    def test_adresses(self):
        for ok in ("http://nas:8102", "https://cockpit.exemple.fr", "http://[fd7a::1]:8102", "http://nas/cockpit/"):
            self.assertEqual(self.client.get(ZIP, params={"adresse": ok}).status_code, 200, ok)
        for refusee in ("", "nas:8102", "ftp://nas", "http://", "http://a b", "http://nas:8102\r\nCOCKPIT_DOSSIER_TAMPON=x", "http://moi:secret@nas", 'http://nas"', "http://%PATH%"):
            self.assertEqual(self.client.get(ZIP, params={"adresse": refusee}).status_code, 422, refusee)


if __name__ == "__main__":
    unittest.main()
