"""Contrat enregistreur ↔ serveur : le code RÉEL de l'enregistreur envoie à un vrai serveur Cockpit (uvicorn, vrai port).

Deux projets, un seul contrat : tout désaccord entre ce que l'enregistreur écrit et ce que le
serveur accepte apparaît ici, avant d'apparaître sur le PC.
"""

import logging
import sys
import tempfile
import threading
import unittest
import uuid
from pathlib import Path

from aides import F18_VOL, RACINE, sans_lieux, sessions_f18, T0, vol_reel
from serveur_reel import ServeurReel

sys.path.insert(0, str(RACINE / "enregistreur"))


import analyse  # noqa: E402
import traitement  # noqa: E402
import stockage  # noqa: E402
from cockpit_enr.boucle import Enregistreur  # noqa: E402
from cockpit_enr.config import Configuration  # noqa: E402
from cockpit_enr.envoi import Expediteur  # noqa: E402
from cockpit_enr.tampon import Tampon  # noqa: E402
from outils.faux_simulateur import HorlogeFausse, SimulateurAbsent, SimulateurScenario, vol_court  # noqa: E402

logging.getLogger("cockpit").setLevel(logging.CRITICAL)


def enregistrer_avec_l_enregistreur(dossier: Path) -> Tampon:
    """Le vrai Enregistreur lit un vol fictif et remplit un tampon, comme sur le PC."""
    config = Configuration(dossier_tampon=dossier / "tampon")
    tampon = Tampon(config.dossier_tampon)
    horloge = HorlogeFausse(epoch_ms_depart=T0)
    arret = threading.Event()
    restants = [vol_court()]

    def creer():
        if restants:
            return SimulateurScenario(horloge, restants.pop(0), apres="perte")
        arret.set()
        return SimulateurAbsent()

    Enregistreur(config, tampon, creer, horloge).executer(arret)
    return tampon


