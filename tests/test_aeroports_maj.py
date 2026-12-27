"""Mise à jour des aéroports depuis la page Paramètres : téléchargement (serveur HTTP local), recalcul des vols importés depuis le cache FsHub,
sauvegarde, échec sans dégât, une seule tâche à la fois, routes de l'API."""

import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from aides import RACINE  # noqa: F401 - met serveur/ dans le chemin d'import

from fastapi.testclient import TestClient

from sources.ourairports import mise_a_jour as aeroports_maj
import configuration
from sources.fshub import construction as fshub_import
from sources import ourairports
import principal
from sources.fshub import client as source_fshub
import stockage
import traitement
from test_fshub_import import geo, ligne, vol
from test_ourairports import ENTETE_A, ENTETE_P, aeroport

BOURRAGE = [aeroport(f"XX{k:04d}", "small_airport", f"Terrain lointain {k}", -60 - k / 1000, 150.0) for k in range(1500)]   # > 100 Ko


class Fichiers(BaseHTTPRequestHandler):
    """Sert airports.csv et runways.csv ; `nom_lfbo` change le nom de l'aéroport de départ, `echec` répond 500, `retenue` fait attendre."""
    nom_lfbo = "Toulouse ancien"
    echec = False
    retenue: threading.Event | None = None

    def do_GET(self):
        if Fichiers.retenue is not None:
            Fichiers.retenue.wait(10)
        if Fichiers.echec:
            self.send_error(500)
            return
        if self.path.endswith("airports.csv"):
            lignes = [ENTETE_A, aeroport("LFBO", "large_airport", Fichiers.nom_lfbo, 43.0, 1.0, icao="LFBO"),
                      aeroport("LFBH", "medium_airport", "La Rochelle", 43.0, 1.35, icao="LFBH"), *BOURRAGE]
        else:
            lignes = [ENTETE_P] + [f'{k},1,"XX{k:04d}",3000,100,"ASP",1,0,"09",,,,90,0,"27",,,,270,0' for k in range(2500)]
        corps = ("\n".join(lignes) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *_):
        pass


class Base(unittest.TestCase):
    """Base temporaire avec deux vols importés de FsHub (100 et 101) et leur cache ; aéroports téléchargés depuis le serveur local."""

    @classmethod
    def setUpClass(cls):
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), Fichiers)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def setUp(self):
        Fichiers.nom_lfbo, Fichiers.echec, Fichiers.retenue = "Toulouse ancien", False, None
        self.tmp = tempfile.TemporaryDirectory()
        racine = Path(self.tmp.name)
        self.anciens = {k: getattr(configuration, k) for k in ("BASE", "OURAIRPORTS", "OURAIRPORTS_URL", "FSHUB")}
        configuration.BASE = racine / "cockpit.sqlite"
        configuration.OURAIRPORTS = racine / "ourairports"
        configuration.OURAIRPORTS_URL = f"http://127.0.0.1:{self.http.server_address[1]}/{{}}.csv"
        configuration.FSHUB = racine / "fshub"
        self.ancienne_base_aeroports = dict(traitement._aeroports)
        traitement._aeroports.clear()
        # premier état : fichiers téléchargés, vols importés avec l'ancien nom
        ourairports.telecharger(configuration.OURAIRPORTS, journal=lambda _: None, url=configuration.OURAIRPORTS_URL)
        base = ourairports.charger(configuration.OURAIRPORTS)
        self.vols_fshub = [vol(100), vol(101, depart="2024-05-02T10:00:00.000000Z", arrivee="2024-05-02T10:20:00.000000Z")]
        cache = source_fshub.Cache(configuration.FSHUB)
        cache.ecrire_vols(self.vols_fshub)
        stockage.initialiser(configuration.BASE)
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            for v in self.vols_fshub:
                cache.ecrire_trace(v["id"], geo(ligne(61)))
                stockage.importer_vols(connexion, v["id"], fshub_import.construire_vols(v, geo(ligne(61)), base=base))
        finally:
            connexion.close()

    def tearDown(self):
        for cle, valeur in self.anciens.items():
            setattr(configuration, cle, valeur)
        traitement._aeroports.clear()
        traitement._aeroports.update(self.ancienne_base_aeroports)
        Fichiers.retenue = None
        self.tmp.cleanup()

    def departs(self) -> dict:
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            return {v["avion"]["fshub_id"]: v["resume"]["depart"]["nom"] for v in stockage.lister(connexion, 100)}
        finally:
            connexion.close()

    def version(self) -> int:
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            return stockage.version(connexion)
        finally:
            connexion.close()

    def sauvegardes(self) -> list[str]:
        return sorted(p.name for p in (configuration.BASE.parent / "sauvegardes").glob("avant-maj-aeroports-*.sqlite"))


