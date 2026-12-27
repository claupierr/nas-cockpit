"""API de réception et de lecture, sur une base temporaire (le contrat de l'enregistreur)."""

import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

from aides import T0, echantillon, sans_lieux, vol_reel, vol_synthetique

from fastapi.testclient import TestClient

import analyse
import configuration
import principal
import stockage
import traitement


def entete(debut=T0):
    return {"format": 1, "simulateur": "MSFS2024", "enregistreur": "0.1.0", "debut_utc": debut,
            "avion": {"titre": "C172SP G1000 Cargo", "modele_brut": "ATCCOM.AC_MODEL C172.0.text",
                      "immatriculation": "F-BOFN", "compagnie": None, "numero_vol": "TEA7910"}}


def lots_de(echantillons, taille=150):
    return [{"format": 1, "echantillons": echantillons[i:i + taille], "evenements": []}
            for i in range(0, len(echantillons), taille)]


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._ancienne_base = configuration.BASE
        configuration.BASE = Path(self._tmp.name) / "cockpit.sqlite"
        self.client = TestClient(principal.app)
        self.client.__enter__()                          # démarre le cycle de vie : crée la base, lance la clôture
        self.uuid = str(uuid.uuid4())

    def tearDown(self):
        self.client.__exit__(None, None, None)
        configuration.BASE = self._ancienne_base
        self._tmp.cleanup()

    def entete(self, **plus):
        return self.client.put(f"/api/vols/{self.uuid}", json={**entete(), **plus})

    def lot(self, numero, contenu):
        return self.client.put(f"/api/vols/{self.uuid}/lots/{numero}", json=contenu)

    def fin(self, lots, **plus):
        return self.client.post(f"/api/vols/{self.uuid}/fin", json={"lots": lots, "fin_utc": T0 + 600_000,
                                                                      "cause": "arret", **plus})

    def deposer_vol(self, echantillons, taille=150):
        self.assertEqual(self.entete().status_code, 200)
        lots = lots_de(echantillons, taille)
        for numero, contenu in enumerate(lots):
            self.assertEqual(self.lot(numero, contenu).status_code, 200)
        reponse = self.fin(len(lots))
        self.assertEqual(reponse.status_code, 200, reponse.text)
        return reponse.json()


class TestSante(Base):
    def test_sante(self):
        reponse = self.client.get("/sante")
        self.assertEqual((reponse.status_code, reponse.text), (200, "ok"))

    def test_liste_vide(self):
        self.assertEqual(self.client.get("/api/vols").json(), {"vols": []})


class TestCycle(Base):
    def test_vol_complet_reçu_puis_analyse(self):
        reponse = self.deposer_vol(vol_synthetique())
        self.assertEqual(reponse, {"statut": "termine", "analyse": "ok"})
        vol = self.client.get(f"/api/vols/{self.uuid}").json()
        self.assertEqual(vol["statut"], "termine")
        self.assertEqual(vol["cause_fin"], "arret")
        self.assertEqual(vol["avion"]["immatriculation"], "F-BOFN")
        self.assertEqual(vol["nb_echantillons"], len(vol_synthetique()))
        resultat = vol["analyse"]["resultat"]
        self.assertEqual(resultat["atterrissages"][0]["vz_contact"], -120.0)
        self.assertEqual(resultat["version"], analyse.VERSION_ANALYSE)

    def test_liste_resume(self):
        self.deposer_vol(vol_synthetique())
        ligne = self.client.get("/api/vols").json()["vols"][0]
        self.assertEqual(ligne["uuid"], self.uuid)
        self.assertEqual(ligne["analyse"], "ok")
        self.assertEqual(ligne["resume"]["nb_atterrissages"], 1)
        self.assertEqual(ligne["dernier_atterrissage"]["vz_contact"], -120.0)

    def test_vols_du_plus_recent_au_plus_ancien(self):
        for debut in (T0, T0 + 5_000_000, T0 + 2_000_000):
            self.uuid = str(uuid.uuid4())
            self.entete(debut_utc=debut)
        debuts = [v["debut_utc"] for v in self.client.get("/api/vols").json()["vols"]]
        self.assertEqual(debuts, sorted(debuts, reverse=True))

    def test_vol_reel_par_l_api_donne_la_meme_analyse_qu_en_direct(self):
        en_tete, echantillons, evenements, fin, lots = vol_reel("toulouse")
        self.assertEqual(self.client.put(f"/api/vols/{self.uuid}", json=en_tete).status_code, 200)
        for numero in sorted(lots, key=int):
            self.assertEqual(self.client.put(f"/api/vols/{self.uuid}/lots/{numero}", json=lots[numero]).status_code, 200)
        reponse = self.client.post(f"/api/vols/{self.uuid}/fin", json=fin)
        self.assertEqual(reponse.json()["analyse"], "ok")
        vol = self.client.get(f"/api/vols/{self.uuid}").json()
        self.assertEqual(sans_lieux(vol["analyse"]["resultat"]), analyse.analyser(echantillons))
        self.assertEqual(vol["analyse"]["resultat"], traitement.analyser_et_situer(echantillons))
        self.assertAlmostEqual(vol["analyse"]["resultat"]["atterrissages"][0]["vz_contact"], -51.6, delta=0.1)


