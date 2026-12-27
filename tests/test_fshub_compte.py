"""Compte FsHub de la page Paramètres : clé vérifiée, gardée au coffre et jamais rendue ; import qui n'ajoute que les vols manquants."""

import json
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from aides import RACINE  # noqa: F401 - met serveur/ dans le chemin d'import

from fastapi.testclient import TestClient

import configuration
import principal
import stockage
import traitement
from sources.fshub import client as source_fshub
from sources.fshub import mise_a_jour
from test_fshub import JETON, FauxFsHub
from test_fshub_import import geo, ligne, vol

JOUR = "2024-05-{:02d}T10:{:02d}:00.000000Z"


def vol_du(identifiant, jour):
    return vol(identifiant, depart=JOUR.format(jour, 0), arrivee=JOUR.format(jour, 20))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.racine = Path(tmp.name)
        self.faux = self.enterContext(FauxFsHub([vol_du(i, i) for i in (1, 2, 3)], {1: geo(ligne(61)), 2: geo(ligne(61)), 3: None}))
        for cle, valeur in {"BASE": self.racine / "cockpit.sqlite", "COFFRE": self.racine / "prive" / "secrets.json", "FSHUB": self.racine / "fshub",
                            "FSHUB_URL": self.faux.url, "OURAIRPORTS": self.racine / "ourairports"}.items():
            self.enterContext(mock.patch.object(configuration, cle, valeur))
        self.enterContext(mock.patch.dict(traitement._aeroports, clear=True))            # sans les aéroports chargés par d'autres tests
        self.client = self.enterContext(TestClient(principal.app))

    def relier(self):
        reponse = self.client.put("/api/fshub/cle", json={"cle": f"  {JETON}\n"})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        return reponse

    def importer(self):
        self.assertEqual(self.client.post("/api/fshub/import").status_code, 202)
        return self.attendre_fin()

    def attendre_fin(self):
        limite = time.monotonic() + 30
        while (etat := self.client.get("/api/fshub").json())["tache"]["en_cours"]:
            self.assertLess(time.monotonic(), limite, "l'import ne se termine pas")
            time.sleep(0.05)
        return etat

    def fshub_presents(self):
        return sorted(v["avion"]["fshub_id"] for v in self.client.get("/api/vols").json()["vols"] if v["avion"].get("source") == "fshub")