class TestExecution(Base):
    def test_les_vols_importes_prennent_les_nouveaux_noms(self):
        self.assertEqual(self.departs(), {100: "Toulouse ancien", 101: "Toulouse ancien"})
        Fichiers.nom_lfbo = "Toulouse-Blagnac"
        etapes = []
        bilan = aeroports_maj.executer(etapes.append)
        self.assertEqual(etapes, ["telechargement", "chargement", "vols", "fshub"])
        self.assertEqual(self.departs(), {100: "Toulouse-Blagnac", 101: "Toulouse-Blagnac"})
        self.assertEqual(bilan["importes"], 2)
        self.assertEqual(bilan["aeroports"], 2 + len(BOURRAGE))
        self.assertEqual(bilan["pistes"], len(BOURRAGE), "seules comptent les pistes d'un aéroport connu")
        self.assertEqual(len(self.sauvegardes()), 1, "base sauvegardée avant de réécrire les vols")
        self.assertEqual(traitement.aeroports_charges()[1].par_code("LFBO").nom, "Toulouse-Blagnac", "les analyses suivantes ont la nouvelle base")
        self.assertIn("2 vol(s) FsHub mis à jour", aeroports_maj.message(bilan))

    def test_un_vol_supprime_ne_revient_pas(self):
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            [supprime] = [v["uuid"] for v in stockage.lister(connexion, 100) if v["avion"]["fshub_id"] == 101]
            self.assertTrue(stockage.supprimer(connexion, supprime))
        finally:
            connexion.close()
        Fichiers.nom_lfbo = "Toulouse-Blagnac"
        bilan = aeroports_maj.executer()
        self.assertEqual(self.departs(), {100: "Toulouse-Blagnac"})
        self.assertEqual(bilan["importes"], 1)

    def test_echec_du_telechargement_sans_degat(self):
        avant_fichier = (configuration.OURAIRPORTS / "airports.csv").read_bytes()
        avant_version = self.version()
        Fichiers.echec = True
        with self.assertRaises(Exception):
            aeroports_maj.executer()
        self.assertEqual((configuration.OURAIRPORTS / "airports.csv").read_bytes(), avant_fichier)
        self.assertEqual(self.version(), avant_version, "la base n'est pas touchée")
        self.assertEqual(self.sauvegardes(), [])
        self.assertEqual(self.departs(), {100: "Toulouse ancien", 101: "Toulouse ancien"})

    def test_trois_sauvegardes_gardees(self):
        dossier = configuration.BASE.parent / "sauvegardes"
        dossier.mkdir()
        for k in range(5):
            (dossier / f"avant-maj-aeroports-2026-01-0{k + 1}-000000.sqlite").write_bytes(b"x")
        (dossier / "avant-import-fshub-2026-01-01-000000.sqlite").write_bytes(b"x")
        aeroports_maj.executer()
        restantes = self.sauvegardes()
        self.assertEqual(len(restantes), 3)
        self.assertNotIn("avant-maj-aeroports-2026-01-03-000000.sqlite", restantes)
        self.assertTrue((dossier / "avant-import-fshub-2026-01-01-000000.sqlite").exists(), "les autres sauvegardes ne sont pas concernées")


class TestApi(Base):
    def attendre_fin(self, client, delai=30):
        limite = time.monotonic() + delai
        while time.monotonic() < limite:
            etat = client.get("/api/aeroports").json()
            if not etat["tache"]["en_cours"]:
                return etat
            time.sleep(0.1)
        self.fail("la mise à jour ne se termine pas")

    def test_lancement_suivi_et_une_seule_a_la_fois(self):
        Fichiers.nom_lfbo = "Toulouse-Blagnac"
        Fichiers.retenue = threading.Event()
        with TestClient(principal.app) as client:
            etat = client.get("/api/aeroports")
            self.assertEqual(etat.headers["cache-control"], "no-store")
            self.assertEqual(set(etat.json()["fichiers"]), {"airports", "runways"})
            reponse = client.post("/api/aeroports/mise-a-jour")
            self.assertEqual(reponse.status_code, 202)
            self.assertTrue(reponse.json()["tache"]["en_cours"])
            self.assertEqual(reponse.json()["tache"]["libelle"], "Téléchargement d'OurAirports")
            self.assertEqual(client.post("/api/aeroports/mise-a-jour").status_code, 409)
            Fichiers.retenue.set()
            fin = self.attendre_fin(client)
        self.assertEqual(fin["tache"]["dernier"]["statut"], "ok", fin)
        self.assertIn("Aéroports à jour", fin["tache"]["dernier"]["message"])
        self.assertTrue(fin["chargee"])
        self.assertEqual(fin["aeroports"], 2 + len(BOURRAGE))
        self.assertEqual(self.departs()[100], "Toulouse-Blagnac")

    def test_echec_annonce(self):
        Fichiers.echec = True
        with TestClient(principal.app) as client:
            self.assertEqual(client.post("/api/aeroports/mise-a-jour").status_code, 202)
            fin = self.attendre_fin(client)
            self.assertEqual(client.post("/api/aeroports/mise-a-jour").status_code, 202, "après un échec, on peut relancer")
            self.attendre_fin(client)
        self.assertEqual(fin["tache"]["dernier"]["statut"], "erreur")
        self.assertIn("en échec", fin["tache"]["dernier"]["message"])

    def test_ecriture_venue_d_un_autre_site_refusee(self):
        with TestClient(principal.app) as client:
            self.assertEqual(client.post("/api/aeroports/mise-a-jour", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