class TestIdempotence(Base):
    def test_tout_peut_etre_renvoye(self):
        self.assertEqual(self.entete().json()["statut"], "cree")
        self.assertEqual(self.entete().json()["statut"], "inchange")
        contenu = lots_de(vol_synthetique())[0]
        self.assertEqual(self.lot(0, contenu).json()["statut"], "recu")
        self.assertEqual(self.lot(0, contenu).json()["statut"], "deja_recu")
        self.assertEqual(self.fin(1).json()["statut"], "termine")
        self.assertEqual(self.fin(1).json()["statut"], "deja_termine")
        self.assertEqual(self.client.get("/api/vols").json()["vols"][0]["nb_lots"], 1)

    def test_lots_dans_le_desordre(self):
        lots = lots_de(vol_synthetique())
        self.entete()
        for numero in reversed(range(len(lots))):
            self.assertEqual(self.lot(numero, lots[numero]).status_code, 200)
        self.assertEqual(self.fin(len(lots)).json()["analyse"], "ok")

    def test_ordre_des_cles_sans_importance(self):
        contenu = lots_de(vol_synthetique())[0]
        self.entete()
        self.lot(0, contenu)
        inverse = {"evenements": contenu["evenements"], "echantillons": contenu["echantillons"], "format": 1}
        self.assertEqual(self.lot(0, inverse).json()["statut"], "deja_recu")


class TestConflits(Base):
    def test_meme_numero_autre_contenu(self):
        lots = lots_de(vol_synthetique())
        self.entete()
        self.lot(0, lots[0])
        reponse = self.lot(0, lots[1])
        self.assertEqual(reponse.status_code, 409)
        self.assertIn("autre contenu", reponse.json()["detail"])

    def test_lot_sans_entete(self):
        self.assertEqual(self.lot(0, lots_de(vol_synthetique())[0]).status_code, 404)

    def test_fin_d_un_vol_inconnu(self):
        self.assertEqual(self.fin(1).status_code, 404)

    def test_fin_avec_lots_manquants(self):
        lots = lots_de(vol_synthetique())
        self.entete()
        self.lot(0, lots[0])
        self.lot(2, lots[2])
        reponse = self.fin(3)
        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(reponse.json()["manquants"], [1])
        self.assertEqual(self.client.get(f"/api/vols/{self.uuid}").json()["statut"], "ouvert")

    def test_fin_annoncant_moins_de_lots_que_recus(self):
        lots = lots_de(vol_synthetique())
        self.entete()
        for n, contenu in enumerate(lots[:3]):
            self.lot(n, contenu)
        self.assertEqual(self.fin(2).status_code, 409)

    def test_lot_hors_des_lots_annonces_apres_la_fin(self):
        lots = lots_de(vol_synthetique())
        self.entete()
        self.lot(0, lots[0])
        self.fin(1)
        self.assertEqual(self.lot(1, lots[1]).status_code, 409)

    def test_entete_different_d_un_vol_clos(self):
        lots = lots_de(vol_synthetique())
        self.entete()
        self.lot(0, lots[0])
        self.fin(1)
        self.assertEqual(self.entete(debut_utc=T0 + 1).status_code, 409)

    def test_entete_modifiable_tant_que_le_vol_est_ouvert(self):
        self.entete()
        reponse = self.entete(debut_utc=T0 + 1)
        self.assertEqual(reponse.json()["statut"], "mis_a_jour")


