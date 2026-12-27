"""Client FsHub, cache disque, mesures de traces et rapport hors ligne, contre un faux serveur FsHub local (aucun accès à Internet)."""

import contextlib
import io
import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from aides import RACINE  # noqa: F401 - met serveur/ dans le chemin d'import

from sources.fshub import traces as fshub_traces
import configuration
import importer_fshub
import stockage
from sources.fshub import client as source_fshub

JETON = "jeton-de-test-0123456789abcdef"


def vol(identifiant, jour="2026-01-01", dep="LFBO", arr="LFBH"):
    return {"id": identifiant, "departure": {"icao": dep, "time": f"{jour}T10:00:00.000000Z", "geo": {"lat": 43.6, "lng": 1.4}},
            "arrival": {"icao": arr, "time": f"{jour}T11:00:00.000000Z", "geo": {"lat": 46.2, "lng": -1.2}},
            "aircraft": {"icao_name": "C172"}, "distance": {"nm": 200, "km": 370}, "time": 3600, "landing_rate": -150}


def trace(*points):
    """Réponse /geo : deux points de départ et d'arrivée, puis la ligne parcourue."""
    return {"track": {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": list(points[0])}, "properties": {"Leg": "Departure"}},
        {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [list(p) for p in points]}, "properties": []}]}, "plan": None}


class FauxFsHub:
    """Serveur HTTP local qui parle comme l'API FsHub v3 : pagination par curseur (taille de page plafonnée), traces, erreurs à la demande."""

    def __init__(self, vols, traces, plafond=50, boucle=False):
        self.vols = sorted(vols, key=lambda v: v["id"])
        self.traces = traces
        self.plafond = plafond
        self.boucle = boucle                 # renvoie toujours la même page avec un curseur qui n'avance pas
        self.journal = []                    # (chemin, jeton reçu)
        self.pannes = {}                     # chemin → liste de codes à renvoyer d'abord (429, 500…)
        faux = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def repondre(self, code, corps=None, entetes=None):
                donnees = json.dumps(corps).encode() if corps is not None else b""
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(donnees)))
                for cle, valeur in (entetes or {}).items():
                    self.send_header(cle, valeur)
                self.end_headers()
                self.wfile.write(donnees)

            def do_GET(self):
                adresse = urlparse(self.path)
                jeton = self.headers.get("X-Pilot-Token")
                faux.journal.append((self.path, jeton))
                if jeton != JETON:
                    return self.repondre(401, {"error": {"status_code": 401, "message": "Valid token was not provided."}})
                if faux.pannes.get(adresse.path):
                    code = faux.pannes[adresse.path].pop(0)
                    return self.repondre(code, {"error": True, "message": "panne"}, {"Retry-After": "7"} if code == 429 else None)
                if adresse.path == "/api/v3/user":
                    return self.repondre(200, {"data": {"id": 42, "name": "Pilote Test"}})
                if adresse.path == "/api/v3/pilot/42/flight":
                    q = parse_qs(adresse.query)
                    limite = min(int(q.get("limit", ["10"])[0]), faux.plafond)
                    curseur = int(q.get("cursor", ["0"])[0])
                    if faux.boucle:
                        page, suivant = faux.vols[:limite], 1
                    else:
                        restants = [v for v in faux.vols if v["id"] > curseur]
                        page = restants[:limite]
                        suivant = page[-1]["id"] if len(restants) > limite else None
                    if not page:
                        return self.repondre(204)
                    return self.repondre(200, {"data": page, "meta": {"cursor": {"current": curseur, "next": suivant, "count": len(page)}}})
                if adresse.path.startswith("/api/v3/flight/") and adresse.path.endswith("/geo"):
                    identifiant = int(adresse.path.split("/")[4])
                    geo = faux.traces.get(identifiant)
                    if geo == "404":
                        return self.repondre(404, {"error": True, "message": "not found"})
                    return self.repondre(200, {"data": geo, "links": []})
                return self.repondre(404, {"error": True, "message": "inconnu"})

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.fil = threading.Thread(target=self.serveur.serve_forever, daemon=True)

    def __enter__(self):
        self.fil.start()
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}/api/v3"
        return self

    def __exit__(self, *_):
        self.serveur.shutdown()
        self.serveur.server_close()

    def appels(self, debut):
        return [c for c, _ in self.journal if c.startswith(debut)]