class TestContrat(unittest.TestCase):
    def test_un_vol_enregistre_par_l_enregistreur_est_accepte_par_le_serveur(self):
        with ServeurReel() as serveur, tempfile.TemporaryDirectory() as tmp:
            tampon = enregistrer_avec_l_enregistreur(Path(tmp))
            vol = tampon.vols()[0]
            nombre = sum(len(tampon.lire_json(c)["echantillons"]) for _, c in tampon.lots_a_envoyer(vol))
            self.assertGreater(nombre, 500)
            self.assertEqual(Expediteur(tampon, serveur.url, delai_s=10).cycle(), "ok")
            self.assertEqual(tampon.vols(), [])                    # le tampon s'est vidé : tout a reçu un 2xx
            connexion = serveur.connexion()
            try:
                recu = stockage.detail(connexion, vol.uuid)
                self.assertEqual(recu["statut"], "termine")
                self.assertEqual(recu["nb_echantillons"], nombre)
                self.assertEqual(recu["avion"]["immatriculation"], "F-BOFN")
                self.assertEqual(recu["cause_fin"], "deconnexion")
                self.assertIsNone(recu["analyse"]["erreur"])
                self.assertEqual(recu["analyse"]["version"], analyse.VERSION_ANALYSE)
            finally:
                connexion.close()

    def test_un_vol_envoye_deux_fois_ne_cree_ni_doublon_ni_erreur(self):
        with ServeurReel() as serveur, tempfile.TemporaryDirectory() as tmp:
            tampon = enregistrer_avec_l_enregistreur(Path(tmp))
            vol = tampon.vols()[0]
            sauvegarde = {c.name: c.read_bytes() for _, c in tampon.lots_a_envoyer(vol)}
            entete = (vol.dossier / "en-tete.json").read_bytes()
            fin = (vol.dossier / "fin.json").read_bytes()
            Expediteur(tampon, serveur.url, delai_s=10).cycle()
            # le tampon est redéposé à l'identique (arrêt entre l'envoi et l'effacement)
            nouveau = vol.dossier
            nouveau.mkdir()
            (nouveau / "en-tete.json").write_bytes(entete)
            (nouveau / "fin.json").write_bytes(fin)
            for nom, contenu in sauvegarde.items():
                (nouveau / nom).write_bytes(contenu)
            self.assertEqual(Expediteur(tampon, serveur.url, delai_s=10).cycle(), "ok")
            self.assertEqual(tampon.vols(), [])
            connexion = serveur.connexion()
            try:
                self.assertEqual(len(stockage.lister(connexion)), 1)
            finally:
                connexion.close()

    def _envoyer_vol_reel(self, nom: str, serveur, tampon: Tampon) -> tuple[str, list, list]:
        return self._envoyer(vol_reel(nom), serveur, tampon)

    def _envoyer(self, vol, serveur, tampon: Tampon) -> tuple[str, list, list]:
        en_tete, echantillons, evenements, fin, lots = vol
        identifiant = str(uuid.uuid4())
        tampon.creer_vol(identifiant, en_tete)
        for numero in sorted(lots, key=int):
            tampon.ecrire_lot(identifiant, int(numero), lots[numero])
        tampon.clore_vol(identifiant, fin)
        self.assertEqual(Expediteur(tampon, serveur.url, delai_s=10).cycle(), "ok")
        return identifiant, echantillons, evenements

    def test_vols_reels_par_le_vrai_circuit_donnent_l_analyse_attendue(self):
        with ServeurReel() as serveur, tempfile.TemporaryDirectory() as tmp:
            tampon = Tampon(Path(tmp) / "tampon")
            connexion = serveur.connexion()
            try:
                identifiant, echantillons, evenements = self._envoyer_vol_reel("toulouse", serveur, tampon)
                vol = stockage.detail(connexion, identifiant)
                # l'analyse reçue par le circuit réseau = l'analyse directe (sans les aéroports, ajoutés par le service) ; avec eux = celle du service
                self.assertEqual(sans_lieux(vol["analyse"]["resultat"]), analyse.analyser(echantillons))
                self.assertEqual(vol["analyse"]["resultat"], traitement.analyser_et_situer(echantillons))
                atterrissage = vol["analyse"]["resultat"]["atterrissages"][0]
                self.assertAlmostEqual(atterrissage["vz_contact"], -51.6, delta=0.1)      # FsHub et LRM : −51
                identifiant, echantillons, evenements = self._envoyer_vol_reel("rebond_violent", serveur, tampon)
                vol = stockage.detail(connexion, identifiant)
                self.assertEqual([a["type"] for a in vol["analyse"]["resultat"]["atterrissages"]], ["rebond", "atterrissage"])
                # enregistreur lancé dans un simulateur en pause : 15 s entièrement figées, pas un vol
                identifiant, _, _ = self._envoyer_vol_reel("debut_en_vol", serveur, tampon)
                self.assertIsNone(stockage.detail(connexion, identifiant))
                self.assertEqual(len(stockage.lister(connexion)), 2)
            finally:
                connexion.close()

    def test_f18_lance_en_l_air_un_vol_et_pas_cinq(self):
        """Les cinq sessions du F-18 du 15/12/2026, dans l'ordre : les quatre écrans de chargement sont écartés (l'enregistreur vide
        son tampon), le vol lancé et quitté en l'air est gardé avec sa trace."""
        with ServeurReel() as serveur, tempfile.TemporaryDirectory() as tmp:
            tampon = Tampon(Path(tmp) / "tampon")
            recus = [self._envoyer(session, serveur, tampon)[0] for session in sessions_f18()]
            connexion = serveur.connexion()
            try:
                [vol] = stockage.lister(connexion)
                self.assertEqual(vol["uuid"], recus[F18_VOL])
                self.assertEqual((vol["resume"]["debut_en_vol"], vol["resume"]["fin_en_vol"]), (True, True))
                self.assertEqual([t["uuid"] for t in stockage.traces(connexion, 1)], [vol["uuid"]])
                self.assertEqual(tampon.vols(), [])
            finally:
                connexion.close()

    def test_serveur_arrete_puis_relance_l_enregistreur_ne_perd_rien(self):
        with tempfile.TemporaryDirectory() as tmp:
            tampon = enregistrer_avec_l_enregistreur(Path(tmp))
            with ServeurReel() as serveur:
                url_morte = serveur.url
            # le serveur est arrêté : le tampon garde tout
            self.assertEqual(Expediteur(tampon, url_morte, delai_s=2).cycle(), "indisponible")
            self.assertEqual(len(tampon.vols()), 1)
            with ServeurReel() as serveur:
                self.assertEqual(Expediteur(tampon, serveur.url, delai_s=10).cycle(), "ok")
                self.assertEqual(tampon.vols(), [])
                connexion = serveur.connexion()
                try:
                    self.assertEqual(len(stockage.lister(connexion)), 1)
                finally:
                    connexion.close()


if __name__ == "__main__":
    unittest.main()
