import json
import tempfile
import unittest

from aides import EN_VOL, Segment, echantillons, evenements, executer, fin
from outils.faux_simulateur import vol_court


def croisiere(duree, **plus):
    return Segment(duree, {**EN_VOL, **plus})


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def jouer(self, scenarios, **reglages):
        tampon, enregistreur, horloge = executer(scenarios, self.dossier, **reglages)
        return tampon, tampon.vols(), enregistreur


class TestVolComplet(Base):
    def test_un_vol_un_dossier_des_lots_et_une_fin(self):
        tampon, vols, _ = self.jouer([vol_court()])
        self.assertEqual(len(vols), 1)
        vol = vols[0]
        resume = fin(tampon, vol)
        self.assertEqual(resume["cause"], "deconnexion")
        lots = sorted(p.name for p in vol.dossier.iterdir() if p.name.startswith("lot-"))
        self.assertEqual(resume["lots"], len(lots))
        self.assertEqual(lots, [f"lot-{n:06d}.json" for n in range(len(lots))])   # numéros consécutifs depuis 0

    def test_en_tete(self):
        tampon, vols, _ = self.jouer([vol_court()])
        entete = tampon.lire_json(vols[0].dossier / "en-tete.json")
        self.assertEqual(entete["format"], 1)
        self.assertEqual(entete["simulateur"], "MSFS2024")
        self.assertEqual(entete["avion"]["immatriculation"], "F-BOFN")
        self.assertEqual(entete["avion"]["titre"], "C172SP G1000 Cargo")
        self.assertIsNone(entete["avion"]["compagnie"])

    def test_horodatage_croissant_et_lots_dans_les_limites(self):
        tampon, vols, _ = self.jouer([vol_court()], lot_max_echantillons=100)
        echs = echantillons(tampon, vols[0])
        temps = [e["t"] for e in echs]
        self.assertEqual(temps, sorted(temps))
        self.assertEqual(len(set(temps)), len(temps))
        for p in vols[0].dossier.glob("lot-*.json"):
            self.assertLessEqual(len(tampon.lire_json(p)["echantillons"]), 100)

    def test_cadence_lente_en_croisiere_rapide_aux_phases_critiques(self):
        tampon, vols, _ = self.jouer([vol_court()])
        echs = echantillons(tampon, vols[0])
        croisiere_ = [e for e in echs if e["alt_sol"] == 600.0]
        self.assertTrue(18 <= len(croisiere_) <= 22, len(croisiere_))        # 20 s à ≈ 1 Hz
        rapides = [e for e in echs if e["t"] > 0 and e["alt_sol"] < 100.0 and e["sol"] is False]
        self.assertGreater(len(rapides), 60)                                 # montée et descente sous 100 ft
        ecarts = [(b["t"] - a["t"]) for a, b in zip(echs, echs[1:])]
        self.assertLess(min(ecarts), 40)                                     # lectures à ≈ 27 ms
        self.assertLessEqual(max(ecarts), 1100)                              # jamais plus d'une seconde de trou

    def test_transitions_de_sol(self):
        tampon, vols, _ = self.jouer([vol_court()])
        sols = [e["sol"] for e in echantillons(tampon, vols[0])]
        transitions = sum(1 for a, b in zip(sols, sols[1:]) if a != b)
        self.assertEqual(transitions, 2)                                     # décollage, atterrissage

    def test_chaque_echantillon_est_complet(self):
        tampon, vols, _ = self.jouer([vol_court()])
        for e in echantillons(tampon, vols[0]):
            self.assertIsNotNone(e["lat"])
            self.assertIn(e["pause"], (True, False))
            self.assertEqual(set(e), {"t", "lat", "lng", "alt_mer", "alt_sol", "vs_sol", "vz", "g", "sol", "pause"})
            json.dumps(e, allow_nan=False)


class TestLimitesDeLots(Base):
    def test_lot_coupe_par_la_duree(self):
        tampon, vols, _ = self.jouer([[croisiere(100.0)]], lot_duree_s=30.0)
        lots = sorted(vols[0].dossier.glob("lot-*.json"))
        self.assertTrue(3 <= len(lots) <= 4, len(lots))                      # ≈ 30 échantillons par lot
        tailles = [len(tampon.lire_json(p)["echantillons"]) for p in lots[:-1]]
        for taille in tailles:
            self.assertTrue(28 <= taille <= 32, taille)

    def test_lot_coupe_par_le_nombre(self):
        tampon, vols, _ = self.jouer([[croisiere(100.0)]], lot_duree_s=300.0, lot_max_echantillons=40)
        tailles = [len(tampon.lire_json(p)["echantillons"]) for p in sorted(vols[0].dossier.glob("lot-*.json"))]
        self.assertTrue(all(t <= 40 for t in tailles))
        self.assertEqual(tailles[0], 40)


