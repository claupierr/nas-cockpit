"""Vol FsHub → vols Cockpit : construction (pure), enregistrement dans la base, lecture par l'API existante."""

import tempfile
import unittest
from pathlib import Path

from aides import RACINE  # noqa: F401 - met serveur/ dans le chemin d'import

from fastapi.testclient import TestClient

import analyse
import configuration
import derives
from sources.fshub import construction as fshub_import
from sources.fshub import traces as fshub_traces
import principal
import stockage
import traitement


def ligne(n, pas_km=1.5, lng0=1.0, lat=43.0):
    return [[lng0 + k * pas_km / 81.3, lat] for k in range(n)]


def geo(*lignes):
    pts = [p for lg in lignes for p in lg]
    return {"track": {"features": [{"geometry": {"type": "LineString", "coordinates": pts}}]}}


def vol(identifiant=100, depart="2024-05-01T10:00:00.000000Z", arrivee="2024-05-01T10:20:00.000000Z", duree=1140, taux=-210, **extra):
    d = {"id": identifiant, "time": duree, "landing_rate": taux, "aircraft": {"name": "Cessna Skyhawk G1000", "icao_name": "C172", "user_conf": {"tail": "F-TEST"}},
         "airline": None, "plan": {"callsign": "TST1"}, "distance": {"nm": 20},
         "departure": {"icao": "LFBO", "time": depart, "hdg": {"true": 320}, "spd": {"tas": 62}, "pitch": 8, "bank": -1, "wind": {"dir": 270, "spd": 5}, "fuel": 70} if depart else None,
         "arrival": {"icao": "LFBH", "time": arrivee, "hdg": {"true": 140}, "spd": {"tas": 58}, "pitch": 5, "bank": 0, "wind": {"dir": 180, "spd": 8}, "fuel": 66} if arrivee else None}
    d.update(extra)
    return d