def client(faux, **options):
    attentes = []
    sortie = options.pop("sortie", [])
    c = source_fshub.Client(options.pop("jeton", JETON), base_url=faux.url, pause_s=0, dormir=attentes.append, journal=sortie.append, **options)
    c.attentes, c.sortie = attentes, sortie
    return c


class TestClient(unittest.TestCase):
    def faux(self, n=120, **options):
        vols = [vol(i) for i in range(1, n + 1)]
        return FauxFsHub(vols, {v["id"]: trace((1.4, 43.6), (1.0, 44.0), (-1.2, 46.2)) for v in vols}, **options)

    def test_pagination_par_curseur_malgre_un_plafond_de_page(self):
        """Le serveur plafonne à 50 alors qu'on en demande 100 : arrêter sur « page plus courte » perdrait des vols."""
        with self.faux(120, plafond=50) as faux:
            vols = client(faux).lister_vols(42)
        self.assertEqual([v["id"] for v in vols], list(range(1, 121)))

    def test_demande_100_par_page_avec_le_curseur(self):
        with self.faux(120, plafond=50) as faux:
            client(faux).lister_vols(42)
            appels = faux.appels("/api/v3/pilot/42/flight")
        self.assertIn("limit=100", appels[0])
        self.assertIn("cursor=0", appels[0])
        self.assertIn("cursor=50", appels[1])

    def test_aucun_vol_204(self):
        with FauxFsHub([], {}) as faux:
            self.assertEqual(client(faux).lister_vols(42), [])

    def test_pagination_qui_boucle_s_arrete(self):
        with self.faux(5, boucle=True) as faux:
            vols = client(faux).lister_vols(42)
            self.assertEqual(len(faux.appels("/api/v3/pilot/42/flight")), 2)       # la seconde page n'apporte rien : arrêt
        self.assertEqual(len(vols), 5)

    def test_maximum_de_vols(self):
        with self.faux(120, plafond=50) as faux:
            self.assertEqual(len(client(faux).lister_vols(42, maximum=60)), 60)

    def test_tri_par_date_de_depart(self):
        vols = [vol(1, "2026-03-01"), vol(2, "2026-01-01"), vol(3, "2026-02-01")]
        with FauxFsHub(vols, {}) as faux:
            self.assertEqual([v["id"] for v in client(faux).lister_vols(42)], [2, 3, 1])

    def test_jeton_envoye_en_en_tete_jamais_dans_l_adresse(self):
        with self.faux(3) as faux:
            client(faux).lister_vols(42)
            self.assertTrue(all(jeton == JETON for _, jeton in faux.journal))
            self.assertTrue(all(JETON not in chemin for chemin, _ in faux.journal))

    def test_jeton_refuse_401(self):
        with self.faux(3) as faux:
            with self.assertRaises(source_fshub.JetonRefuse) as contexte:
                client(faux, jeton="mauvais").lister_vols(42)
        self.assertNotIn("mauvais", str(contexte.exception))

    def test_jeton_vide_refuse(self):
        with self.assertRaises(ValueError):
            source_fshub.Client("  ")

    def test_le_jeton_ne_s_affiche_jamais(self):
        with self.faux(3) as faux:
            c = client(faux)
            c.lister_vols(42)
            self.assertNotIn(JETON, repr(c))
            self.assertNotIn(JETON, "\n".join(c.sortie))

    def test_surcharge_429_retry_after_respecte(self):
        with self.faux(3) as faux:
            faux.pannes["/api/v3/pilot/42/flight"] = [429]
            c = client(faux)
            self.assertEqual(len(c.lister_vols(42)), 3)
        self.assertIn(7, c.attentes)                           # Retry-After du serveur
        self.assertTrue(any("429" in ligne for ligne in c.sortie))

    def test_erreur_serveur_500_reessayee_puis_abandon(self):
        with self.faux(3) as faux:
            faux.pannes["/api/v3/pilot/42/flight"] = [500, 500]
            self.assertEqual(len(client(faux).lister_vols(42)), 3)
        with self.faux(3) as faux:
            faux.pannes["/api/v3/pilot/42/flight"] = [500] * 10
            with self.assertRaises(source_fshub.ErreurFsHub) as contexte:
                client(faux, essais=3).lister_vols(42)
            self.assertEqual(len(faux.appels("/api/v3/pilot/42/flight")), 3)
        self.assertIn("échec répété", str(contexte.exception))

    def test_trace_absente_404_et_vide(self):
        faux = FauxFsHub([vol(1), vol(2)], {1: "404", 2: None})
        with faux:
            c = client(faux)
            self.assertIsNone(c.trace(1))
            self.assertIsNone(c.trace(2))

    def test_utilisateur(self):
        with self.faux(1) as faux:
            self.assertEqual(client(faux).utilisateur()["id"], 42)