class TestFinsDeVol(Base):
    def test_sim_stop_ferme_le_vol_et_sim_start_en_ouvre_un_autre(self):
        scenario = [croisiere(10.0),
                    Segment(8.0, EN_VOL, pause=True, evenements=("sim_stop",)),
                    Segment(10.0, EN_VOL, evenements=("sim_start",))]
        tampon, vols, _ = self.jouer([scenario])
        self.assertEqual(len(vols), 2)
        premier, second = vols
        self.assertEqual(fin(tampon, premier)["cause"], "sim_stop")
        self.assertIn("sim_stop", [e["type"] for e in evenements(tampon, premier)])
        self.assertEqual(fin(tampon, second)["cause"], "deconnexion")
        self.assertIn("sim_start", [e["type"] for e in evenements(tampon, second)])
        # rien n'a été enregistré pendant la pause qui suit le SimStop
        pause = [e for e in echantillons(tampon, premier) + echantillons(tampon, second) if e["pause"]]
        self.assertEqual(pause, [])

    def test_aucun_vol_ne_demarre_en_pause(self):
        scenario = [Segment(10.0, EN_VOL, pause=True), croisiere(10.0)]
        tampon, vols, _ = self.jouer([scenario])
        self.assertEqual(len(vols), 1)
        premier = echantillons(tampon, vols[0])[0]
        self.assertFalse(premier["pause"])
        self.assertGreaterEqual(premier["t"] - 1_795_000_000_000, 9_900)

    def test_sim_stop_sans_sim_start_filet_apres_trente_secondes(self):
        scenario = [croisiere(10.0), Segment(60.0, EN_VOL, evenements=("sim_stop",))]
        tampon, vols, _ = self.jouer([scenario])
        self.assertEqual(len(vols), 2)
        arret = fin(tampon, vols[0])["fin_utc"]
        reprise = echantillons(tampon, vols[1])[0]["t"]
        self.assertTrue(29_000 <= reprise - arret <= 33_000, reprise - arret)

    def test_pause_longue_ferme_le_vol_puis_la_reprise_en_ouvre_un_autre(self):
        scenario = [croisiere(10.0), Segment(40.0, EN_VOL, pause=True), croisiere(10.0)]
        tampon, vols, _ = self.jouer([scenario], pause_max_s=20.0)
        self.assertEqual(len(vols), 2)
        self.assertEqual(fin(tampon, vols[0])["cause"], "pause_longue")
        self.assertFalse(echantillons(tampon, vols[1])[0]["pause"])
        # les secondes de pause du premier vol sont bien marquées
        marquees = [e for e in echantillons(tampon, vols[0]) if e["pause"]]
        self.assertTrue(15 <= len(marquees) <= 22, len(marquees))

    def test_pause_courte_ne_ferme_pas_le_vol(self):
        scenario = [croisiere(10.0), Segment(5.0, EN_VOL, pause=True), croisiere(10.0)]
        tampon, vols, _ = self.jouer([scenario], pause_max_s=20.0)
        self.assertEqual(len(vols), 1)

    def test_changement_d_avion(self):
        scenario = [croisiere(10.0), croisiere(10.0, titre=b"Piper PA-28", immatriculation=b"F-GXYZ")]
        tampon, vols, _ = self.jouer([scenario])
        self.assertEqual(len(vols), 2)
        self.assertEqual(fin(tampon, vols[0])["cause"], "avion")
        self.assertEqual(tampon.lire_json(vols[0].dossier / "en-tete.json")["avion"]["titre"], "C172SP G1000 Cargo")
        self.assertEqual(tampon.lire_json(vols[1].dossier / "en-tete.json")["avion"]["titre"], "Piper PA-28")

    def test_une_lecture_isolee_d_avion_different_ne_coupe_pas_et_n_entre_dans_aucun_vol(self):
        scenario = [croisiere(5.0), Segment(0.5, {**EN_VOL, "titre": b"Piper PA-28"}), croisiere(5.0)]
        tampon, vols, _ = self.jouer([scenario])
        self.assertEqual(len(vols), 1)

    def test_titre_momentanement_absent_ne_coupe_pas(self):
        scenario = [croisiere(5.0), Segment(2.0, {**EN_VOL, "titre": b""}), croisiere(5.0)]
        tampon, vols, _ = self.jouer([scenario])
        self.assertEqual(len(vols), 1)


class TestConnexion(Base):
    def test_simulateur_absent_puis_present(self):
        # la première connexion échoue (MSFS pas lancé), puis un scénario normal : un vol est enregistré
        tampon, vols, enregistreur = self.jouer([None, None, [croisiere(10.0)]])
        self.assertEqual(len(vols), 1)
        # deux tentatives ratées espacées de reconnexion_s (5 s) avant la connexion
        self.assertGreaterEqual(echantillons(tampon, vols[0])[0]["t"] - 1_795_000_000_000, 9_900)

    def test_simulateur_muet_donne_une_perte_de_connexion_et_une_reconnexion(self):
        premier = [croisiere(5.0), Segment(15.0, EN_VOL, sans_reponse=True)]
        tampon, vols, _ = self.jouer([premier, [croisiere(5.0)]])
        self.assertEqual(len(vols), 2)
        self.assertEqual(fin(tampon, vols[0])["cause"], "deconnexion")

    def test_perte_de_connexion_ferme_le_vol_avec_ce_qui_a_ete_lu(self):
        tampon, vols, _ = self.jouer([[croisiere(12.0)]])
        self.assertEqual(len(vols), 1)
        self.assertGreaterEqual(len(echantillons(tampon, vols[0])), 10)


class TestDebutDeVol(Base):
    def test_donnees_invalides_au_demarrage_pas_de_vol(self):
        scenario = [Segment(5.0, {"lat": 0.0, "lng": 0.0}), croisiere(5.0)]
        tampon, vols, _ = self.jouer([scenario])
        self.assertEqual(len(vols), 1)
        self.assertGreaterEqual(echantillons(tampon, vols[0])[0]["t"] - 1_795_000_000_000, 4_900)

    def test_aucune_lecture_valide_aucun_vol_et_rien_sur_le_disque(self):
        tampon, vols, enregistreur = self.jouer([[Segment(8.0, {"lat": 0.0, "lng": 0.0})]])
        self.assertEqual(vols, [])
        self.assertEqual(enregistreur.vols_ecrits, 0)


if __name__ == "__main__":
    unittest.main()
