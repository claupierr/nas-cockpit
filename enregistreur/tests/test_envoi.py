import logging
import tempfile
import unittest
import uuid
from pathlib import Path

from cockpit_enr.envoi import Expediteur
from cockpit_enr.tampon import Tampon
from outils.faux_serveur import FauxServeur

logging.getLogger("cockpit").setLevel(logging.CRITICAL)


def vol(tampon, lots=3, avec_fin=True, nombre_annonce=None, identifiant=None, debut=1000):
    identifiant = identifiant or str(uuid.uuid4())
    tampon.creer_vol(identifiant, {"format": 1, "debut_utc": debut, "avion": {"titre": "X"}})
    for n in range(lots):
        tampon.ecrire_lot(identifiant, n, {"format": 1, "echantillons": [{"t": debut + n}], "evenements": []})
    if avec_fin:
        tampon.clore_vol(identifiant, {"lots": lots if nombre_annonce is None else nombre_annonce,
                                       "fin_utc": debut + 100, "cause": "test"})
    return identifiant


class BaseEnvoi(unittest.TestCase):
    panne = 0

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tampon = Tampon(Path(self._tmp.name) / "tampon")
        self.serveur = FauxServeur(panne=self.panne).demarrer()
        self.expediteur = Expediteur(self.tampon, self.serveur.url, delai_s=3.0)

    def tearDown(self):
        self.serveur.arreter()
        self._tmp.cleanup()


class TestEnvoiNormal(BaseEnvoi):
    def test_vol_complet_recu_puis_efface_du_tampon(self):
        identifiant = vol(self.tampon, lots=3)
        self.assertEqual(self.expediteur.cycle(), "ok")
        recu = self.serveur.vols[identifiant]
        self.assertEqual(sorted(recu["lots"]), [0, 1, 2])
        self.assertEqual(recu["fin"]["lots"], 3)
        self.assertEqual(self.tampon.vols(), [])
        self.assertEqual(self.expediteur.cycle(), "rien")

    def test_ordre_des_requetes(self):
        vol(self.tampon, lots=2)
        self.expediteur.cycle()
        methodes = [(m, c.split("/")[-1] if "lots" not in c else "lot" + c.split("/")[-1], s)
                    for m, c, s in self.serveur.requetes]
        self.assertEqual([m for m, _, _ in methodes], ["PUT", "PUT", "PUT", "POST"])
        self.assertEqual([n for _, n, _ in methodes][1:], ["lot0", "lot1", "fin"])

    def test_vol_en_cours_envoie_ses_lots_sans_fin_ni_effacement(self):
        identifiant = vol(self.tampon, lots=2, avec_fin=False)
        self.assertEqual(self.expediteur.cycle(), "ok")
        self.assertEqual(sorted(self.serveur.vols[identifiant]["lots"]), [0, 1])
        self.assertIsNone(self.serveur.vols[identifiant]["fin"])
        self.assertEqual(len(self.tampon.vols()), 1)              # toujours là : pas terminé
        self.tampon.ecrire_lot(identifiant, 2, {"format": 1, "echantillons": [{"t": 1}], "evenements": []})
        self.tampon.clore_vol(identifiant, {"lots": 3, "fin_utc": 5, "cause": "test"})
        self.expediteur.cycle()
        self.assertEqual(sorted(self.serveur.vols[identifiant]["lots"]), [0, 1, 2])   # 0 et 1 pas renvoyés
        self.assertEqual(self.tampon.vols(), [])

    def test_renvoi_idempotent(self):
        identifiant = vol(self.tampon, lots=2)
        self.expediteur.cycle()
        vol(self.tampon, lots=2, identifiant=identifiant)       # même vol, mêmes contenus, redéposé
        self.assertEqual(self.expediteur.cycle(), "ok")
        self.assertEqual(self.tampon.vols(), [])
        self.assertNotIn(409, [s for _, _, s in self.serveur.requetes])

    def test_plusieurs_vols_du_plus_ancien_au_plus_recent(self):
        recent = vol(self.tampon, debut=5000)
        ancien = vol(self.tampon, debut=1000)
        self.expediteur.cycle()
        premiers = [c for m, c, s in self.serveur.requetes if m == "PUT" and "lots" not in c]
        self.assertEqual(premiers, [f"/api/vols/{ancien}", f"/api/vols/{recent}"])


