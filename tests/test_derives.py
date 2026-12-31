"""Données dérivées pour l'affichage : trace, série à 1 Hz, fenêtres de contact ; routes de lecture ; migration v1 → v2."""

import json
import sqlite3
import tempfile
import unittest
import uuid
import zlib
from pathlib import Path

from aides import Constructeur, F18_VOL, T0, sessions_f18, vol_reel, vol_synthetique

from fastapi.testclient import TestClient

import analyse
import configuration
import derives
import principal
import stockage
import traitement


def decoder(texte):
    """Polyligne (format Google, 1e-5) → liste de morceaux de (lat, lng) : l'inverse de geometrie.encoder."""
    morceaux = []
    for partie in texte.split(" "):
        points, index, lat, lng = [], 0, 0, 0
        while index < len(partie):
            for axe in range(2):
                decalage = resultat = 0
                while True:
                    octet = ord(partie[index]) - 63
                    index += 1
                    resultat |= (octet & 0x1F) << decalage
                    decalage += 5
                    if octet < 0x20:
                        break
                ecart = ~(resultat >> 1) if resultat & 1 else resultat >> 1
                if axe == 0:
                    lat += ecart
                else:
                    lng += ecart
            points.append((lat / 1e5, lng / 1e5))
        morceaux.append(points)
    return morceaux


