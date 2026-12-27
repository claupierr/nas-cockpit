"""Réglages d'interface mémorisés sur le serveur : valeurs par défaut, validation de chaque clé, persistance, routes."""

import tempfile
import threading
import unittest
from pathlib import Path

from aides import RACINE  # noqa: F401 - met serveur/ dans le chemin d'import

from fastapi.testclient import TestClient

import configuration
import principal
import reglages
import stockage


class TestValidation(unittest.TestCase):
    def refuse(self, cle, valeur, fragment=""):
        with self.assertRaises(ValueError) as contexte:
            reglages.verifier(cle, valeur)
        self.assertIn(fragment, str(contexte.exception))

    def test_defauts_valides(self):
        """Chaque valeur par défaut passe sa propre validation (sinon le premier enregistrement échouerait)."""
        for cle, valeur in reglages.REGLAGES_DEFAUT.items():
            with self.subTest(cle=cle):
                reglages.verifier(cle, valeur)

    def test_reglage_inconnu(self):
        self.refuse("couleur_du_ciel", "bleu", "inconnu")

    def test_fond_et_reglages_de_fond(self):
        self.assertEqual(reglages.verifier("fond", "photo-ign"), "photo-ign")
        for invalide in ("", None, 3, "a b", "x" * 31, "../etc"):
            self.refuse("fond", invalide)
        propre = reglages.verifier("fonds_reglages", {"osm": {"gamma": 1.234, "saturation": -1, "luminosite": 0.5}})
        self.assertEqual(propre, {"osm": {"gamma": 1.23, "saturation": -1.0, "luminosite": 0.5, "contraste": 0.0}})
        self.refuse("fonds_reglages", {"osm": {"gamma": 9}}, "gamma")
        self.refuse("fonds_reglages", {"osm": {"gamma": 1, "contraste": 1.5}}, "contraste")
        self.refuse("fonds_reglages", {"osm": {"gamma": True}}, "gamma")      # un booléen n'est pas un nombre
        self.refuse("fonds_reglages", {"osm": "x"})
        self.refuse("fonds_reglages", {f"f{i}": {} for i in range(21)})

    def test_fonds_relief_et_pente(self):
        """Fonds Relief et Pente : page d'un vol seulement ; opacité de l'ombrage, seuils et couleurs (mêmes règles que tracker)."""
        for fond in ("relief", "pente"):
            self.assertEqual(reglages.verifier("fond_vol", fond), fond)
            self.refuse("fond", fond, "page d'un vol")
            self.assertEqual(reglages.verifier("fonds_reglages", {fond: {}}), {fond: {"ombrage": 0.55}})
        propre = reglages.verifier("fonds_reglages", {
            "relief": {"ombrage": 1, "seuils": [0, 200.0, 400.5], "couleurs": ["#FFFFFF", "#00ff00", "#0000ff"]},
            "pente": {"ombrage": 0, "seuils": [10, 25], "couleurs": ["#ffffff", "#00ff00", "#0000ff"]}, "osm": {"gamma": 2}})
        self.assertEqual(propre["relief"], {"ombrage": 1.0, "seuils": [0, 200, 400.5], "couleurs": ["#ffffff", "#00ff00", "#0000ff"]})
        self.assertEqual(propre["pente"]["seuils"], [10, 25])
        self.assertEqual(propre["osm"]["gamma"], 2.0)
        for fond, reglage, motif in (
                ("relief", "x", "relief"), ("relief", {"ombrage": 1.2}, "ombrage"), ("relief", {"seuils": [0]}, "seuils"),
                ("relief", {"seuils": [0, 9001]}, "seuil"), ("relief", {"seuils": [200, 100]}, "croissants"),
                ("relief", {"seuils": [0, 100], "couleurs": ["#ffffff"]}, "couleurs"), ("relief", {"couleurs": ["blanc", "noir"]}, "couleurs"),
                ("pente", {"seuils": [0, 10]}, "strictement"), ("pente", {"seuils": [10, 90]}, "strictement"),
                ("pente", {"seuils": list(range(1, 14))}, "seuils"), ("pente", {"seuils": [10], "couleurs": ["#ffffff"] * 3}, "couleurs")):
            self.refuse("fonds_reglages", {fond: reglage}, motif)

    def test_ancienne_forme_du_fond_relief_oubliee(self):
        """Cases « couleurs » et « ombrage » d'avant le 19/12/2026 : oubliées à la lecture, sinon tout enregistrement serait refusé."""
        relu = reglages.fusionner({"fonds_reglages": {"relief": {"couleurs": True, "ombrage": True}, "osm": {"gamma": 2}}})["fonds_reglages"]
        self.assertEqual(relu, {"osm": {"gamma": 2}})
        garde = {"relief": {"ombrage": 0.7, "seuils": [0, 100]}}
        self.assertEqual(reglages.fusionner({"fonds_reglages": garde})["fonds_reglages"], garde)

    def test_projection(self):
        for valeur in ("mercator", "globe"):
            self.assertEqual(reglages.verifier("projection", valeur), valeur)
        for invalide in ("", None, True, "Globe", "lambert"):
            self.refuse("projection", invalide, "projection")

    def test_projection_de_la_page_vol_retiree(self):
        """Plus de globe sur la page d'un vol (01/12/2026) : le réglage n'existe plus, une valeur enregistrée est oubliée à la lecture."""
        self.refuse("projection_vol", "globe", "inconnu")
        self.assertNotIn("projection_vol", reglages.fusionner({"projection_vol": "globe"}))

    def test_periodes_et_avions(self):
        for g in reglages.GLISSANTES:
            self.assertEqual(reglages.verifier("periode", {"mode": "glissante", "valeur": g}), {"mode": "glissante", "valeur": g})
        self.assertEqual(reglages.verifier("periode", {"mode": "mois", "annee": 2025, "mois": 3, "valeur": "1a"}), {"mode": "mois", "annee": 2025, "mois": 3})
        self.assertEqual(reglages.verifier("periode", {"mode": "annee", "annee": 2024}), {"mode": "annee", "annee": 2024})
        self.assertEqual(reglages.verifier("periode", {"mode": "tout"}), {"mode": "tout"})
        self.refuse("periode", "30", "periode")                                          # l'ancienne forme n'est plus acceptée en écriture
        self.refuse("periode", {"mode": "glissante", "valeur": "1m"}, "glissante")
        self.refuse("periode", {"mode": "mois", "annee": 2025, "mois": 13}, "periode.mois")
        self.assertEqual(reglages.verifier("distance", {"mode": "plus", "seuil": 200}), {"mode": "plus", "seuil": 200})
        self.refuse("distance", {"mode": "plus", "seuil": 40}, "distance")
        self.refuse("distance", {"mode": "environ", "seuil": 50}, "distance")
        self.assertEqual(reglages.verifier("avions_masques", ["B", "A", "A"]), ["A", "B"])
        self.refuse("avions_masques", "A")
        self.refuse("avions_masques", [""])
        self.refuse("avions_masques", [str(i) for i in range(reglages.MAX_AVIONS_MASQUES + 1)])

    def test_table_et_cadrage(self):
        self.assertEqual(reglages.verifier("table", {"hauteur": 0.4, "repliee": True}), {"hauteur": 0.4, "repliee": True})
        self.refuse("table", {"hauteur": 0.05, "repliee": False}, "hauteur")
        self.refuse("table", {"hauteur": 0.4, "repliee": 1}, "repliee")
        self.assertIsNone(reglages.verifier("cadrage", None))
        self.assertEqual(reglages.verifier("cadrage", [-1, 40, 5, 50]), [-1.0, 40.0, 5.0, 50.0])
        self.refuse("cadrage", [5, 40, -1, 50], "incohérente")
        self.refuse("cadrage", [0, 40, 5], "emprise")

    def test_tableau(self):
        propre = reglages.verifier("tableau", {"periode": "24", "replies": ["taux", "evolution", "evolution"]})
        self.assertEqual((propre["periode"], propre["replies"]), ("24", ["evolution", "taux"]))
        self.assertEqual(propre["metrique"], "heures", "un ancien enregistrement prend les valeurs par défaut")
        self.refuse("tableau", {"periode": "3", "replies": []}, "periode")
        self.refuse("tableau", {"periode": "12", "replies": ["inconnue"]}, "cartes")
        self.refuse("tableau", {"periode": "12", "replies": ["heures"]}, "cartes")         # carte retirée le 24/11/2026

    def tableau(self, **changements):
        return {**reglages.REGLAGES_DEFAUT["tableau"], **changements}

    def test_tableau_graphiques(self):
        propre = reglages.verifier("tableau", self.tableau(metrique="distance", types_masques=["ligne", "leger", "ligne"],
                                                           evolution={"jours": 730, "fin": "2025-06-30"},
                                                           comparaison={"masquees": [2024, 2023, 2024], "vue": {"debut": 31.5, "jours": 90}}))
        self.assertEqual(propre["metrique"], "distance")
        self.assertEqual(propre["types_masques"], ["leger", "ligne"])                     # ordre des types, sans doublon
        self.assertEqual(propre["evolution"], {"jours": 730, "fin": "2025-06-30"})
        self.assertEqual(propre["comparaison"], {"masquees": [2023, 2024], "vue": {"debut": 31.5, "jours": 90}})
        self.refuse("tableau", self.tableau(metrique="denivele"), "metrique")
        self.refuse("tableau", self.tableau(types_masques=["fusee"]), "types")
        self.refuse("tableau", self.tableau(evolution={"jours": 10, "fin": None}), "evolution.jours")
        self.refuse("tableau", self.tableau(evolution={"jours": 365, "fin": "2025-02-30"}), "evolution.fin")
        self.refuse("tableau", self.tableau(comparaison={"masquees": [], "vue": {"debut": 300, "jours": 90}}), "comparaison.vue.debut")
        self.refuse("tableau", self.tableau(comparaison={"masquees": ["2024"], "vue": {"debut": 0, "jours": 365}}), "année")

    def test_hauteur_sol_devient_terrain(self):
        """Courbe « Hauteur sol » remplacée par « Terrain » (27/11/2026) : à la lecture et à l'écriture (page restée ouverte)."""
        vol = {**reglages.REGLAGES_DEFAUT["vol"], "variables": ["alt_mer", "alt_sol", "g"]}
        self.assertEqual(reglages.fusionner({"vol": vol})["vol"]["variables"], ["alt_mer", "terrain", "g"])
        self.assertEqual(reglages.fusionner({"vol": {**vol, "variables": ["alt_sol", "terrain"]}})["vol"]["variables"], ["terrain"])
        self.assertEqual(reglages.verifier("vol", vol)["variables"], ["alt_mer", "terrain", "g"])
        self.assertEqual(reglages.REGLAGES_DEFAUT["vol"]["variables"], ["alt_mer", "terrain", "vs_sol"])

    def test_ancienne_periode_convertie_a_la_lecture(self):
        for ancienne, nouvelle in (("30", {"mode": "glissante", "valeur": "30j"}), ("365", {"mode": "glissante", "valeur": "1a"}), ("tout", {"mode": "tout"})):
            self.assertEqual(reglages.fusionner({"periode": ancienne})["periode"], nouvelle)
        self.assertEqual(reglages.fusionner({})["distance"], {"mode": "toutes", "seuil": 50})

    def test_repli_d_une_carte_retiree_oublie_a_la_lecture(self):
        relu = reglages.fusionner({"tableau": {"periode": "12", "replies": ["heures", "taux"]}})
        self.assertEqual(relu["tableau"]["replies"], ["taux"])
        self.assertEqual(relu["tableau"]["metrique"], "heures")

    def vol(self, **changements):
        return {**reglages.REGLAGES_DEFAUT["vol"], **changements}

    def test_vol_coloration_et_paliers(self):
        propre = reglages.verifier("vol", self.vol(mode="paliers", couleur="vz", paliers={"vz": [-500, 0, 500]},
                                                   couleurs_paliers={"vz": ["#c00000", "#FF0000", "#ffc000", "#FFFF00"]}))
        self.assertEqual(propre["paliers"], {"vz": [-500.0, 0.0, 500.0]})
        self.assertEqual(propre["couleurs_paliers"]["vz"][0], "#C00000")       # normalisées en majuscules
        for retiree in ("roulis", "tas", "ias"):
            self.refuse("vol", self.vol(couleur=retiree), "couleur")
        self.refuse("vol", self.vol(mode="degrade"), "mode")
        self.refuse("vol", self.vol(variables=["alt_mer", "poids"]), "variables")
        self.refuse("vol", self.vol(paliers={"vz": [3, 1]}), "croissants")
        self.refuse("vol", self.vol(paliers={"vz": [1, 1]}), "croissants")
        self.refuse("vol", self.vol(paliers={"vz": []}), "seuils")
        self.refuse("vol", self.vol(paliers={"vz": list(range(13))}), "seuils")
        self.refuse("vol", self.vol(paliers={"roulis": [1]}), "paliers")
        self.refuse("vol", self.vol(couleurs_paliers={"vz": ["#123456", "#FF0000"]}), "huit teintes")
        self.refuse("vol", self.vol(couleurs_paliers={"vz": ["#FF0000"]}), "huit teintes")

    def test_mesures_retirees_oubliees_a_la_lecture(self):
        """Vitesses air, tangage et roulis abandonnés le 19/12/2026 : les choix enregistrés qui les nomment ne bloquent pas la page."""
        relu = reglages.fusionner({"vol": self.vol(variables=["alt_mer", "tas", "g", "roulis"], couleur="ias", paliers={"tas": [1], "vz": [0]},
                                                   couleurs_paliers={"ias": ["#C00000", "#FF0000"]})})["vol"]
        self.assertEqual((relu["variables"], relu["couleur"], relu["paliers"], relu["couleurs_paliers"]), (["alt_mer", "g"], "vs_sol", {"vz": [0]}, {}))
        self.assertEqual(reglages.fusionner({"vol": self.vol(couleur="alt_sol")})["vol"]["couleur"], "alt_sol")
        reglages.verifier("vol", relu)

    def test_vol_derniere_vue(self):
        self.assertFalse(reglages.REGLAGES_DEFAUT["vol"]["en3d"])
        self.assertTrue(reglages.verifier("vol", self.vol(en3d=True))["en3d"])
        self.assertFalse(reglages.verifier("vol", {k: v for k, v in self.vol().items() if k != "en3d"})["en3d"], "page d'avant le 19/12/2026")
        self.refuse("vol", self.vol(en3d=1), "en3d")

    def test_vol_etats_et_hauteur(self):
        propre = reglages.verifier("vol", self.vol(variables=["vz", "alt_mer"], profil_hauteur=0.5, legende_masquee=True))
        self.assertEqual(propre["variables"], ["alt_mer", "vz"])               # ordre canonique
        self.assertTrue(propre["legende_masquee"])
        self.refuse("vol", self.vol(profil_hauteur=0.95), "profil_hauteur")
        self.refuse("vol", self.vol(profil_replie="oui"), "profil_replie")

    def test_vol_synchro_et_abscisse(self):
        propre = reglages.verifier("vol", self.vol(synchro=False, abscisse="distance"))
        self.assertEqual((propre["synchro"], propre["abscisse"]), (False, "distance"))
        ancien = reglages.verifier("vol", {k: v for k, v in self.vol().items() if k not in ("synchro", "abscisse")})
        self.assertEqual((ancien["synchro"], ancien["abscisse"]), (True, "temps"), "un ancien enregistrement prend les valeurs par défaut")
        self.refuse("vol", self.vol(abscisse="altitude"), "abscisse")

    def test_vol_exageration_du_relief(self):
        minimum, maximum, pas = reglages.EXAGERATION
        self.assertEqual((minimum, maximum, pas), (1, 5, 0.5))
        for k in (1, 1.5, 3, 5):
            self.assertEqual(reglages.verifier("vol", self.vol(exageration=k))["exageration"], k)
        ancien = reglages.verifier("vol", {k: v for k, v in self.vol().items() if k != "exageration"})
        self.assertEqual(ancien["exageration"], 1, "un ancien enregistrement prend ×1")
        self.assertEqual(reglages.fusionner({"vol": {"couleur": "g"}})["vol"]["exageration"], 1)
        for invalide in (0, 0.5, 5.5, 6, 1.25, True, "2", None):
            self.refuse("vol", self.vol(exageration=invalide), "exageration")
        self.refuse("vol", self.vol(synchro="oui"), "synchro")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._ancienne = configuration.BASE
        configuration.BASE = Path(self._tmp.name) / "cockpit.sqlite"
        self.client = TestClient(principal.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        configuration.BASE = self._ancienne
        self._tmp.cleanup()


class TestRoutes(Base):
    def test_lecture_initiale_donne_les_defauts(self):
        reponse = self.client.get("/api/reglages")
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.json(), reglages.REGLAGES_DEFAUT)
        self.assertEqual(reponse.headers["cache-control"], "no-store")

    def test_modification_partielle_persistante(self):
        reponse = self.client.patch("/api/reglages", json={"fond": "osm", "periode": {"mode": "glissante", "valeur": "3m"}})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.json()["fond"], "osm")
        relu = self.client.get("/api/reglages").json()
        self.assertEqual((relu["fond"], relu["periode"]), ("osm", {"mode": "glissante", "valeur": "3m"}))
        self.assertEqual(relu["fond_vol"], "plan-ign")                       # le reste est inchangé

    def test_survit_au_redemarrage_du_service(self):
        self.client.patch("/api/reglages", json={"fonds_reglages": {"osm": {"gamma": 1.5, "saturation": -1}}})
        stockage.initialiser(configuration.BASE)                             # redémarrage : la base est rouverte
        self.assertEqual(self.client.get("/api/reglages").json()["fonds_reglages"]["osm"]["gamma"], 1.5)

    def test_valeur_invalide_422_et_rien_enregistre(self):
        self.client.patch("/api/reglages", json={"fond": "osm"})
        reponse = self.client.patch("/api/reglages", json={"fond_vol": "topo", "periode": {"mode": "hier"}})     # une bonne clé, une mauvaise
        self.assertEqual(reponse.status_code, 422)
        self.assertIn("periode", reponse.json()["detail"])
        relu = self.client.get("/api/reglages").json()
        self.assertEqual(relu["fond_vol"], "plan-ign")                       # transaction annulée en entier
        self.assertEqual(relu["fond"], "osm")

    def test_reglage_inconnu_422(self):
        self.assertEqual(self.client.patch("/api/reglages", json={"x": 1}).status_code, 422)

    def test_corps_non_dictionnaire_422(self):
        self.assertEqual(self.client.patch("/api/reglages", json=[1]).status_code, 422)

    def test_ancien_enregistrement_complete_par_les_defauts(self):
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            connexion.execute("INSERT OR REPLACE INTO meta VALUES ('reglages', ?)", ('{"fond": "osm", "vol": {"couleur": "vz"}}',))
            connexion.commit()
        finally:
            connexion.close()
        relu = self.client.get("/api/reglages").json()
        self.assertEqual(relu["fond"], "osm")
        self.assertEqual(relu["vol"]["couleur"], "vz")
        self.assertEqual(relu["vol"]["variables"], reglages.REGLAGES_DEFAUT["vol"]["variables"])   # clé ajoutée depuis
        self.assertIn("tableau", relu)

    def test_les_reglages_ne_touchent_pas_au_compteur_des_listes(self):
        """Étiquette de cache des listes de vols : un réglage ne doit pas la changer."""
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            avant = stockage.version(connexion)
            self.client.patch("/api/reglages", json={"fond": "osm"})
            self.assertEqual(stockage.version(connexion), avant)
        finally:
            connexion.close()

    def test_deux_appareils_en_meme_temps_ne_s_ecrasent_pas(self):
        erreurs = []

        def envoyer(corps):
            try:
                self.assertEqual(self.client.patch("/api/reglages", json=corps).status_code, 200)
            except Exception as erreur:  # noqa: BLE001 - relevé puis relancé par l'assertion du fil principal
                erreurs.append(erreur)

        fils = [threading.Thread(target=envoyer, args=(c,)) for c in (
            {"fond": "osm"}, {"fond_vol": "photo-ign"}, {"periode": {"mode": "glissante", "valeur": "30j"}}, {"table": {"hauteur": 0.5, "repliee": True}})]
        for fil in fils:
            fil.start()
        for fil in fils:
            fil.join(timeout=30)
        self.assertEqual(erreurs, [])
        relu = self.client.get("/api/reglages").json()
        self.assertEqual((relu["fond"], relu["fond_vol"], relu["periode"], relu["table"]["repliee"]), ("osm", "photo-ign", {"mode": "glissante", "valeur": "30j"}, True))

    def test_autre_site_refuse(self):
        reponse = self.client.patch("/api/reglages", json={"fond": "osm"}, headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(reponse.status_code, 403)


if __name__ == "__main__":
    unittest.main()