class TestConstruction(unittest.TestCase):
    def test_vol_simple(self):
        pts = ligne(61)                                              # 60 intervalles de 19 s = 1140 s
        [v] = fshub_import.construire_vols(vol(), geo(pts))
        r = v["resultat"]
        self.assertEqual(r["resume"]["nb_echantillons"], 61)
        self.assertAlmostEqual(r["resume"]["duree_vol_s"], 1140, delta=1)
        self.assertAlmostEqual(r["resume"]["distance_nm"], 60 * 1.5 / 1.852, delta=0.2)
        self.assertEqual((r["resume"]["nb_decollages"], r["resume"]["nb_atterrissages"]), (1, 1))
        self.assertEqual(v["debut_ms"], 1714557600000)               # 2024-05-01T10:00:00Z
        self.assertAlmostEqual(v["fin_ms"] - v["debut_ms"], 1140_000, delta=1000)
        self.assertEqual(r["source"]["troncon"], 1)
        self.assertFalse(r["source"]["fragment"])

    def test_vitesse_deduite_de_l_ecart_entre_points(self):
        """1,5 km toutes les 19 s ≈ 153 kt, du premier au dernier point (les extrémités utilisent un seul voisin)."""
        [v] = fshub_import.construire_vols(vol(), geo(ligne(61)))
        vitesses = v["derives"]["serie"]["vs_sol"]
        self.assertEqual(len(vitesses), 61)
        for x in vitesses:
            self.assertAlmostEqual(x, 1.5 / 1.852 / (19 / 3600), delta=3)
        self.assertEqual(v["resultat"]["resume"]["vitesse_sol_max_kt"], max(vitesses))

    def test_colonnes_absentes_restent_nulles_et_alignees(self):
        [v] = fshub_import.construire_vols(vol(), geo(ligne(30)))
        s = v["derives"]["serie"]
        self.assertEqual(set(s), {"debut", "t", "lat", "lng", "sol", "vs_sol", *(cle for cle, _ in derives.COLONNES)})
        for cle in ("alt_mer", "alt_sol", "vz", "g", "sol"):
            self.assertEqual(s[cle], [None] * 30, cle)
        self.assertEqual(len(s["t"]), 30)
        self.assertEqual(s["t"][0], 0)
        self.assertEqual(v["derives"]["fenetres"], [])
        self.assertIsNone(v["resultat"]["resume"]["alt_mer_max_ft"])

    def test_decollage_et_atterrissage_depuis_les_champs_fshub(self):
        [v] = fshub_import.construire_vols(vol(), geo(ligne(61)))
        d, a = v["resultat"]["decollages"][0], v["resultat"]["atterrissages"][0]
        self.assertEqual((a["vz_contact"], a["type"], a["violent"], a["g"]), (-210.0, "atterrissage", False, None))
        for x in (d, a):                                             # abandonnés le 19/12/2026, comme pour les vols enregistrés
            self.assertEqual({"cap", "tas", "tangage", "roulis", "vent_dir", "vent_vit", "carburant", "masse"} & set(x), set())
        for x in (d, a):
            self.assertTrue(v["debut_ms"] <= x["t"] <= v["fin_ms"])
        self.assertAlmostEqual(a["lat"], 43.0)

    def test_atterrissage_violent_et_taux_absent(self):
        self.assertTrue(fshub_import.construire_vols(vol(taux=-1800), geo(ligne(20)))[0]["resultat"]["atterrissages"][0]["violent"])
        self.assertIsNone(fshub_import.construire_vols(vol(taux=None), geo(ligne(20)))[0]["resultat"]["atterrissages"][0]["vz_contact"])
        self.assertIsNone(fshub_import.construire_vols(vol(taux=True), geo(ligne(20)))[0]["resultat"]["atterrissages"][0]["vz_contact"])

    def test_avion_et_source(self):
        [v] = fshub_import.construire_vols(vol(), geo(ligne(20)))
        a = v["avion"]
        self.assertEqual((a["titre"], a["modele_brut"], a["immatriculation"], a["numero_vol"]), ("Cessna Skyhawk G1000", "C172", "F-TEST", "TST1"))
        self.assertEqual((a["source"], a["fshub_id"], a["troncon"], a["troncons"], a["fragment"]), ("fshub", 100, 1, 1, False))
        sans = fshub_import.construire_vols(vol(aircraft={}), geo(ligne(20)))[0]["avion"]
        self.assertEqual(sans["titre"], "Avion inconnu")
        self.assertIsNone(sans["immatriculation"])

    def test_vol_qui_commence_en_l_air_et_finit_en_l_air(self):
        """Sans départ : heure déduite de l'arrivée, pas de décollage ; sans arrivée : pas d'atterrissage."""
        [v] = fshub_import.construire_vols(vol(depart=None, arrivee="2024-05-01T10:20:00Z", duree=380), geo(ligne(21)))
        self.assertEqual(v["resultat"]["decollages"], [])
        self.assertAlmostEqual(v["fin_ms"], 1714558800000, delta=1000)            # finit à l'heure d'arrivée
        self.assertAlmostEqual(v["fin_ms"] - v["debut_ms"], 380_000, delta=1000)
        [w] = fshub_import.construire_vols(vol(arrivee=None), geo(ligne(21)))
        self.assertEqual(w["resultat"]["atterrissages"], [])
        self.assertEqual(w["resultat"]["resume"]["nb_atterrissages"], 0)
        self.assertEqual([(x["resultat"]["resume"]["debut_en_vol"], x["resultat"]["resume"]["fin_en_vol"]) for x in (v, w)], [(True, False), (False, True)])

    def test_sans_trace_ou_sans_date(self):
        self.assertEqual(fshub_import.construire_vols(vol(), None), [])
        self.assertEqual(fshub_import.construire_vols(vol(), geo([[1.0, 43.0]])), [])
        self.assertEqual(fshub_import.construire_vols(vol(depart=None, arrivee=None), geo(ligne(20))), [])

    def test_teleportation_separe_en_deux_vols(self):
        """Décision de l'utilisateur : une téléportation sépare le vol ; départ au premier, arrivée et taux au second."""
        pts = geo(ligne(12), ligne(15, lng0=-60.0, lat=20.0))
        deux = fshub_import.construire_vols(vol(duree=26 * 19, arrivee="2024-05-01T10:08:00Z"), pts)
        self.assertEqual(len(deux), 2)
        premier, second = deux
        self.assertEqual((len(premier["resultat"]["decollages"]), len(premier["resultat"]["atterrissages"])), (1, 0))
        self.assertEqual((len(second["resultat"]["decollages"]), len(second["resultat"]["atterrissages"])), (0, 1))
        self.assertEqual(second["resultat"]["atterrissages"][0]["vz_contact"], -210.0)
        self.assertEqual([x["avion"]["troncon"] for x in deux], [1, 2])
        self.assertTrue(all(x["avion"]["troncons"] == 2 for x in deux))
        self.assertLess(premier["fin_ms"], second["debut_ms"])
        self.assertNotEqual(premier["uuid"], second["uuid"])
        self.assertEqual(premier["resultat"]["resume"]["nb_echantillons"] + second["resultat"]["resume"]["nb_echantillons"], 27)
        for x in deux:                                                           # le saut n'est ni dans la distance ni dans la trace
            self.assertLess(x["resultat"]["resume"]["distance_nm"], 20)
            self.assertLess(x["resultat"]["resume"]["vitesse_sol_max_kt"], 300)

    def test_fragments_et_fantomes(self):
        """Avion à l'arrêt au départ (fantôme) écarté ; tronçon de moins de 2 min gardé et marqué fragment."""
        fantome = [[1.0, 43.0]] * 3
        pts = geo(fantome, ligne(30, lng0=5.0), ligne(4, lng0=-60.0, lat=20.0))
        vols = fshub_import.construire_vols(vol(duree=36 * 19), pts)
        self.assertEqual(len(vols), 2)                                           # le fantôme n'est pas un vol
        self.assertEqual([x["avion"]["fragment"] for x in vols], [False, True])
        self.assertEqual(vols[0]["resultat"]["decollages"], [])                  # le départ déclaré était celui du fantôme
        self.assertEqual(vols[1]["resultat"]["atterrissages"][0]["vz_contact"], -210.0)

    def test_uuid_stable_et_distinct(self):
        self.assertEqual(fshub_import.uuid_du_vol(1, 0), fshub_import.uuid_du_vol(1, 0))
        self.assertNotEqual(fshub_import.uuid_du_vol(1, 0), fshub_import.uuid_du_vol(1, 5))
        self.assertNotEqual(fshub_import.uuid_du_vol(1, 0), fshub_import.uuid_du_vol(2, 0))
        a = fshub_import.construire_vols(vol(), geo(ligne(20)))[0]["uuid"]
        self.assertEqual(a, fshub_import.construire_vols(vol(), geo(ligne(20)))[0]["uuid"])

    def test_trace_non_coupee_par_les_ecarts_normaux_de_fshub(self):
        """Des points à 1,5 km : la coupure à 500 m de la carte de vol enregistré en ferait des points isolés."""
        [v] = fshub_import.construire_vols(vol(), geo(ligne(40)))
        self.assertEqual(len(v["derives"]["traces"]["niveaux"][3].split(" ")), 1)      # un seul morceau continu (morceaux séparés par une espace)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._ancienne = configuration.BASE
        configuration.BASE = Path(self._tmp.name) / "cockpit.sqlite"
        self.client = TestClient(principal.app)
        self.client.__enter__()
        self.connexion = stockage.ouvrir(configuration.BASE)

    def tearDown(self):
        self.connexion.close()
        self.client.__exit__(None, None, None)
        configuration.BASE = self._ancienne
        self._tmp.cleanup()

    def importer(self, identifiant=100, **options):
        vols = fshub_import.construire_vols(vol(identifiant, **options), geo(ligne(61)))
        return stockage.importer_vols(self.connexion, identifiant, vols)