class TestIdentification(Base):
    """Deux enregistreurs lancés ensemble (doublons) et sessions sans mouvement (écrans de MSFS), 27/11/2026."""

    def test_doublon_refuse(self):
        self.assertEqual(self.entete().status_code, 200)
        autre = str(uuid.uuid4())
        reponse = self.client.put(f"/api/vols/{autre}", json={**entete(), "debut_utc": T0 + 4})
        self.assertEqual(reponse.status_code, 409)
        self.assertIn("doublon", reponse.json()["detail"])
        self.assertIn(self.uuid[:8], reponse.json()["detail"])
        self.assertEqual(self.client.get(f"/api/vols/{autre}").status_code, 404)

    def test_doublon_refuse_meme_si_le_premier_est_clos(self):
        self.deposer_vol(vol_synthetique())
        reponse = self.client.put(f"/api/vols/{uuid.uuid4()}", json={**entete(), "debut_utc": T0 + 3000})
        self.assertEqual(reponse.status_code, 409)

    def test_pas_un_doublon(self):
        self.assertEqual(self.entete().status_code, 200)
        avion_autre = {**entete()["avion"], "immatriculation": "G-BAFM"}
        cas = {"autre avion": {**entete(), "avion": avion_autre}, "plus de 5 s après": {**entete(), "debut_utc": T0 + 5001},
               "autre simulateur": {**entete(), "simulateur": "MSFS2020"}}
        for nom, corps in cas.items():
            with self.subTest(nom):
                self.assertEqual(self.client.put(f"/api/vols/{uuid.uuid4()}", json=corps).status_code, 200)

    def test_renvoi_du_meme_entete_n_est_pas_un_doublon(self):
        self.assertEqual(self.entete().status_code, 200)
        self.assertEqual(self.entete().status_code, 200)

    def test_session_sans_mouvement_ecartee(self):
        immobile = [echantillon(T0 + k * 1000) for k in range(56)]           # écran de chargement : 56 s à l'arrêt
        with self.assertLogs("cockpit", "INFO") as journal:
            reponse = self.deposer_vol(immobile)
        self.assertEqual(reponse, {"statut": "ecarte", "analyse": None})
        self.assertIn("écarté", "\n".join(journal.output))
        self.assertEqual(self.client.get(f"/api/vols/{self.uuid}").status_code, 404)
        self.assertEqual(self.client.get("/api/vols").json()["vols"], [])
        self.assertEqual(self.fin(1).status_code, 404, "une fin renvoyée ensuite : vol inconnu (l'enregistreur le range dans rejets)")

    def test_roulage_sans_decollage_garde(self):
        roulage = [echantillon(T0 + k * 1000, vs_sol=5.0, lat=46.0 + k * 0.00005) for k in range(60)]   # ≈ 330 m à 5 kt
        reponse = self.deposer_vol(roulage)
        self.assertEqual(reponse["statut"], "termine")
        self.assertEqual(self.client.get(f"/api/vols/{self.uuid}").status_code, 200)