class TestConcurrence(BaseEnvoi):
    def test_deux_cycles_en_meme_temps_ne_se_marchent_pas_dessus(self):
        # reproduit l'arrêt de l'enregistreur : le fil d'arrière-plan et la vidange finale envoient en même temps
        import threading
        identifiants = [vol(self.tampon, lots=6, debut=1000 + n) for n in range(4)]
        erreurs = []

        def envoyer():
            try:
                self.expediteur.cycle()
            except Exception as erreur:  # noqa: BLE001 - le test veut voir toute erreur
                erreurs.append(erreur)

        fils = [threading.Thread(target=envoyer) for _ in range(6)]
        for fil in fils:
            fil.start()
        for fil in fils:
            fil.join(timeout=30)
        self.assertEqual(erreurs, [])
        for identifiant in identifiants:
            self.assertIsNotNone(self.serveur.vols[identifiant]["fin"])
        self.assertEqual(self.tampon.vols(), [])


class TestRefus(BaseEnvoi):
    def test_lot_en_conflit_rejette_le_vol_sans_bloquer_les_autres(self):
        mauvais = vol(self.tampon, lots=2, debut=1000)
        bon = vol(self.tampon, lots=1, debut=2000)
        self.serveur.vols[mauvais] = {"entete": {}, "lots": {0: {"echantillons": [{"t": 999}], "evenements": [],
                                                                  "format": 1}}, "fin": None}
        self.assertEqual(self.expediteur.cycle(), "ok")
        self.assertTrue((self.tampon.dossier / "rejets" / mauvais / "raison.txt").exists())
        self.assertIn("409", (self.tampon.dossier / "rejets" / mauvais / "raison.txt").read_text(encoding="utf-8"))
        self.assertIsNotNone(self.serveur.vols[bon]["fin"])
        self.assertEqual(self.tampon.vols(), [])

    def test_fin_annoncant_trop_de_lots_est_refusee(self):
        identifiant = vol(self.tampon, lots=2, nombre_annonce=3)
        self.expediteur.cycle()
        self.assertTrue((self.tampon.dossier / "rejets" / identifiant).exists())


class TestPanne(BaseEnvoi):
    panne = 2

    def test_service_indisponible_puis_rétabli_sans_rien_perdre(self):
        identifiant = vol(self.tampon, lots=3)
        self.assertEqual(self.expediteur.cycle(), "indisponible")     # 503 sur l'en-tête
        self.assertEqual(len(self.tampon.vols()), 1)
        self.assertEqual(self.expediteur.cycle(), "indisponible")     # 503 encore
        self.assertEqual(self.expediteur.cycle(), "ok")
        self.assertEqual(sorted(self.serveur.vols[identifiant]["lots"]), [0, 1, 2])
        self.assertEqual(self.tampon.vols(), [])


class TestServeurInjoignable(unittest.TestCase):
    def test_connexion_refusee_garde_tout(self):
        with tempfile.TemporaryDirectory() as tmp:
            tampon = Tampon(Path(tmp) / "tampon")
            vol(tampon)
            serveur = FauxServeur().demarrer()
            url = serveur.url
            serveur.arreter()                                         # le port se ferme
            expediteur = Expediteur(tampon, url, delai_s=2.0)
            self.assertEqual(expediteur.cycle(), "indisponible")
            self.assertEqual(len(tampon.vols()), 1)


if __name__ == "__main__":
    unittest.main()