class TestEnregistrement(Base):
    def test_vol_importe_lisible_par_l_api_existante(self):
        self.assertEqual(self.importer(), (0, 1))
        [v] = self.client.get("/api/vols").json()["vols"]
        self.assertEqual((v["statut"], v["cause_fin"], v["analyse"], v["simulateur"], v["enregistreur"]), ("termine", "import_fshub", "ok", "FsHub", "import-fshub"))
        self.assertEqual((v["avion"]["source"], v["avion"]["fshub_id"]), ("fshub", 100))
        self.assertEqual(v["nb_echantillons"], 0)                                  # aucun lot : rien n'a été enregistré par l'enregistreur
        self.assertAlmostEqual(v["resume"]["duree_vol_s"], 1140, delta=1)
        self.assertEqual(v["dernier_atterrissage"]["vz_contact"], -210.0)
        self.assertEqual(len(v["decollages"]), 1)
        detail = self.client.get(f"/api/vols/{v['uuid']}").json()
        self.assertEqual(detail["analyse"]["resultat"]["source"]["nom"], "fshub")

    def test_serie_et_traces_servies(self):
        self.importer()
        uuid = self.client.get("/api/vols").json()["vols"][0]["uuid"]
        serie = self.client.get(f"/api/vols/{uuid}/serie").json()
        self.assertFalse(serie["provisoire"])
        self.assertEqual(len(serie["serie"]["t"]), 61)
        self.assertIsNotNone(serie["emprise"])
        traces = self.client.get("/api/traces?niveau=0").json()["traces"]
        self.assertEqual([t["uuid"] for t in traces], [uuid])

    def test_reimporter_ne_cree_pas_de_doublon(self):
        self.importer()
        self.assertEqual(self.importer(), (1, 1))                                  # un supprimé, un créé
        self.assertEqual(len(self.client.get("/api/vols").json()["vols"]), 1)

    def test_nouvelle_decoupe_remplace_l_ancienne_sans_laisser_de_troncon_perime(self):
        deux = fshub_import.construire_vols(vol(duree=26 * 19), geo(ligne(12), ligne(15, lng0=-60.0, lat=20.0)))
        stockage.importer_vols(self.connexion, 100, deux)
        self.assertEqual(len(self.client.get("/api/vols").json()["vols"]), 2)
        un = fshub_import.construire_vols(vol(), geo(ligne(61)))
        self.assertEqual(stockage.importer_vols(self.connexion, 100, un), (2, 1))
        self.assertEqual(len(self.client.get("/api/vols").json()["vols"]), 1)

    def test_n_efface_ni_les_autres_vols_fshub_ni_les_vols_enregistres(self):
        self.importer(100)
        self.importer(200)
        self.connexion.execute("INSERT INTO vols (uuid, simulateur, enregistreur, debut_utc, statut, avion, recu_le, derniere_activite) "
                               "VALUES ('x', 'MSFS2024', '0.1.0', 1, 'termine', '{\"fshub_id\": 100}', 1, 1)")
        self.connexion.commit()
        self.importer(100)
        self.assertEqual(self.connexion.execute("SELECT COUNT(*) FROM vols").fetchone()[0], 3)   # le vol enregistré garde son identité

    def test_etiquette_de_cache_change(self):
        avant = self.client.get("/api/vols")
        self.importer()
        apres = self.client.get("/api/vols", headers={"If-None-Match": avant.headers["etag"]})
        self.assertEqual(apres.status_code, 200)
        self.assertNotEqual(apres.headers["etag"], avant.headers["etag"])

    def test_jamais_recalcule_depuis_des_lots_inexistants(self):
        """Sans cette exclusion, le redémarrage du service effacerait l'analyse des vols importés (version plus ancienne, aucun lot)."""
        self.importer()
        self.assertEqual(stockage.a_analyser(self.connexion, 10 * fshub_import.VERSION_ANALYSE_IMPORT), [])      # même si la version d'analyse dépassait un jour celle de l'import
        self.assertEqual(stockage.tous_les_clos(self.connexion), [])
        self.assertEqual(traitement.reanalyser(self.connexion, tous=True), (0, 0))
        self.assertEqual(traitement.reanalyser(self.connexion), (0, 0))
        [v] = self.client.get("/api/vols").json()["vols"]
        self.assertEqual(v["analyse"], "ok")
        self.assertIsNotNone(stockage.derive(self.connexion, stockage.identifiant(self.connexion, v["uuid"]), "traces"))

    def test_suppression_par_l_api(self):
        self.importer()
        uuid = self.client.get("/api/vols").json()["vols"][0]["uuid"]
        self.assertEqual(self.client.delete(f"/api/vols/{uuid}").status_code, 200)
        self.assertEqual(self.connexion.execute("SELECT COUNT(*) FROM derives").fetchone()[0], 0)          # cascade : rien d'orphelin

    def test_limite_de_la_liste_relevee_a_5000(self):
        self.assertEqual(self.client.get("/api/vols?limite=5000").status_code, 200)
        self.assertEqual(self.client.get("/api/vols?limite=5001").status_code, 400)


if __name__ == "__main__":
    unittest.main()