class TestValidation(Base):
    def test_format_inconnu(self):
        self.assertEqual(self.entete(format=2).status_code, 422)

    def test_heure_invalide(self):
        self.assertEqual(self.entete(debut_utc="hier").status_code, 422)
        self.assertEqual(self.entete(debut_utc=123).status_code, 422)

    def test_avion_obligatoire(self):
        corps = entete()
        del corps["avion"]
        self.assertEqual(self.client.put(f"/api/vols/{self.uuid}", json=corps).status_code, 422)

    def test_echantillon_invalide(self):
        self.entete()
        for mauvais in ({"t": "x"}, {"t": T0, "lat": 120.0}, {"t": T0, "lng": -190.0}, {"t": T0, "vz": "vite"},
                        {"t": T0, "sol": 1}):
            reponse = self.lot(0, {"format": 1, "echantillons": [mauvais], "evenements": []})
            self.assertEqual(reponse.status_code, 422, mauvais)

    def test_trop_d_echantillons(self):
        self.entete()
        trop = [{"t": T0 + i} for i in range(601)]
        reponse = self.lot(0, {"format": 1, "echantillons": trop, "evenements": []})
        self.assertEqual(reponse.status_code, 422)
        self.assertIn("600", reponse.json()["detail"])

    def test_evenement_sans_type(self):
        self.entete()
        reponse = self.lot(0, {"format": 1, "echantillons": [], "evenements": [{"t": T0}]})
        self.assertEqual(reponse.status_code, 422)

    def test_un_type_d_evenement_inconnu_est_garde_sans_echec(self):
        self.entete()
        contenu = {"format": 1, "echantillons": [], "evenements": [{"t": T0, "type": "roues_rentrees"}]}
        self.assertEqual(self.lot(0, contenu).status_code, 200)

    def test_cles_en_plus_tolerees_mais_pas_enregistrees(self):
        """Un enregistreur 0.1 envoie encore vitesses air, assiette, vent, moteurs… : accepté, seuls les champs utiles sont gardés, et un
        renvoi est reconnu qu'il soit complet ou déjà réduit."""
        self.entete()
        e = vol_synthetique()[0]
        complet = {**e, "ias": 0.0, "tas": 0.0, "cap": 270.0, "tangage": 1.0, "roulis": 0.0, "vent_dir": 270.0, "vent_vit": 2.0, "carburant": 70.0,
                   "masse": 790.0, "moteurs": [{"marche": True, "regime": 900.0}], "taux_sim": 1.0, "champ_du_futur": 42}
        toucher = {"t": T0, "type": "toucher", "vz_toucher": 51.0}
        arret = {"t": T0, "type": "sim_stop"}
        self.assertEqual(self.lot(0, {"format": 1, "echantillons": [complet], "evenements": [toucher, arret], "extra": 1}).json(), {"statut": "recu"})
        self.assertEqual(self.lot(0, {"format": 1, "echantillons": [e], "evenements": [arret]}).json(), {"statut": "deja_recu"})
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            vol_id = stockage.identifiant(connexion, self.uuid)
            self.assertEqual(stockage.echantillons_evenements(connexion, vol_id), ([e], [arret]))
        finally:
            connexion.close()

    def test_nombre_de_moteurs_ignore(self):
        self.assertEqual(self.entete(avion={**entete()["avion"], "nb_moteurs": 2}).json(), {"statut": "cree"})
        self.assertEqual(self.entete().json(), {"statut": "inchange"})

    def test_fin_invalide(self):
        self.assertEqual(self.client.post(f"/api/vols/{self.uuid}/fin", json={"lots": -1, "fin_utc": T0}).status_code, 422)
        self.assertEqual(self.client.post(f"/api/vols/{self.uuid}/fin", json={"lots": 1}).status_code, 422)

    def test_identifiant_mal_forme(self):
        self.assertEqual(self.client.put("/api/vols/pas-un-uuid", json=entete()).status_code, 422)
        self.assertEqual(self.client.get("/api/vols/pas-un-uuid").status_code, 422)

    def test_numero_de_lot_negatif(self):
        self.entete()
        self.assertEqual(self.lot(-1, {"format": 1, "echantillons": [], "evenements": []}).status_code, 422)

    def test_json_illisible(self):
        reponse = self.client.put(f"/api/vols/{self.uuid}", content=b"{pas du json",
                                  headers={"Content-Type": "application/json"})
        self.assertEqual(reponse.status_code, 422)