class TestCacheEtTelechargement(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cache = source_fshub.Cache(Path(self._tmp.name) / "fshub")

    def tearDown(self):
        self._tmp.cleanup()

    def donnees(self):
        vols = [vol(1), vol(2), vol(3)]
        return FauxFsHub(vols, {1: trace((1, 43), (2, 44)), 2: None, 3: trace((3, 45), (4, 46))})

    def test_telechargement_et_cache(self):
        with self.donnees() as faux:
            bilan = source_fshub.telecharger(client(faux), self.cache, 42, journal=lambda _: None)
        self.assertEqual(bilan, {"vols": 3, "sans_date": 0, "depuis_cache": 0, "telechargees": 3, "sans_trace": 1})
        self.assertEqual([v["id"] for v in self.cache.lire_vols()], [1, 2, 3])
        self.assertTrue(self.cache.a_la_trace(2))                  # un vol sans trace est mémorisé aussi : pas redemandé
        self.assertIsNone(self.cache.lire_trace(2))
        self.assertEqual(len(fshub_traces.points(self.cache.lire_trace(1))), 2)

    def test_relancer_ne_retelecharge_que_le_nouveau(self):
        with self.donnees() as faux:
            source_fshub.telecharger(client(faux), self.cache, 42, journal=lambda _: None)
            avant = len(faux.appels("/api/v3/flight/"))
            faux.vols.append(vol(4))
            faux.traces[4] = trace((5, 47), (6, 48))
            bilan = source_fshub.telecharger(client(faux), self.cache, 42, journal=lambda _: None)
            apres = len(faux.appels("/api/v3/flight/"))
        self.assertEqual((avant, apres), (3, 4))
        self.assertEqual(bilan["depuis_cache"], 3)
        self.assertEqual(bilan["telechargees"], 1)

    def test_reprise_apres_interruption(self):
        """Un échec en cours de route garde ce qui est déjà en cache."""
        with self.donnees() as faux:
            faux.pannes["/api/v3/flight/3/geo"] = [500] * 10
            with self.assertRaises(source_fshub.ErreurFsHub):
                source_fshub.telecharger(client(faux, essais=2), self.cache, 42, journal=lambda _: None)
            self.assertTrue(self.cache.a_la_trace(1))
            self.assertFalse(self.cache.a_la_trace(3))
            faux.pannes.clear()
            bilan = source_fshub.telecharger(client(faux), self.cache, 42, journal=lambda _: None)
        self.assertEqual((bilan["depuis_cache"], bilan["telechargees"]), (2, 1))

    def test_pas_de_fichier_a_moitie_ecrit(self):
        self.cache.ecrire_trace(1, trace((1, 43), (2, 44)))
        self.assertEqual(list(self.cache.geo.glob("*.tmp")), [])

    def test_cache_absent_message_clair(self):
        with self.assertRaises(source_fshub.ErreurFsHub) as contexte:
            self.cache.lire_vols()
        self.assertIn("telecharger", str(contexte.exception))

    def test_cache_du_notebook_utilisable_tel_quel(self):
        """Le dossier `.fshub_cache` du PC (un `<id>.json` par vol : la valeur `data`) est lisible par ce cache."""
        self.cache.geo.mkdir(parents=True)
        (self.cache.geo / "7.json").write_text(json.dumps(trace((1, 43), (2, 44), (3, 45))), encoding="utf-8")
        self.assertEqual(len(fshub_traces.points(self.cache.lire_trace(7))), 3)


class TestVolsDates(unittest.TestCase):
    """Tout vol daté est importable (les doublons d'un vol enregistré par Cockpit sont écartés à l'import, par chevauchement)."""

    def test_vol_date_par_le_depart_ou_l_arrivee_et_sans_date_ecarte(self):
        self.assertTrue(source_fshub.a_importer({"id": 1, "departure": {"time": "2030-01-01T00:00:00Z"}, "arrival": {"time": None}}))
        self.assertTrue(source_fshub.a_importer({"id": 2, "departure": None, "arrival": {"time": "2023-04-30T10:00:00Z"}}))     # commence en l'air
        for sans_date in ({"id": 3}, {"id": 4, "departure": None, "arrival": None}, {"id": 5, "departure": {"time": "n'importe quoi"}}):
            self.assertFalse(source_fshub.a_importer(sans_date), sans_date)

    def test_les_traces_des_vols_sans_date_ne_sont_pas_telechargees(self):
        vols = [vol(1, "2026-11-22"), {**vol(2), "departure": None, "arrival": None}, vol(3, "2027-02-01")]
        traces = {v["id"]: trace((1, 43), (2, 44)) for v in vols}
        with tempfile.TemporaryDirectory() as tmp, FauxFsHub(vols, traces) as faux:
            cache = source_fshub.Cache(Path(tmp))
            bilan = source_fshub.telecharger(client(faux), cache, 42, journal=lambda _: None)
            demandes = faux.appels("/api/v3/flight/")
            self.assertEqual(len(cache.lire_vols()), 3)                                  # la liste, elle, reste complète
        self.assertEqual((bilan["vols"], bilan["sans_date"], bilan["telechargees"]), (3, 1, 2))
        self.assertEqual(sorted(demandes), ["/api/v3/flight/1/geo", "/api/v3/flight/3/geo"])

    def test_tri_chronologique_avec_repli_sur_l_arrivee(self):
        en_l_air = {**vol(1), "departure": None, "arrival": {"icao": "LFLY", "time": "2023-04-30T10:00:00Z"}}
        with FauxFsHub([vol(2, "2023-05-01"), en_l_air, vol(3, "2023-04-01")], {}) as faux:
            self.assertEqual([v["id"] for v in client(faux).lister_vols(42)], [3, 1, 2])


class TestTraces(unittest.TestCase):
    def test_points_ignore_les_marqueurs_et_les_valeurs_invalides(self):
        geo = trace((1, 43), (2, 44), (3, 45))
        geo["track"]["features"][1]["geometry"]["coordinates"] += [[None, 1], [200, 10], ["a", "b"], [5]]
        self.assertEqual(fshub_traces.points(geo), [[1.0, 43.0], [2.0, 44.0], [3.0, 45.0]])

    def test_multilignes_et_absence_de_trace(self):
        geo = {"track": {"features": [{"geometry": {"type": "MultiLineString", "coordinates": [[[1, 1], [2, 2]], [[3, 3]]]}}]}}
        self.assertEqual(len(fshub_traces.points(geo)), 3)
        for vide in (None, {}, {"track": None}, {"track": {"features": []}}):
            self.assertEqual(fshub_traces.points(vide), [])

    def test_distance_connue(self):
        # Paris → Londres ≈ 344 km
        self.assertAlmostEqual(fshub_traces.distance_km([2.35, 48.85], [-0.13, 51.51]), 344, delta=3)
        self.assertEqual(fshub_traces.distance_km([1, 1], [1, 1]), 0)
        self.assertAlmostEqual(fshub_traces.distance_km([0, 0], [180, 0]), 20015, delta=5)       # antipodes : pas de domaine mathématique dépassé

    @staticmethod
    def ligne(n, pas_km=1.0, lng0=1.0, lat=43.0):
        """n points alignés d'est en ouest, séparés d'environ `pas_km` (à cette latitude : 1° de longitude ≈ 81 km)."""
        return [[lng0 + k * pas_km / 81.3, lat] for k in range(n)]

    def test_saut_isole_detecte(self):
        pts = self.ligne(10) + self.ligne(10, lng0=-100.0, lat=35.0)             # deux vols aux antipodes l'un de l'autre, collés
        sauts = fshub_traces.sauts(pts)
        self.assertEqual([i for i, _ in sauts], [9])
        self.assertGreater(sauts[0][1], 8000)
        self.assertEqual(fshub_traces.sauts(self.ligne(10)), [])
        self.assertEqual(fshub_traces.sauts([]), [])
        self.assertEqual(fshub_traces.sauts([[1.0, 1.0]]), [])

    def test_vol_rapide_ou_accelere_n_est_pas_un_saut(self):
        """Des écarts réguliers de 40 km (avion rapide, simulateur accéléré) ne sont pas des sauts : ils ne sont pas isolés."""
        self.assertEqual(fshub_traces.sauts(self.ligne(30, pas_km=40)), [])
        pts = self.ligne(10, pas_km=1) + self.ligne(8, pas_km=42, lng0=1.2)          # le vol accélère d'un coup : 1 km puis 42 km par point
        self.assertEqual(fshub_traces.sauts(pts), [])

    def test_saut_court_mais_isole_detecte(self):
        """Un écart de 46 km au milieu d'écarts de 1,5 km est un saut (cas réel : vol 4572133), même sous 100 km."""
        pts = self.ligne(12, pas_km=1.5) + self.ligne(10, pas_km=1.5, lng0=1.0 + 46 / 81.3 + 0.2)
        self.assertEqual(len(fshub_traces.sauts(pts)), 1)

    def test_vol_immobile_puis_saut_voisins_nuls(self):
        """Voisins tous à l'arrêt (écart habituel nul) : le plancher de 0,5 km s'applique, le saut reste détecté."""
        pts = [[1.0, 43.0]] * 5 + self.ligne(6, lng0=3.0)
        self.assertEqual([i for i, _ in fshub_traces.sauts(pts)], [4])

    def test_intervalle_estime(self):
        self.assertAlmostEqual(fshub_traces.intervalle_s(1900, 101), 19.0)
        self.assertEqual(fshub_traces.intervalle_s(82, 15), 10.0)              # borné : une durée aberrante ne donne pas 5 s
        self.assertEqual(fshub_traces.intervalle_s(10000, 11), 30.0)
        for inconnu in (None, 0, -5, "x"):
            self.assertEqual(fshub_traces.intervalle_s(inconnu, 50), fshub_traces.INTERVALLE_DEFAUT_S)
        self.assertEqual(fshub_traces.intervalle_s(100, 1), fshub_traces.INTERVALLE_DEFAUT_S)

    def test_troncons_vol_sans_saut(self):
        pts = self.ligne(40)
        t = fshub_traces.troncons(pts, 39 * 19)
        self.assertEqual(len(t), 1)
        self.assertEqual((t[0]["debut"], t[0]["fin"], t[0]["n"], t[0]["statut"]), (0, 39, 40, "garde"))
        self.assertAlmostEqual(t[0]["duree_s"], 39 * 19, delta=1)
        self.assertAlmostEqual(t[0]["vitesse_kt"], (39 * 1.0 / 1.852) / (39 * 19 / 3600), delta=1)      # 1 km / 19 s ≈ 102 kt

    def test_troncons_fantome_court_garde(self):
        """Avion à l'arrêt (fantôme), puis vol de 20 points, puis fragment de 4 points (court) : trois tronçons."""
        pts = [[1.0, 43.0]] * 3 + self.ligne(20, lng0=5.0) + self.ligne(4, lng0=-50.0, lat=10.0)
        t = fshub_traces.troncons(pts, (len(pts) - 1) * 19)
        self.assertEqual([x["statut"] for x in t], ["fantome", "garde", "court"])
        self.assertEqual([(x["debut"], x["fin"]) for x in t], [(0, 2), (3, 22), (23, 26)])
        self.assertEqual(sum(x["n"] for x in t), len(pts))                      # aucun point perdu ni compté deux fois
        self.assertEqual(fshub_traces.troncons(pts, (len(pts) - 1) * 19, piece_min_s=30)[2]["statut"], "garde")

    def test_troncons_vide_et_point_unique(self):
        self.assertEqual(fshub_traces.troncons([]), [])
        t = fshub_traces.troncons([[1.0, 1.0]], 0)
        self.assertEqual((t[0]["n"], t[0]["statut"], t[0]["vitesse_kt"]), (1, "fantome", None))

    def test_resume_ecarts(self):
        self.assertEqual(fshub_traces.resume_ecarts([[1, 1]]), {"mediane_km": 0.0, "max_km": 0.0})
        r = fshub_traces.resume_ecarts([[0, 0], [0.1, 0], [0.2, 0], [5, 0]])
        self.assertLess(r["mediane_km"], 12)
        self.assertGreater(r["max_km"], 500)


class TestRapport(unittest.TestCase):
    def test_rapport_hors_ligne(self):
        """Le rapport compte vols sans trace, sans départ et à sauts, sans réseau."""
        with tempfile.TemporaryDirectory() as tmp:
            cache = source_fshub.Cache(Path(tmp))
            vols = [vol(1), vol(2), {**vol(3), "departure": None}, vol(4)]
            cache.ecrire_vols(vols)
            cache.ecrire_trace(1, trace((1.0, 43.0), (1.1, 43.0), (1.2, 43.0)))                    # normal
            cache.ecrire_trace(2, None)                                                              # sans trace
            cache.ecrire_trace(3, trace((1.0, 43.0), (1.1, 43.0), (-100.0, 35.0), (-100.1, 35.0)))  # sans départ, avec un saut
            # vol 4 : trace jamais téléchargée
            sortie = io.StringIO()
            with contextlib.redirect_stdout(sortie):
                importer_fshub.main(["--dossier", tmp, "rapport"])
        texte = sortie.getvalue()
        self.assertIn("4 vols en cache : 2 avec trace, 1 sans trace", texte)
        self.assertIn("1 dont la trace n'a pas été téléchargée", texte)
        self.assertIn("Sans aéroport de départ (commencent en l'air) : 1", texte)
        self.assertIn("au moins un saut (déplacement isolé : au moins 30 km et 20 fois l'écart habituel) : 1 (dont 1 sans départ)", texte)
        self.assertIn("Découpés aux sauts : 1 vols → 2 tronçons", texte)
        ligne = next(l for l in texte.splitlines() if l.strip().startswith("3 "))
        self.assertIn("-", ligne.split()[2])                                                         # pas de départ affiché par un tiret

    def test_importer_ecarte_les_vols_deja_enregistres_par_cockpit(self):
        """Sans date limite, la reconstruction en ligne de commande écarte, comme la page, un vol FsHub qui chevauche un vol de l'enregistreur."""
        with tempfile.TemporaryDirectory() as tmp:
            cache = source_fshub.Cache(Path(tmp) / "fshub")
            cache.ecrire_vols([vol(1, "2026-11-23"), vol(2, "2026-11-24")])
            for identifiant in (1, 2):
                cache.ecrire_trace(identifiant, trace((1.0, 43.0), (1.1, 43.0), (1.2, 43.0)))
            base = Path(tmp) / "cockpit.sqlite"
            stockage.initialiser(base)
            debut = int(datetime(2026, 11, 23, 10, 0, 30, tzinfo=timezone.utc).timestamp() * 1000)
            connexion = stockage.ouvrir(base)
            try:
                with connexion:
                    connexion.execute("INSERT INTO vols (uuid, simulateur, enregistreur, debut_utc, fin_utc, statut, avion, recu_le, derniere_activite) "
                                      "VALUES ('x', 'MSFS2024', '0.3.0', ?, ?, 'termine', '{}', 1, 1)", (debut, debut + 600_000))
            finally:
                connexion.close()
            sortie = io.StringIO()
            with mock.patch.object(configuration, "OURAIRPORTS", Path(tmp) / "absent"), contextlib.redirect_stdout(sortie):
                importer_fshub.main(["--dossier", str(cache.dossier), "importer", "--base", str(base)])
            connexion = stockage.ouvrir(base)
            try:
                importes = [r[0] for r in connexion.execute("SELECT json_extract(avion, '$.fshub_id') FROM vols WHERE enregistreur = ?",
                                                            (stockage.ENREGISTREUR_IMPORT,))]
            finally:
                connexion.close()
        self.assertEqual(importes, [2])
        self.assertIn("déjà enregistrés par Cockpit au même moment : 1", sortie.getvalue())

    def test_jeton_jamais_en_argument(self):
        """Le script n'a aucune option pour recevoir le jeton sur la ligne de commande (visible dans `ps`)."""
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            importer_fshub.main(["telecharger", "--jeton", "x"])


if __name__ == "__main__":
    unittest.main()
