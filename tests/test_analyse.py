"""Analyse d'un vol : vols synthétiques aux résultats connus, cas limites, puis vols réels de MSFS 2024."""

import dataclasses
import unittest

from aides import Constructeur, F18_VOL, T0, echantillon, sessions_f18, vol_reel, vol_synthetique

import analyse
import reception

CONTACT = T0 + 480_000          # premier échantillon au sol du vol synthétique
DECOLLAGE = T0 + 18_000


def phases_de(resultat):
    return [p["phase"] for p in resultat["phases"]]


class TestVolSynthetique(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = analyse.analyser(vol_synthetique(vz_contact=-120.0))

    def test_un_decollage_a_la_bonne_heure(self):
        self.assertEqual(len(self.r["decollages"]), 1)
        self.assertEqual(self.r["decollages"][0]["t"], DECOLLAGE)

    def test_debut_de_course_et_route_de_decollage(self):
        d = self.r["decollages"][0]
        self.assertEqual(d["t_debut_course"], T0 + 10_000 + 2_500)              # 20 kt atteints à 2,5 s
        self.assertEqual(d["route"], 0.0)                                       # le vol synthétique va plein nord

    def test_un_seul_atterrissage_au_premier_contact(self):
        self.assertEqual(len(self.r["atterrissages"]), 1)
        a = self.r["atterrissages"][0]
        self.assertEqual(a["t"], CONTACT)
        self.assertEqual(a["type"], "atterrissage")
        self.assertEqual(a["vz_contact"], -120.0)
        self.assertEqual(a["rebonds"], 1)
        self.assertFalse(a["violent"])
        self.assertFalse(a["crash"])

    def test_mesures_annexes_aux_instants_regles(self):
        a = self.r["atterrissages"][0]
        self.assertAlmostEqual(a["g"], 1.06, places=2)       # moyenne de (0,97 ; 1,1 ; 1,1) sur [−150 ; +100] ms
        self.assertEqual(a["vs_sol"], 60.0)
        self.assertEqual(a["route"], 0.0)

    def test_mesures_abandonnees_absentes_des_contacts_et_du_resume(self):
        for x in (*self.r["decollages"], *self.r["atterrissages"], self.r["resume"]):
            self.assertEqual({"cap", "tas", "tas_max_kt", "tangage", "roulis", "vent_dir", "vent_vit", "carburant", "carburant_debut_kg", "masse",
                              "vz_toucher_sim"} & set(x), set())

    def test_phases_dans_l_ordre(self):
        self.assertEqual(phases_de(self.r), ["parking", "decollage", "montee", "croisiere", "descente", "approche",
                                             "atterrissage", "arrivee"])

    def test_phases_contigues_et_bornees(self):
        phases = self.r["phases"]
        for p in phases:
            self.assertLessEqual(p["debut"], p["fin"])
        for a, b in zip(phases, phases[1:]):
            self.assertLessEqual(a["fin"], b["debut"])
        self.assertGreaterEqual(phases[0]["debut"], T0)

    def test_duree_de_vol_du_decollage_au_contact(self):
        self.assertAlmostEqual(self.r["resume"]["duree_vol_s"], 462.0, delta=0.5)

    def test_distance_proche_de_l_integrale_des_vitesses(self):
        # course 0→64 kt sur 8 s, montée 250 s à 70 kt, croisière 60 s à 90, descente 150 s à 70, approche 2 s à 60
        # puis roulage décélérant : intégrale ≈ 250×70 + 60×90 + 150×70 + 8×32 + … ≈ 33 500 kt·s
        attendu = (8 * 32 + 250 * 70 + 60 * 90 + 150 * 70 + 2 * 60 + 15 * 29) * 0.514444 / 1852
        self.assertAlmostEqual(self.r["resume"]["distance_nm"], attendu, delta=attendu * 0.05)

    def test_ni_pause_ni_saut(self):
        self.assertEqual(self.r["pauses"], [])
        self.assertEqual(self.r["sauts"], [])
        self.assertEqual(self.r["resume"]["duree_pause_s"], 0.0)

    def test_comptes_du_resume(self):
        self.assertEqual(self.r["resume"]["nb_decollages"], 1)
        self.assertEqual(self.r["resume"]["nb_atterrissages"], 1)
        self.assertEqual(self.r["resume"]["alt_sol_max_ft"], 3000.0)

    def test_resultat_serialisable_en_json(self):
        import json
        json.dumps(self.r, allow_nan=False)

    def test_tout_se_recalcule_a_l_identique(self):
        self.assertEqual(analyse.analyser(vol_synthetique(vz_contact=-120.0)), self.r)


class TestReglages(unittest.TestCase):
    def test_g_au_contact(self):
        r = analyse.analyser(vol_synthetique(), p=dataclasses.replace(analyse.DEFAUT, atterrissage_g="contact"))
        self.assertEqual(r["atterrissages"][0]["g"], 1.1)

    def test_g_dernier_echantillon_avant_le_contact(self):
        r = analyse.analyser(vol_synthetique(), p=dataclasses.replace(analyse.DEFAUT, atterrissage_g="avant"))
        self.assertEqual(r["atterrissages"][0]["g"], 0.97)

    def test_g_fenetre_de_moyenne_reglable(self):
        p = dataclasses.replace(analyse.DEFAUT, g_fenetre_avant_ms=0, g_fenetre_apres_ms=0)
        self.assertEqual(analyse.analyser(vol_synthetique(), p=p)["atterrissages"][0]["g"], 1.1)

    def test_les_parametres_sont_dans_le_resultat(self):
        self.assertEqual(analyse.analyser(vol_synthetique())["parametres"]["g_fenetre_avant_ms"], 150)


class TestCasLimites(unittest.TestCase):
    def test_vol_commence_en_l_air_pas_de_decollage(self):
        r = analyse.analyser(vol_synthetique(avec_decollage=False))
        self.assertEqual(r["decollages"], [])
        self.assertEqual(len(r["atterrissages"]), 1)

    def test_vol_sans_atterrissage(self):
        c = Constructeur()
        c.segment(10, 1000, sol=True)
        c.segment(8, 100, sol=True, vs_sol=lambda l: 8.0 * l)
        c.segment(60, 1000, sol=False, alt_sol=lambda l: 4.0 + 5.0 * l, vs_sol=70.0, vz=500.0)
        r = analyse.analyser(c.echantillons)
        self.assertEqual(len(r["decollages"]), 1)
        self.assertEqual(r["atterrissages"], [])

    def test_course_trop_courte_n_est_pas_un_decollage(self):
        c = Constructeur()
        c.segment(1, 100, sol=True)                  # 1 s au sol seulement
        c.segment(60, 1000, sol=False, alt_sol=500.0, vs_sol=70.0)
        self.assertEqual(analyse.analyser(c.echantillons)["decollages"], [])

    def test_petit_saut_en_l_air_n_est_pas_un_vol(self):
        c = Constructeur()
        c.segment(10, 1000, sol=True)
        c.segment(3, 100, sol=False, alt_sol=8.0, vs_sol=40.0)     # 3 s en l'air : moins de air_min_s
        c.segment(10, 1000, sol=True)
        r = analyse.analyser(c.echantillons)
        self.assertEqual((r["decollages"], r["atterrissages"]), ([], []))

    def test_rebond_dur_puis_vol_long_n_est_pas_un_atterrissage(self):
        # vol, contact violent de 0,2 s, nouveau vol de 40 s, atterrissage : le premier contact est un « rebond »
        c = Constructeur()
        c.segment(20, 1000, sol=False, alt_sol=300.0, vs_sol=120.0, vz=-100.0)
        c.segment(0.2, 100, sol=True, alt_sol=4.0, vs_sol=120.0, vz=-3500.0, g=4.0)
        c.segment(40, 1000, sol=False, alt_sol=200.0, vs_sol=100.0, vz=0.0)
        c.segment(0.1, 100, sol=True, alt_sol=4.0, vs_sol=60.0, vz=-150.0)
        c.segment(20, 1000, sol=True, vs_sol=20.0)
        r = analyse.analyser(c.echantillons)
        self.assertEqual([a["type"] for a in r["atterrissages"]], ["rebond", "atterrissage"])
        self.assertTrue(r["atterrissages"][0]["violent"])
        self.assertEqual(r["decollages"], [])                       # pas de décollage fantôme 0,2 s après
        self.assertEqual(r["resume"]["nb_atterrissages"], 1)

    def test_touch_and_go_puis_atterrissage(self):
        c = Constructeur()
        c.segment(30, 1000, sol=False, alt_sol=500.0, vs_sol=70.0, vz=-100.0)
        c.segment(8, 100, sol=True, alt_sol=4.0, vs_sol=60.0, vz=-100.0)          # contact puis course au sol
        c.segment(30, 1000, sol=False, alt_sol=lambda l: 4.0 + 8.0 * l, vs_sol=70.0, vz=500.0)
        c.segment(2, 100, sol=False, alt_sol=250.0, vs_sol=70.0, vz=-100.0)
        c.segment(10, 1000, sol=True, alt_sol=4.0, vs_sol=50.0, vz=-120.0)
        r = analyse.analyser(c.echantillons)
        self.assertEqual([a["type"] for a in r["atterrissages"]], ["touch_and_go", "atterrissage"])
        self.assertEqual(len(r["decollages"]), 1)
        self.assertEqual(r["resume"]["nb_atterrissages"], 2)

    def test_crash_avec_replacement_en_l_air(self):
        c = Constructeur()
        c.segment(20, 1000, sol=False, alt_sol=300.0, alt_mer=380.0, vs_sol=120.0, vz=-100.0)
        c.segment(0.2, 100, sol=True, alt_sol=4.0, alt_mer=84.0, vs_sol=120.0, vz=-4000.0, g=5.0)
        c.lat += 0.02                                               # replacé 2 km plus loin, 660 ft de haut
        c.segment(30, 1000, sol=False, alt_sol=lambda l: 660.0 - 21.0 * l, alt_mer=lambda l: 740.0 - 21.0 * l, vs_sol=60.0, vz=-1260.0)
        c.segment(0.1, 100, sol=True, alt_sol=4.0, vs_sol=50.0, vz=-100.0)
        c.segment(10, 1000, sol=True, vs_sol=10.0)
        r = analyse.analyser(c.echantillons)
        self.assertEqual(len(r["sauts"]), 1)
        premier = r["atterrissages"][0]
        self.assertTrue(premier["violent"] and premier["crash"])
        self.assertEqual(premier["type"], "rebond")
        self.assertEqual(r["decollages"], [])

    def test_battement_de_sol_a_l_envol_n_annule_pas_le_decollage(self):
        # la roue frotte à l'envol : 50 ms en l'air, 30 ms au sol, puis le vrai vol (Corvalis du 29/11/2026)
        c = Constructeur()
        c.segment(10, 1000, sol=True)
        c.segment(8, 100, sol=True, vs_sol=lambda l: 8.0 * l)
        envol = c.t
        c.segment(0.05, 10, sol=False, alt_sol=4.3, vs_sol=64.0)
        c.segment(0.03, 10, sol=True, alt_sol=4.4, vs_sol=64.0)
        c.segment(60, 1000, sol=False, alt_sol=lambda l: 5.0 + 8.0 * l, vs_sol=70.0, vz=500.0)
        r = analyse.analyser(c.echantillons)
        self.assertEqual(len(r["decollages"]), 1)
        self.assertEqual(r["decollages"][0]["t"], envol)                        # l'envol est le premier échantillon en l'air
        self.assertEqual(r["decollages"][0]["t_debut_course"], T0 + 10_000 + 2_500)

    def test_battement_long_avant_l_envol_reste_une_course_trop_courte(self):
        # 2 s en l'air (plus que `envol_battement_max_s`), 1 s au sol, puis le vol : pas de décollage
        c = Constructeur()
        c.segment(10, 1000, sol=True)
        c.segment(2, 100, sol=False, alt_sol=6.0, vs_sol=40.0)
        c.segment(1, 100, sol=True, vs_sol=40.0)
        c.segment(60, 1000, sol=False, alt_sol=lambda l: 5.0 + 8.0 * l, vs_sol=70.0, vz=500.0)
        self.assertEqual(analyse.analyser(c.echantillons)["decollages"], [])

    def test_arret_complet_puis_nouveau_decollage(self):
        # atterrissage, arrêt de 5 min sur la piste, nouvelle course : la course part de l'arrêt, pas du roulage
        # d'atterrissage (avant le 29/11/2026, début de course = contact, cap = celui de l'atterrissage)
        c = Constructeur()
        c.segment(30, 1000, sol=False, alt_sol=500.0, vs_sol=70.0, vz=-100.0)
        c.segment(15, 1000, sol=True, vs_sol=lambda l: max(0.0, 60.0 - 5.0 * l))
        c.segment(300, 1000, sol=True, vs_sol=0.0)
        course = c.t
        c.segment(8, 100, sol=True, vs_sol=lambda l: 8.0 * l)
        c.segment(60, 1000, sol=False, alt_sol=lambda l: 5.0 + 8.0 * l, vs_sol=70.0, vz=500.0)
        r = analyse.analyser(c.echantillons)
        self.assertEqual([a["type"] for a in r["atterrissages"]], ["atterrissage"])
        self.assertEqual(len(r["decollages"]), 1)
        d = r["decollages"][0]
        self.assertEqual(d["t_debut_course"], course + 2_500)
        phases = [(p["phase"], p["fin"] - p["debut"]) for p in r["phases"]]
        self.assertLess(dict(phases)["decollage"], 30_000)                    # course puis montée à 50 ft ; 300 s et plus avant

    def test_aucun_echantillon_ou_un_seul(self):
        for echantillons in ([], [echantillon(T0)]):
            r = analyse.analyser(echantillons)
            self.assertTrue(r["vide"])
            self.assertEqual((r["decollages"], r["atterrissages"], r["phases"]), ([], [], []))

    def test_echantillons_desordonnes_et_doublons(self):
        vol = vol_synthetique()
        melange = list(reversed(vol)) + vol[:50]
        self.assertEqual(analyse.analyser(melange)["decollages"], analyse.analyser(vol)["decollages"])

    def test_champs_manquants_ne_plantent_pas(self):
        vol = [{"t": e["t"], "lat": e["lat"], "lng": e["lng"], "sol": e["sol"]} for e in vol_synthetique()]
        r = analyse.analyser(vol)
        self.assertFalse(r["vide"])


class TestPauses(unittest.TestCase):
    def test_pause_du_drapeau(self):
        c = Constructeur()
        c.segment(30, 1000, sol=False, alt_sol=500.0, vs_sol=80.0)
        c.segment(20, 1000, sol=False, alt_sol=500.0, vs_sol=80.0, pause=True)
        c.segment(30, 1000, sol=False, alt_sol=500.0, vs_sol=80.0)
        r = analyse.analyser(c.echantillons)
        self.assertEqual([(p["debut"], p["fin"], p["origine"]) for p in r["pauses"]],
                         [(T0 + 30_000, T0 + 50_000, "drapeau")])
        self.assertAlmostEqual(r["resume"]["duree_pause_s"], 20.0, delta=0.1)
        self.assertAlmostEqual(r["resume"]["duree_active_s"], 60.0, delta=1.1)

    def test_pause_figee_sans_drapeau(self):
        # enregistreur lancé dans un simulateur déjà en pause : le drapeau reste faux, les mesures sont identiques
        c = Constructeur()
        c.segment(30, 1000, sol=False, alt_sol=lambda l: 500.0 + l, alt_mer=lambda l: 580.0 + l, vs_sol=80.0)
        gele = dict(alt_sol=530.0, alt_mer=610.0, vs_sol=80.0, vz=100.0)
        lat = c.lat
        for i in range(15):                                         # 15 s identiques, position comprise
            c.echantillons.append(echantillon(c.t, lat=lat, sol=False, **gele))
            c.t += 1000
        c.segment(10, 1000, sol=False, alt_sol=530.0, alt_mer=610.0, vs_sol=80.0, vz=100.0)
        r = analyse.analyser(c.echantillons)
        origines = [p["origine"] for p in r["pauses"]]
        self.assertEqual(origines, ["fige"])
        self.assertAlmostEqual(r["resume"]["duree_pause_s"], 15.0, delta=1.0)

    def test_avion_au_parking_immobile_n_est_pas_fige(self):
        c = Constructeur()
        c.segment(60, 1000, sol=True)                               # tout est identique, mais l'avion n'a pas à bouger
        self.assertEqual(analyse.analyser(c.echantillons)["pauses"], [])

    def test_pause_a_la_fin_du_vol(self):
        c = Constructeur()
        c.segment(30, 1000, sol=False, alt_sol=500.0, vs_sol=80.0)
        c.segment(10, 1000, sol=False, alt_sol=500.0, vs_sol=80.0, pause=True)
        r = analyse.analyser(c.echantillons)
        self.assertEqual(len(r["pauses"]), 1)
        self.assertFalse(r["vide"])

    def test_un_contact_pendant_une_pause_est_ignore(self):
        c = Constructeur()
        c.segment(20, 1000, sol=False, alt_sol=300.0, vs_sol=70.0, vz=-100.0)
        c.segment(10, 1000, sol=True, alt_sol=4.0, vs_sol=0.0, pause=True)   # chargement figé, sol vrai
        c.segment(30, 1000, sol=False, alt_sol=300.0, vs_sol=70.0)
        r = analyse.analyser(c.echantillons)
        self.assertEqual(r["atterrissages"], [])


# Références relevées sur FsHub (décollage et atterrissage) et sur le journal de LRM (g). Ce sont des entiers arrondis :
# l'arrondi de la valeur analysée doit les retrouver, sauf indication contraire (écart toléré en unités).
REFERENCES = {
    "toulouse": {   # Cessna 172, Toulouse-Blagnac, 22/11 23:07 et 23:09Z
        "dec": {"cap": 322}, "att": {"vz": -51, "g": 0.97, "cap": 144}},
    "ile_de_re": {  # Cessna 172, La Rochelle-Île de Ré, 22/11 23:48 et 23:50Z
        "dec": {"cap": 272}, "att": {"vz": -258, "g": 1.19, "cap": 92}},
    "lyon_corbas": {  # Edgley Optica, Lyon-Corbas, 22/11 23:58Z et 23:59:45Z
        "dec": {"cap": 180}, "att": {"vz": -268, "g": 1.05, "cap": 49}},
}
# Écarts tolérés (en unités de la référence) pour ce qui n'est pas retrouvé à l'arrondi près
# (cap FsHub contre route lue sur la trace : l'avion peut se poser un peu de travers)
TOLERANCES = {"dec": {"cap": 1.5}, "att": {"vz": 1.5, "g": 0.03, "cap": 1.5}}


class TestReferencesFsHubLrm(unittest.TestCase):
    """Les trois vols de référence (deux avions, trois aéroports) restent retrouvés. La fenêtre du g (D11) est réglée sur ces
    trois vols : ce test empêche une régression, il ne valide pas les règles sur un quatrième vol."""

    def _comparer(self, nom_vol, moment, mesures, references):
        for cle, ref in references.items():
            valeur = mesures[{"vz": "vz_contact", "cap": "route"}.get(cle, cle)]
            self.assertAlmostEqual(valeur, ref, delta=TOLERANCES[moment][cle], msg=f"{nom_vol} {moment} {cle} : {valeur} contre {ref}")

    def test_trois_vols_de_reference(self):
        for nom, attendu in REFERENCES.items():
            with self.subTest(vol=nom):
                _, echantillons, _, _, _ = vol_reel(nom)
                r = analyse.analyser(echantillons)
                self.assertEqual((r["resume"]["nb_decollages"], r["resume"]["nb_atterrissages"]), (1, 1))
                decollage, atterrissage = r["decollages"][0], r["atterrissages"][0]
                self.assertEqual(atterrissage["type"], "atterrissage")
                self._comparer(nom, "dec", decollage, attendu["dec"])
                self._comparer(nom, "att", atterrissage, attendu["att"])


class TestImmobilite(unittest.TestCase):
    """Une session est un vol si l'avion a réellement bougé (positions) : au moins 50 m et 10 s de mouvement, téléportations exclues."""

    @staticmethod
    def avance(secondes, metres_par_s, vs_sol=None):
        return [echantillon(T0 + k * 1000, lat=46.0 + k * metres_par_s / 111_195, vs_sol=metres_par_s / 0.514444 if vs_sol is None else vs_sol)
                for k in range(secondes + 1)]

    def test_cas(self):
        immobile = [echantillon(T0 + k * 1000) for k in range(30)]
        fige = [echantillon(T0 + k * 1000, vs_sol=474.0, sol=False, alt_sol=8000.0) for k in range(10)]
        cas = {
            "à l'arrêt": (immobile, True),
            "aucun échantillon": ([], True),
            "positions absentes": ([echantillon(T0, lat=None, lng=None)], True),
            "vitesse figée, position aussi (chargement en vol)": (fige, True),
            "vitesse figée puis téléporté de 1 700 m": (fige + [echantillon(T0 + 10_000, lat=46.0153, vs_sol=474.0, sol=False)], True),
            "téléporté de 1 700 m à l'arrêt": (immobile + [echantillon(T0 + 31_000, lat=46.0153)], True),
            "roulage de 12 s à 5 m/s": (self.avance(12, 5.0), False),
            "8 s à 240 m/s : trop bref": (self.avance(8, 240.0), True),
            "12 s à 240 m/s": (self.avance(12, 240.0), False),
            "poussé de 30 m en 15 s": (self.avance(15, 2.0), True),
            "vol synthétique": (vol_synthetique(), False),
        }
        for nom, (echantillons, attendu) in cas.items():
            with self.subTest(nom):
                self.assertIs(analyse.immobile(echantillons), attendu)

    def test_f18_un_seul_vrai_vol_parmi_les_cinq_sessions(self):
        self.assertEqual([analyse.immobile(echantillons) for _, echantillons, _, _, _ in sessions_f18()],
                         [k != F18_VOL for k in range(5)])


class TestVolsReels(unittest.TestCase):
    """Vols enregistrés par MSFS 2024 le 22-23/11/2026, comparés à FsHub et LRM. Les décalages ont
    été réglés sur le vol de Toulouse : l'accord avec FsHub n'est donc pas une validation indépendante."""

    def test_toulouse_decollage_et_atterrissage(self):
        _, echantillons, _, _, _ = vol_reel("toulouse")
        r = analyse.analyser(echantillons)
        self.assertEqual(r["resume"]["nb_decollages"], 1)
        self.assertEqual(r["resume"]["nb_atterrissages"], 1)
        d, a = r["decollages"][0], r["atterrissages"][0]
        self.assertAlmostEqual(d["route"], 322, delta=1.5)       # FsHub : décollage 23:07Z, cap 322
        # FsHub = LRM : atterrissage −51 ft/min, cap 144, g 0,97
        self.assertEqual(a["type"], "atterrissage")
        self.assertAlmostEqual(a["vz_contact"], -51.0, delta=1.0)
        self.assertAlmostEqual(a["route"], 144, delta=1.5)
        self.assertAlmostEqual(a["g"], 0.97, delta=0.03)
        self.assertGreaterEqual(a["rebonds"], 3)                    # 9 bascules de `sol` en 1,2 s, un seul atterrissage

    def test_ile_de_re_est_retrouvee_par_les_memes_regles(self):
        """Second vol de référence (FsHub : décollage 23:48Z cap 272 ; atterrissage cap 092 ; LRM : −258 ft/min, g 1,19)."""
        _, echantillons, _, _, _ = vol_reel("ile_de_re")
        r = analyse.analyser(echantillons)
        self.assertEqual((r["resume"]["nb_decollages"], r["resume"]["nb_atterrissages"]), (1, 1))
        d, a = r["decollages"][0], r["atterrissages"][0]
        self.assertAlmostEqual(d["route"], 272, delta=1.0)
        self.assertAlmostEqual(a["vz_contact"], -258.0, delta=1.0)
        self.assertAlmostEqual(a["route"], 92, delta=1.0)
        self.assertAlmostEqual(a["g"], 1.19, delta=0.03)
        self.assertEqual(a["type"], "atterrissage")
        self.assertEqual([p["origine"] for p in r["pauses"]], ["drapeau"])     # la pause de fin de vol

    def test_ile_de_re_phases(self):
        _, echantillons, _, _, _ = vol_reel("ile_de_re")
        phases = phases_de(analyse.analyser(echantillons))
        self.assertEqual(phases[0], "parking")
        self.assertEqual(phases[-2:], ["atterrissage", "arrivee"])

    def test_toulouse_phases(self):
        _, echantillons, _, _, _ = vol_reel("toulouse")
        phases = phases_de(analyse.analyser(echantillons))
        self.assertEqual(phases[0], "parking")
        self.assertIn("decollage", phases)
        self.assertEqual(phases[-2:], ["atterrissage", "arrivee"])

    def test_escale_uzes_deux_etapes(self):
        """Corvalis du 29/11/2026, une seule session MSFS : LFNT → LFNU (arrêt complet de 5 min sur la piste) → LFMS.
        FsHub en fait deux vols (4971908 pour la seconde : décollage 22:12Z, atterrissage 22:24Z, −2 ft/min, cap 195,
        TAS 54). Avant la version 5 : décollage de LFNT perdu (battement de `sol` de 28 ms à l'envol), course du second
        décollage partie du roulage d'atterrissage à LFNU (344 s)."""
        _, echantillons, _, _, _ = vol_reel("escale_uzes")
        r = analyse.analyser(echantillons)
        self.assertEqual((r["resume"]["nb_decollages"], r["resume"]["nb_atterrissages"]), (2, 2))
        self.assertEqual([a["type"] for a in r["atterrissages"]], ["atterrissage", "atterrissage"])
        lfnt, lfnu = r["decollages"]
        self.assertEqual(lfnt["t"], 1_795_989_001_057)                         # 21:50:01.057, premier échantillon en l'air
        self.assertAlmostEqual(lfnt["route"], 300, delta=2.0)
        arrivee_lfnu = r["atterrissages"][0]
        self.assertGreater(lfnu["t_debut_course"], arrivee_lfnu["t_fin_roulage"] + 300_000)   # après l'arrêt de 5 min
        self.assertLess(lfnu["t"] - lfnu["t_debut_course"], 30_000)
        lfms = r["atterrissages"][1]
        self.assertAlmostEqual(lfms["vz_contact"], -2.0, delta=2.0)
        self.assertAlmostEqual(lfms["route"], 195, delta=4.0)                   # cap FsHub 195 ; avion en léger crabe
        for p in r["phases"]:
            if p["phase"] == "decollage":
                self.assertLess(p["fin"] - p["debut"], 60_000)

    def test_f18_commence_et_finit_en_l_air(self):
        """Vol lancé en l'air et quitté sans atterrir (15/12/2026) : ni décollage ni atterrissage, mais un vol complet."""
        r = analyse.analyser(sessions_f18()[F18_VOL][1])
        self.assertEqual((r["decollages"], r["atterrissages"]), ([], []))
        self.assertEqual((r["resume"]["debut_en_vol"], r["resume"]["fin_en_vol"]), (True, True))
        self.assertAlmostEqual(r["resume"]["distance_nm"], 29.5, delta=0.2)
        self.assertGreater(r["resume"]["duree_vol_s"], 270)

    def test_vol_ordinaire_ni_commence_ni_fini_en_l_air(self):
        resume = analyse.analyser(vol_reel("toulouse")[1])["resume"]
        self.assertEqual((resume["debut_en_vol"], resume["fin_en_vol"]), (False, False))

    def test_les_champs_retires_ne_changent_pas_l_analyse(self):
        """Échantillons complets d'un ancien enregistreur ou réduits par la réception : même résultat."""
        for nom in ("toulouse", "ile_de_re", "lyon_corbas", "rebond_violent", "escale_uzes"):
            with self.subTest(vol=nom):
                echantillons = vol_reel(nom)[1]
                reduits = reception.alleger({"format": 1, "echantillons": echantillons, "evenements": []})["echantillons"]
                self.assertLess(len(reduits[0]), len(echantillons[0]))
                self.assertEqual(analyse.analyser(reduits), analyse.analyser(echantillons))

    def test_rebond_violent_n_est_pas_un_decollage(self):
        _, echantillons, _, _, _ = vol_reel("rebond_violent")
        r = analyse.analyser(echantillons)
        self.assertEqual(r["decollages"], [])
        self.assertEqual([a["type"] for a in r["atterrissages"]], ["rebond", "atterrissage"])
        premier, second = r["atterrissages"]
        self.assertTrue(premier["violent"])
        self.assertLess(premier["vz_contact"], -6000)
        self.assertAlmostEqual(second["vz_contact"], -109.7, delta=0.2)
        self.assertEqual(r["resume"]["nb_atterrissages"], 1)

    def test_rebond_violent_pauses(self):
        _, echantillons, _, _, _ = vol_reel("rebond_violent")
        origines = [p["origine"] for p in analyse.analyser(echantillons)["pauses"]]
        self.assertIn("drapeau", origines)                          # la pause finale de l'utilisateur
        self.assertGreater(analyse.analyser(echantillons)["resume"]["duree_pause_s"], 20)

    def test_enregistreur_lance_dans_un_simulateur_en_pause(self):
        _, echantillons, _, _, _ = vol_reel("debut_en_vol")
        r = analyse.analyser(echantillons)
        self.assertTrue(r["vide"])                                  # 15 s entièrement figées : rien à analyser
        self.assertEqual([p["origine"] for p in r["pauses"]], ["fige"])


if __name__ == "__main__":
    unittest.main()