class TestGarde(Base):
    def test_corps_trop_gros(self):
        reponse = self.client.put(f"/api/vols/{self.uuid}", content=b"x" * (3 * 1024 * 1024),
                                  headers={"Content-Type": "application/json"})
        self.assertEqual(reponse.status_code, 413)

    def test_ecriture_venue_d_un_autre_site_refusee(self):
        reponse = self.client.put(f"/api/vols/{self.uuid}", json=entete(), headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(reponse.status_code, 403)
        self.assertEqual(self.client.get("/api/vols", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 200)

    def test_l_enregistreur_sans_en_tete_navigateur_est_accepte(self):
        self.assertEqual(self.entete().status_code, 200)

    def test_etiquette_de_cache_de_la_liste(self):
        premiere = self.client.get("/api/vols")
        etiquette = premiere.headers["etag"]
        self.assertEqual(self.client.get("/api/vols", headers={"If-None-Match": etiquette}).status_code, 304)
        self.entete()
        self.assertEqual(self.client.get("/api/vols", headers={"If-None-Match": etiquette}).status_code, 200)

    def test_limite_de_la_liste(self):
        self.assertEqual(self.client.get("/api/vols?limite=0").status_code, 400)
        self.assertEqual(self.client.get("/api/vols?limite=5001").status_code, 400)


class TestSuppression(Base):
    def test_suppression_et_lots_associes(self):
        self.deposer_vol(vol_synthetique())
        self.assertEqual(self.client.delete(f"/api/vols/{self.uuid}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/vols/{self.uuid}").status_code, 404)
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            self.assertEqual(connexion.execute("SELECT COUNT(*) FROM lots").fetchone()[0], 0)
            self.assertEqual(connexion.execute("SELECT COUNT(*) FROM analyses").fetchone()[0], 0)
        finally:
            connexion.close()

    def test_vol_inconnu(self):
        self.assertEqual(self.client.delete(f"/api/vols/{self.uuid}").status_code, 404)


class TestAnalyseEnEchec(Base):
    def test_un_bug_d_analyse_n_empeche_pas_la_cloture(self):
        with mock.patch.object(analyse, "analyser_complet", side_effect=RuntimeError("bug simulé")):
            reponse = self.deposer_vol(vol_synthetique())
        self.assertEqual(reponse, {"statut": "termine", "analyse": "erreur"})
        vol = self.client.get(f"/api/vols/{self.uuid}").json()
        self.assertEqual(vol["statut"], "termine")
        self.assertIn("bug simulé", vol["analyse"]["erreur"])
        self.assertIsNone(vol["analyse"]["resultat"])
        self.assertEqual(self.client.get("/api/vols").json()["vols"][0]["analyse"], "erreur")

    def test_l_analyse_en_erreur_est_retentee(self):
        with mock.patch.object(analyse, "analyser_complet", side_effect=RuntimeError("bug simulé")):
            self.deposer_vol(vol_synthetique())
        connexion = stockage.ouvrir(configuration.BASE)
        try:
            self.assertEqual(traitement.reanalyser(connexion), (1, 0))       # code corrigé : reprise sans option
        finally:
            connexion.close()
        self.assertEqual(self.client.get("/api/vols").json()["vols"][0]["analyse"], "ok")


class TestTraitement(Base):
    def _connexion(self):
        return stockage.ouvrir(configuration.BASE)

    def test_vol_ouvert_sans_activite_clos_en_interrompu(self):
        self.entete()
        lots = lots_de(vol_synthetique())
        self.lot(0, lots[0])
        connexion = self._connexion()
        try:
            self.assertEqual(traitement.cloturer_inactifs(connexion, 30 * 60_000), 0)                 # trop récent
            futur = stockage.maintenant_ms() + 31 * 60_000
            self.assertEqual(traitement.cloturer_inactifs(connexion, 30 * 60_000, maintenant=futur), 1)
        finally:
            connexion.close()
        vol = self.client.get(f"/api/vols/{self.uuid}").json()
        self.assertEqual((vol["statut"], vol["cause_fin"]), ("interrompu", "inactif"))
        self.assertEqual(vol["fin_utc"], lots[0]["echantillons"][-1]["t"])
        self.assertIsNotNone(vol["analyse"]["resultat"])

    def test_l_enregistreur_qui_reprend_apres_une_cloture_pour_inactivite(self):
        self.entete()
        lots = lots_de(vol_synthetique())
        self.lot(0, lots[0])
        connexion = self._connexion()
        try:
            traitement.cloturer_inactifs(connexion, 1, maintenant=stockage.maintenant_ms() + 60_000)
        finally:
            connexion.close()
        for numero in range(1, len(lots)):
            self.assertEqual(self.lot(numero, lots[numero]).status_code, 200)
        self.assertEqual(self.fin(len(lots)).json(), {"statut": "termine", "analyse": "ok"})
        self.assertEqual(self.client.get(f"/api/vols/{self.uuid}").json()["statut"], "termine")

    def test_une_version_d_analyse_plus_ancienne_est_recalculee(self):
        self.deposer_vol(vol_synthetique())
        connexion = self._connexion()
        try:
            connexion.execute("UPDATE analyses SET version = 0")
            connexion.commit()
            self.assertEqual(traitement.reanalyser(connexion), (1, 0))
            self.assertEqual(connexion.execute("SELECT version FROM analyses").fetchone()[0], analyse.VERSION_ANALYSE)
            self.assertEqual(traitement.reanalyser(connexion), (0, 0))                                # à jour : rien à faire
        finally:
            connexion.close()


if __name__ == "__main__":
    unittest.main()