class TestDerives(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resultat, cls.actifs = analyse.analyser_complet(vol_reel("toulouse")[1])
        cls.d = derives.calculer(cls.actifs, cls.resultat)

    def test_les_genres_attendus(self):
        self.assertEqual(sorted(self.d), ["fenetres", "serie", "traces"])

    def test_serie_a_1_hz_colonnes_de_meme_longueur(self):
        s = self.d["serie"]
        n = len(s["t"])
        self.assertTrue(200 < n < 260, n)                         # 228 s de vol actif
        self.assertEqual(set(s), {"debut", "t", "lat", "lng", "sol", "alt_mer", "alt_sol", "vs_sol", "vz", "g"})
        for cle in set(s) - {"debut", "t"}:
            self.assertEqual(len(s[cle]), n, cle)
        self.assertEqual(s["t"][0], 0)
        self.assertEqual(s["t"], sorted(s["t"]))
        ecarts = [b - a for a, b in zip(s["t"], s["t"][1:])]
        self.assertGreaterEqual(min(ecarts), 1)                   # jamais deux échantillons dans la même seconde
        self.assertLessEqual(max(ecarts), 1500)                   # aucun trou de plus d'1,5 s (jusqu'à 1,34 s aux changements de cadence)
        self.assertEqual(s["debut"], self.actifs[0]["t"])

    def test_serie_est_serialisable_et_compacte(self):
        texte = json.dumps(self.d["serie"], separators=(",", ":"), allow_nan=False)
        self.assertLess(len(texte), 40_000)

    def test_fenetres_autour_de_chaque_contact_a_pleine_cadence(self):
        f = self.d["fenetres"]
        self.assertEqual([(x["type"], x["indice"]) for x in f], [("decollage", 0), ("atterrissage", 0)])
        for fenetre in f:
            c = fenetre["colonnes"]
            self.assertTrue(min(c["t"]) >= -4000 and max(c["t"]) <= 4000)
            self.assertGreater(len(c["t"]), 150)                  # ≈ 37 Hz sur 8 s
            self.assertEqual(len(c["vz"]), len(c["t"]))
        atterrissage = f[1]
        self.assertEqual(atterrissage["t_ref"], self.resultat["atterrissages"][0]["t"])
        c = atterrissage["colonnes"]
        i = c["t"].index(0)
        self.assertEqual((c["sol"][i - 1], c["sol"][i]), (0, 1))  # le premier échantillon au sol est exactement à t = 0
        self.assertAlmostEqual(c["vz"][i], -51.6, delta=0.1)

    def test_trace_est_decodable_et_dans_son_emprise(self):
        trace = self.d["traces"]
        ouest, sud, est, nord = trace["emprise"]
        self.assertEqual(len(trace["niveaux"]), 4)
        for niveau, texte in enumerate(trace["niveaux"]):
            for morceau in decoder(texte):
                for lat, lng in morceau:
                    self.assertTrue(sud - 1e-4 <= lat <= nord + 1e-4 and ouest - 1e-4 <= lng <= est + 1e-4, (niveau, lat, lng))
        n0 = sum(len(m) for m in decoder(trace["niveaux"][0]))
        n3 = sum(len(m) for m in decoder(trace["niveaux"][3]))
        self.assertLess(n0, n3)                                   # le niveau large a moins de points que le niveau complet

    def test_trace_coupee_apres_un_saut(self):
        # le vol « rebond_violent » n'a pas de saut ; on en fabrique un (replacement de 2 km) et la trace est coupée
        vol = vol_synthetique()
        for x in vol[len(vol) // 2:]:
            x["lat"] += 0.02
        r, a = analyse.analyser_complet(vol)
        self.assertEqual(len(r["sauts"]), 1)
        self.assertEqual(len(decoder(derives.calculer(a, r)["traces"]["niveaux"][3])), 2)

    def test_trace_d_un_vol_sans_decollage_ni_atterrissage(self):
        r, a = analyse.analyser_complet(sessions_f18()[F18_VOL][1])
        self.assertEqual(len(decoder(derives.calculer(a, r)["traces"]["niveaux"][3])), 1)

    def test_trace_gardee_au_dela_de_970_kt(self):
        """À 1 200 kt, l'avion fait 617 m par seconde : plus que les 500 m qui coupent une trace, mais ce n'est pas un saut."""
        c = Constructeur().segment(60, 1000, sol=False, alt_sol=30_000.0, alt_mer=30_000.0, vs_sol=1200.0)
        r, a = analyse.analyser_complet(c.echantillons)
        self.assertEqual(r["sauts"], [])
        [morceau] = decoder(derives.calculer(a, r)["traces"]["niveaux"][3])
        self.assertEqual(len(morceau), 60)

    def test_vol_vide(self):
        r, a = analyse.analyser_complet([])
        d = derives.calculer(a, r)
        self.assertEqual(d["serie"], {"debut": None, "t": []})
        self.assertEqual(d["fenetres"], [])
        self.assertNotIn("traces", d)

    def test_au_plus_douze_fenetres(self):
        decollages = [{"t": T0 + 1000 * i} for i in range(20)]
        a = [{"t": T0 + 100 * i, "lat": 46.0, "lng": 1.0, "sol": True} for i in range(3000)]
        self.assertEqual(len(derives.fenetres(a, decollages, [])), derives.FENETRES_MAX)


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

    def deposer(self, nom, cloturer=True):
        entete, _, _, fin, lots = vol_reel(nom)
        identifiant = str(uuid.uuid4())
        self.assertEqual(self.client.put(f"/api/vols/{identifiant}", json=entete).status_code, 200)
        for numero in sorted(lots, key=int):
            self.assertEqual(self.client.put(f"/api/vols/{identifiant}/lots/{numero}", json=lots[numero]).status_code, 200)
        if cloturer:
            corps = fin or {"lots": len(lots), "fin_utc": entete["debut_utc"] + 400_000, "cause": "arret"}
            self.assertEqual(self.client.post(f"/api/vols/{identifiant}/fin", json=corps).status_code, 200)
        return identifiant


class TestRoutesDeLecture(Base):
    def test_serie_d_un_vol_clos(self):
        identifiant = self.deposer("toulouse")
        reponse = self.client.get(f"/api/vols/{identifiant}/serie")
        self.assertEqual(reponse.status_code, 200)
        corps = reponse.json()
        self.assertFalse(corps["provisoire"])
        self.assertGreater(len(corps["serie"]["t"]), 200)
        self.assertEqual(len(corps["fenetres"]), 2)
        self.assertEqual(len(corps["emprise"]), 4)

    def test_serie_d_un_vol_ouvert_est_calculee_a_la_volee(self):
        identifiant = self.deposer("toulouse", cloturer=False)
        corps = self.client.get(f"/api/vols/{identifiant}/serie").json()
        self.assertTrue(corps["provisoire"])
        self.assertEqual(corps["analyse"]["atterrissages"][0]["type"], "atterrissage")
        # rien n'a été enregistré : l'analyse définitive reste celle de la clôture
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            self.assertEqual(connexion.execute("SELECT COUNT(*) FROM derives").fetchone()[0], 0)
            self.assertEqual(connexion.execute("SELECT COUNT(*) FROM analyses").fetchone()[0], 0)
        finally:
            connexion.close()

    def test_serie_d_un_vol_inconnu_ou_non_analyse(self):
        self.assertEqual(self.client.get(f"/api/vols/{uuid.uuid4()}/serie").status_code, 404)

    def test_etiquette_de_cache_de_la_serie(self):
        identifiant = self.deposer("toulouse")
        premiere = self.client.get(f"/api/vols/{identifiant}/serie")
        self.assertEqual(self.client.get(f"/api/vols/{identifiant}/serie", headers={"If-None-Match": premiere.headers["etag"]}).status_code, 304)

    def test_traces_de_tous_les_vols_clos_par_niveau(self):
        a = self.deposer("toulouse")
        b = self.deposer("ile_de_re")
        self.deposer("lyon_corbas", cloturer=False)             # ouvert : pas de trace stockée
        niveau0 = self.client.get("/api/traces?niveau=0").json()
        self.assertEqual(sorted(t["uuid"] for t in niveau0["traces"]), sorted([a, b]))
        niveau3 = self.client.get("/api/traces?niveau=3").json()
        self.assertLess(len(niveau0["traces"][0]["lignes"]), len(niveau3["traces"][0]["lignes"]))
        self.assertEqual(self.client.get("/api/traces?niveau=4").status_code, 400)
        self.assertEqual(self.client.get("/api/traces?niveau=-1").status_code, 400)

    def test_etiquette_de_cache_des_traces(self):
        self.deposer("toulouse")
        etiquette = self.client.get("/api/traces?niveau=1").headers["etag"]
        self.assertEqual(self.client.get("/api/traces?niveau=1", headers={"If-None-Match": etiquette}).status_code, 304)
        self.assertEqual(self.client.get("/api/traces?niveau=2", headers={"If-None-Match": etiquette}).status_code, 200)

    def test_liste_enrichie(self):
        self.deposer("toulouse")
        vol = self.client.get("/api/vols").json()["vols"][0]
        self.assertEqual(vol["atterrissages"][0]["type"], "atterrissage")
        self.assertAlmostEqual(vol["atterrissages"][0]["vz_contact"], -51.6, delta=0.1)
        self.assertEqual(len(vol["decollages"]), 1)
        self.assertEqual(vol["resume"]["debut_position"]["lat"], vol["resume"]["debut_position"]["lat"])
        for cle in ("duree_vol_s", "duree_totale_s", "distance_nm", "vitesse_sol_max_kt", "fin_position"):
            self.assertIn(cle, vol["resume"])

    def test_la_suppression_emporte_les_derives(self):
        identifiant = self.deposer("toulouse")
        self.client.delete(f"/api/vols/{identifiant}")
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            self.assertEqual(connexion.execute("SELECT COUNT(*) FROM derives").fetchone()[0], 0)
        finally:
            connexion.close()

    def test_un_recalcul_remplace_les_derives(self):
        self.deposer("toulouse")
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            avant = connexion.execute("SELECT genre, LENGTH(contenu) FROM derives ORDER BY genre").fetchall()
            self.assertEqual(traitement.reanalyser(connexion, tous=True), (1, 0))
            apres = connexion.execute("SELECT genre, LENGTH(contenu) FROM derives ORDER BY genre").fetchall()
            self.assertEqual([tuple(x) for x in avant], [tuple(x) for x in apres])
        finally:
            connexion.close()


class TestPagesStatiques(Base):
    def test_la_racine_sert_la_page_d_accueil_s_il_y_en_a_une(self):
        for chemin, fichier in (("/", "index.html"), ("/css/app.css", "css/app.css")):         # fichiers livrés : web/ est servi en vrai, ne rien y écrire
            reponse = self.client.get(chemin)
            self.assertEqual((reponse.status_code, reponse.content), (200, (configuration.WEB / fichier).read_bytes()))
            self.assertEqual(reponse.headers["cache-control"], "no-cache")
            self.assertIn("frame-ancestors 'none'", reponse.headers["content-security-policy"])

    def test_l_api_n_est_jamais_masquee_par_les_pages(self):
        self.assertEqual(self.client.get("/api/vols").json(), {"vols": []})
        self.assertEqual(self.client.get("/sante").text, "ok")

    def test_les_reponses_de_l_api_ne_sont_pas_en_cache_navigateur_force(self):
        self.assertNotEqual(self.client.get("/api/vols").headers.get("cache-control"), "no-cache, no-cache")


class TestMigration(unittest.TestCase):
    def test_base_v1_migree_en_v2_puis_derives_calcules(self):
        with tempfile.TemporaryDirectory() as tmp:
            chemin = Path(tmp) / "cockpit.sqlite"
            connexion = sqlite3.connect(chemin)
            connexion.executescript("BEGIN;" + stockage.SCHEMA[:stockage.SCHEMA.index("CREATE TABLE derives")])
            connexion.execute("INSERT INTO meta VALUES ('version', '0')")
            connexion.execute("PRAGMA user_version = 1")
            entete, ech, ev, _, lots = vol_reel("toulouse")
            connexion.execute("INSERT INTO vols (uuid, simulateur, enregistreur, debut_utc, fin_utc, statut, cause_fin, lots_annonces, "
                              "avion, recu_le, derniere_activite) VALUES ('a', 'MSFS2024', '0.1', ?, ?, 'termine', 'arret', ?, '{}', 0, 0)",
                              (entete["debut_utc"], entete["debut_utc"] + 1, len(lots)))
            for numero, lot in lots.items():
                connexion.execute("INSERT INTO lots VALUES (1, ?, ?, ?, ?)", (int(numero), "x", len(lot["echantillons"]),
                                  zlib.compress(json.dumps(lot).encode())))
            connexion.execute("INSERT INTO analyses VALUES (1, 1, 0, '{\"atterrissages\": []}', NULL)")   # analyse ancienne, sans dérivés
            connexion.commit()
            connexion.close()

            stockage.initialiser(chemin)
            connexion = stockage.ouvrir(chemin)
            try:
                self.assertEqual(connexion.execute("PRAGMA user_version").fetchone()[0], stockage.VERSION_SCHEMA)
                self.assertEqual(stockage.a_analyser(connexion, 1), [1])          # pas de dérivés : à refaire
                self.assertEqual(traitement.reanalyser(connexion), (1, 0))
                self.assertEqual(stockage.a_analyser(connexion, analyse.VERSION_ANALYSE), [])
                self.assertEqual(sorted(r[0] for r in connexion.execute("SELECT genre FROM derives")), ["fenetres", "serie", "traces"])
            finally:
                connexion.close()

    def test_base_neuve_en_v2(self):
        with tempfile.TemporaryDirectory() as tmp:
            stockage.initialiser(Path(tmp) / "c.sqlite")
            connexion = stockage.ouvrir(Path(tmp) / "c.sqlite")
            try:
                self.assertEqual(connexion.execute("PRAGMA user_version").fetchone()[0], 2)
                self.assertEqual(connexion.execute("SELECT COUNT(*) FROM derives").fetchone()[0], 0)
            finally:
                connexion.close()

    def test_base_plus_recente_refusee(self):
        with tempfile.TemporaryDirectory() as tmp:
            chemin = Path(tmp) / "c.sqlite"
            stockage.initialiser(chemin)
            connexion = sqlite3.connect(chemin)
            connexion.execute("PRAGMA user_version = 99")
            connexion.commit()
            connexion.close()
            with self.assertRaisesRegex(RuntimeError, "plus récent"):
                stockage.initialiser(chemin)


if __name__ == "__main__":
    unittest.main()
