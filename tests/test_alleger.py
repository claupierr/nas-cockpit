"""Commande alleger.py : nettoyage d'une base d'avant le 19/12/2026 (mesures en trop, sessions fantômes, vols FsHub), et rien au second passage."""

import contextlib
import io
import json
import tempfile
import unittest
import uuid
import zlib
from pathlib import Path

from aides import F18_VOL, sessions_f18, vol_reel

import alleger
import analyse
import configuration
import reception
import stockage
import traitement
from sources.fshub import client as source_fshub
from sources.fshub import construction
from test_fshub_import import geo, ligne, vol


class TestAlleger(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        racine = Path(self._tmp.name)
        ancien = configuration.BASE, configuration.FSHUB
        self.addCleanup(lambda: (setattr(configuration, "BASE", ancien[0]), setattr(configuration, "FSHUB", ancien[1])))
        configuration.BASE, configuration.FSHUB = racine / "cockpit.sqlite", racine / "fshub"
        stockage.initialiser(configuration.BASE)
        self.connexion = stockage.ouvrir(configuration.BASE)
        self.addCleanup(self.connexion.close)

    def ancien_vol(self, donnees, clore=True) -> str:
        """Vol tel que l'ancien serveur l'enregistrait : lots complets, sans passer par la réception."""
        entete, _, _, fin, lots = donnees
        identifiant = str(uuid.uuid4())
        stockage.deposer_entete(self.connexion, identifiant, entete)
        for numero, lot in lots.items():
            stockage.deposer_lot(self.connexion, identifiant, int(numero), lot)
        if clore:
            stockage.cloturer(self.connexion, identifiant, {"interrompu": False, **fin})
            traitement.analyser_vol(self.connexion, stockage.identifiant(self.connexion, identifiant))
        return identifiant

    def vol_importe(self) -> None:
        cache = source_fshub.Cache(configuration.FSHUB)
        v, g = vol(100), geo(ligne(61))
        cache.ecrire_vols([v])
        cache.ecrire_trace(100, g)
        [produit] = construction.construire_vols(v, g)
        produit["resultat"]["resume"]["tas_max_kt"] = None                    # marque d'un import d'avant l'allègement
        stockage.importer_vols(self.connexion, 100, [produit])

    def lancer(self, *arguments) -> str:
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            self.assertEqual(alleger.main(list(arguments)), 0)
        return sortie.getvalue()

    def contenus(self):
        return [tuple(r) for r in self.connexion.execute("SELECT * FROM lots ORDER BY vol_id, numero")]

    def test_nettoyage_puis_second_passage_sans_effet(self):
        toulouse = self.ancien_vol(vol_reel("toulouse"))
        f18 = [self.ancien_vol(session) for session in sessions_f18()]
        self.vol_importe()
        avant = {u: stockage.detail(self.connexion, u)["analyse"]["resultat"] for u in (toulouse, f18[F18_VOL])}
        contenus = self.contenus()

        texte = self.lancer("--simuler")
        self.assertIn("Vols à alléger : 2", texte)
        self.assertIn("à supprimer : 4", texte)
        self.assertIn("FsHub à reconstruire : 1", texte)
        self.assertEqual(self.contenus(), contenus, "la simulation n'écrit rien")

        self.lancer()
        self.assertEqual({v["uuid"] for v in stockage.lister(self.connexion) if v["simulateur"] != "FsHub"}, {toulouse, f18[F18_VOL]})
        for u, resultat in avant.items():
            detail = stockage.detail(self.connexion, u)
            self.assertEqual(detail["analyse"]["resultat"], resultat, "l'analyse ne change pas")
            self.assertNotIn("nb_moteurs", detail["avion"])
        for ligne_lot in self.connexion.execute("SELECT empreinte, contenu FROM lots"):
            lot = json.loads(zlib.decompress(ligne_lot["contenu"]))
            self.assertEqual(ligne_lot["empreinte"], reception.empreinte(lot))
            for e in lot["echantillons"]:
                self.assertEqual(set(e), set(reception.CHAMPS_ECHANTILLON))
        [copie] = (configuration.BASE.parent / "sauvegardes").glob("avant-allegement-*.sqlite")
        complete = stockage.ouvrir(copie)
        try:
            self.assertEqual([tuple(r) for r in complete.execute("SELECT * FROM lots ORDER BY vol_id, numero")], contenus, "copie complète d'abord")
        finally:
            complete.close()

        self.assertIn("Rien à faire", self.lancer())
        self.assertEqual(len(list((configuration.BASE.parent / "sauvegardes").iterdir())), 1, "pas de seconde copie")

    def test_renvoi_de_l_ancien_enregistreur_reconnu_apres_le_nettoyage(self):
        donnees = vol_reel("toulouse")
        identifiant = self.ancien_vol(donnees)
        self.lancer()
        for numero, lot in donnees[4].items():
            self.assertEqual(stockage.deposer_lot(self.connexion, identifiant, int(numero), reception.valider_lot(lot)), "deja_recu")

    def test_vol_en_cours_rien_n_est_fait(self):
        self.ancien_vol(vol_reel("toulouse"), clore=False)
        contenus = self.contenus()
        with self.assertRaises(SystemExit) as arret:
            self.lancer()
        self.assertIn("en cours", str(arret.exception))
        self.assertEqual(self.contenus(), contenus)

    def test_version_d_analyse(self):
        self.assertEqual(analyse.VERSION_ANALYSE, 6)


if __name__ == "__main__":
    unittest.main()