class TestCle(Base):
    def test_cle_verifiee_gardee_en_600_et_jamais_rendue(self):
        self.assertEqual(self.client.get("/api/fshub").json()["compte"], None)
        reponse = self.relier()
        compte = reponse.json()["compte"]
        self.assertEqual((compte["nom"], compte["pilote"]), ("Pilote Test", 42))
        self.assertEqual(set(compte), {"pilote", "nom", "enregistree"})
        etat = self.client.get("/api/fshub")
        self.assertEqual(etat.headers["cache-control"], "no-store")
        for texte in (reponse.text, etat.text, self.client.get("/api/reglages").text):
            self.assertNotIn(JETON, texte)
        self.assertEqual(stat.S_IMODE(configuration.COFFRE.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(configuration.COFFRE.parent.stat().st_mode), 0o700)
        self.assertNotIn(JETON.encode(), configuration.BASE.read_bytes(), "ni dans la base, donc ni dans ses sauvegardes")

    def test_cle_refusee_l_ancienne_reste(self):
        self.relier()
        avant = configuration.COFFRE.read_bytes()
        for cle in ("mauvaise-cle-0123", "", "courte", "avec espace 0123", "a\r\nX-Autre: 1", None, 12, ["x"]):
            with self.subTest(cle=cle):
                self.assertEqual(self.client.put("/api/fshub/cle", json={"cle": cle}).status_code, 422)
        self.assertEqual(configuration.COFFRE.read_bytes(), avant)

    def test_fshub_en_panne_ou_injoignable_cle_non_gardee(self):
        self.faux.pannes["/api/v3/user"] = [500]
        debut = time.monotonic()
        reponse = self.client.put("/api/fshub/cle", json={"cle": JETON})
        self.assertEqual(reponse.status_code, 502)
        self.assertLess(time.monotonic() - debut, 3, "un seul essai, sans pause : la page attend")
        self.assertNotIn(JETON, reponse.text)
        self.assertFalse(configuration.COFFRE.exists())

    def test_oublier_la_cle(self):
        self.relier()
        self.assertIsNone(self.client.delete("/api/fshub/cle").json()["compte"])
        self.assertNotIn(JETON, configuration.COFFRE.read_text())
        self.assertEqual(self.client.post("/api/fshub/import").status_code, 422)

    def test_ecriture_refusee_depuis_un_autre_site(self):
        for methode, adresse in (("PUT", "/api/fshub/cle"), ("DELETE", "/api/fshub/cle"), ("POST", "/api/fshub/import")):
            self.assertEqual(self.client.request(methode, adresse, json={"cle": JETON}, headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)


class TestImport(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(source_fshub.Client.__init__, "__defaults__", (source_fshub.BASE_URL, 0.0, 2, 10, lambda _s: None, print)))
        self.relier()

    def sauvegardes(self):
        return list((self.racine / "sauvegardes").glob("avant-maj-fshub-*.sqlite"))

    def test_premier_import_puis_seulement_le_nouveau(self):
        etat = self.importer()
        self.assertEqual(etat["tache"]["dernier"]["statut"], "ok", etat)
        self.assertEqual((self.fshub_presents(), etat["vols"]), ([1, 2], 2))
        self.assertIn("2 vols FsHub importés (1 sans trace)", etat["tache"]["dernier"]["message"])
        self.assertIn("onglet Aéroports", etat["tache"]["dernier"]["message"])      # sans OurAirports : on dit quoi faire
        self.assertEqual(len(self.sauvegardes()), 1)
        uuids = {v["uuid"]: v["recu_le"] for v in self.client.get("/api/vols").json()["vols"]}
        self.faux.vols.append(vol_du(4, 4))
        self.faux.traces[4] = geo(ligne(61))
        etat = self.importer()
        self.assertEqual(self.fshub_presents(), [1, 2, 4])
        self.assertEqual((etat["tache"]["dernier"]["importes"], etat["tache"]["dernier"]["deja"]), (1, 2))
        apres = {v["uuid"]: v["recu_le"] for v in self.client.get("/api/vols").json()["vols"]}
        self.assertEqual({u: apres[u] for u in uuids}, uuids, "vols déjà importés non réécrits")
        self.assertEqual(len(self.faux.appels("/api/v3/flight/1/geo")), 1, "trace gardée en cache")
        sauvegardes = len(self.sauvegardes())
        self.assertIn("Aucun nouveau vol", self.importer()["tache"]["dernier"]["message"])
        self.assertEqual(len(self.sauvegardes()), sauvegardes, "rien à écrire : pas de copie de la base")

    def test_un_vol_supprime_ne_revient_pas(self):
        self.importer()
        [uuid] = [v["uuid"] for v in self.client.get("/api/vols").json()["vols"] if v["avion"]["fshub_id"] == 1]
        self.assertEqual(self.client.delete(f"/api/vols/{uuid}").status_code, 200)
        self.importer()
        self.assertEqual(self.fshub_presents(), [2])

    def test_un_vol_deja_enregistre_par_cockpit_est_laisse_de_cote(self):
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            with connexion:
                connexion.execute("INSERT INTO vols (uuid, simulateur, enregistreur, debut_utc, fin_utc, statut, avion, recu_le, derniere_activite) "
                                  "VALUES ('x', 'MSFS2024', '0.3.0', 1714557660000, 1714558000000, 'termine', '{}', 1, 1)")      # 1er mai 2024, 10 h 01
        finally:
            connexion.close()
        etat = self.importer()
        self.assertEqual(self.fshub_presents(), [2])
        self.assertEqual(etat["tache"]["dernier"]["enregistres"], 1)

    def test_cle_revoquee_message_clair_sans_la_cle(self):
        coffre = json.loads(configuration.COFFRE.read_text())
        coffre["fshub"]["cle"] = "cle-revoquee-0123456789"
        configuration.COFFRE.write_text(json.dumps(coffre))
        with self.assertLogs("cockpit", "ERROR") as journal:
            dernier = self.importer()["tache"]["dernier"]
        self.assertEqual(dernier["statut"], "erreur")
        self.assertIn("refuse le jeton", dernier["message"])
        self.assertNotIn("cle-revoquee", dernier["message"] + "".join(journal.output))
        self.assertEqual((self.fshub_presents(), self.sauvegardes()), ([], []))

    def test_une_seule_tache_a_la_fois(self):
        retenue = threading.Event()
        self.addCleanup(retenue.set)
        vraie = source_fshub.telecharger
        with mock.patch.object(source_fshub, "telecharger", lambda *a, **o: (o["progres"](1, 3), retenue.wait(20), vraie(*a, **o))[2]):
            self.assertEqual(self.client.post("/api/fshub/import").status_code, 202)
            limite = time.monotonic() + 10
            while (tache := self.client.get("/api/fshub").json()["tache"])["avancement"] is None and time.monotonic() < limite:
                time.sleep(0.02)
            self.assertEqual((tache["libelle"], tache["avancement"]), ("Traces des vols", {"fait": 1, "total": 3}))
            self.assertEqual(self.client.post("/api/fshub/import").status_code, 409)
            refus = self.client.post("/api/aeroports/mise-a-jour")
            self.assertEqual(refus.status_code, 423)
            self.assertIn("Import FsHub", refus.json()["detail"])
            retenue.set()
            self.attendre_fin()
        self.assertFalse(mise_a_jour.TACHE.etat()["en_cours"])


if __name__ == "__main__":
    unittest.main()
