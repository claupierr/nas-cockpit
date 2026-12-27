"""OurAirports : reconnaissance de l'aéroport et de la piste, distance au seuil, écart à l'axe (serveur/sources/ourairports/)."""

import contextlib
import math
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from aides import RACINE, vol_reel

import analyse
import configuration
from sources.fshub import construction as fshub_import
from sources import ourairports
import traitement
from sources.ourairports import FT_PAR_M, RAYON_TERRE_M
from test_fshub_import import geo, ligne, vol as vol_fshub

ENTETE_A = "id,ident,type,name,latitude_deg,longitude_deg,elevation_ft,continent,iso_country,iso_region,municipality,scheduled_service,icao_code,iata_code,gps_code,local_code,home_link,wikipedia_link,keywords"
ENTETE_P = "id,airport_ref,airport_ident,length_ft,width_ft,surface,lighted,closed,le_ident,le_latitude_deg,le_longitude_deg,le_elevation_ft,le_heading_degT,le_displaced_threshold_ft,he_ident,he_latitude_deg,he_longitude_deg,he_elevation_ft,he_heading_degT,he_displaced_threshold_ft"


def decaler(lat, lng, est_m, nord_m):
    """Point à `est_m` mètres à l'est et `nord_m` au nord (inverse de la projection locale du module)."""
    nlat = lat + math.degrees(nord_m / RAYON_TERRE_M)
    return nlat, lng + math.degrees(est_m / (RAYON_TERRE_M * math.cos(math.radians((lat + nlat) / 2))))


def piste(ident_a, ident_b, centre, cap, longueur_m, decale_a=0, decale_b=0, ligne_decalee_m=0, coordonnees=True, cap_connu=True, fermee=0):
    """Ligne de runways.csv : piste centrée sur `centre`, orientée au cap vrai `cap` (de A vers B), décalée latéralement de `ligne_decalee_m` à droite."""
    c = math.radians(cap)
    ex, ey = math.sin(c), math.cos(c)
    cx, cy = (ey * ligne_decalee_m, -ex * ligne_decalee_m)                    # à droite du sens A → B
    a = decaler(*centre, cx - ex * longueur_m / 2, cy - ey * longueur_m / 2)
    b = decaler(*centre, cx + ex * longueur_m / 2, cy + ey * longueur_m / 2)
    gps = (lambda p: f"{p[0]:.6f},{p[1]:.6f}") if coordonnees else (lambda p: ",")
    return (f'1,1,"TEST",{longueur_m * FT_PAR_M:.0f},100,"ASP",1,{fermee},"{ident_a}",{gps(a)},,{cap if cap_connu else ""},{decale_a},'
            f'"{ident_b}",{gps(b)},,{(cap + 180) % 360 if cap_connu else ""},{decale_b}')


def aeroport(ident, type_, nom, lat, lng, icao="", iata="", local="", pays="FR", ville="Ville"):
    return f'1,"{ident}","{type_}","{nom}",{lat},{lng},100,"EU","{pays}","{pays}-X","{ville}","no",{icao or ""},{iata or ""},"{ident}","{local}",,,'


CENTRE = (45.0, 5.0)
AUTRE = (46.0, 6.0)


def ecrire(dossier, aeroports, pistes_par_aeroport):
    (Path(dossier) / "airports.csv").write_text("\n".join([ENTETE_A, *aeroports]) + "\n", encoding="utf-8")
    lignes = [ENTETE_P]
    for ident, pistes in pistes_par_aeroport.items():
        lignes += [p.replace('"TEST"', f'"{ident}"') for p in pistes]
    (Path(dossier) / "runways.csv").write_text("\n".join(lignes) + "\n", encoding="utf-8")


class Jeu(unittest.TestCase):
    """Aéroport LFXA : piste 09/27 (3 000 m, seuil 09 décalé de 300 ft) et deux pistes parallèles 18L/36R, 18R/36L distantes de 300 m."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        ecrire(cls._tmp.name, [
            aeroport("LFXA", "medium_airport", "Test Principal", *CENTRE, icao="LFXA", iata="XAA", ville="Principale"),
            aeroport("LFXB", "small_airport", "Test Sans Coordonnées", *AUTRE, icao="LFXB"),
            aeroport("LFXH", "heliport", "Héliport voisin", CENTRE[0] + 0.01, CENTRE[1]),
            aeroport("LFXC", "closed", "Fermé", 47.0, 7.0, icao="LFXC"),
            aeroport("FR-0001", "small_airport", "Terrain local", 44.0, 4.0, local="AB12"),
            aeroport("LFXD", "large_airport", "Double code", 48.0, 2.0, icao="LFXD"),
            aeroport("LFXE", "small_airport", "Double code petit", 48.001, 2.0, icao="LFXD"),
        ], {
            "LFXA": [piste("09", "27", CENTRE, 90, 3000, decale_a=300), piste("18L", "36R", decaler(*CENTRE, 5000, 0), 180, 2000, ligne_decalee_m=-150),
                     piste("18R", "36L", decaler(*CENTRE, 5000, 0), 180, 2000, ligne_decalee_m=150), piste("04", "22", decaler(*CENTRE, -9000, 0), 40, 1000, fermee=1)],
            "LFXB": [piste("18", "36", AUTRE, 180, 1000, coordonnees=False, cap_connu=False), piste("07", "25", AUTRE, 70, 800, coordonnees=False)],
        })
        cls.base = ourairports.charger(cls._tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def point(self, du_seuil_m, droite_m, cap=90, centre=CENTRE, longueur_m=3000):
        """Point à `du_seuil_m` de l'extrémité ouest de la piste 09 et à `droite_m` de son axe (à droite quand on va vers l'est)."""
        return decaler(*centre, -longueur_m / 2 + du_seuil_m, -droite_m)


class TestGeometrie(Jeu):
    def test_distance_au_seuil_decale_et_ecart_a_l_axe(self):
        lat, lng = self.point(1000, 10)                                       # 1 000 m du bout, 10 m à droite de l'axe (cap 090 : le sud est à droite)
        r = self.base.localiser(lat, lng, 90)
        self.assertEqual((r["aeroport"]["ident"], r["piste"], r["fiable"]), ("LFXA", "09", True))
        self.assertAlmostEqual(r["depuis_bout_ft"], 1000 * FT_PAR_M, delta=3)
        self.assertAlmostEqual(r["distance_seuil_ft"], 1000 * FT_PAR_M - 300, delta=3)       # depuis le seuil décalé de 300 ft
        self.assertAlmostEqual(r["ecart_axe_ft"], 10 * FT_PAR_M, delta=2)
        self.assertEqual(r["seuil_decale_ft"], 300)
        self.assertAlmostEqual(r["restant_ft"], 2000 * FT_PAR_M, delta=3)
        self.assertAlmostEqual(r["longueur_ft"], 3000 * FT_PAR_M, delta=1)

    def test_signe_de_l_ecart_gauche_negatif(self):
        gauche = self.base.localiser(*self.point(500, -20), 90)
        self.assertAlmostEqual(gauche["ecart_axe_ft"], -20 * FT_PAR_M, delta=2)

    def test_meme_point_dans_l_autre_sens(self):
        """Le même point, avec le cap opposé, est sur la piste 27 : distance mesurée depuis l'autre bout, signe de l'écart inversé."""
        lat, lng = self.point(2500, 10)
        r = self.base.localiser(lat, lng, 270)
        self.assertEqual(r["piste"], "27")
        self.assertAlmostEqual(r["depuis_bout_ft"], 500 * FT_PAR_M, delta=3)
        self.assertAlmostEqual(r["ecart_axe_ft"], -10 * FT_PAR_M, delta=2)          # à droite de la 09 = à gauche de la 27

    def test_toucher_avant_le_seuil_decale_distance_negative(self):
        r = self.base.localiser(*self.point(30, 0), 90)                       # 30 m du bout = 98 ft, seuil à 300 ft
        self.assertLess(r["distance_seuil_ft"], 0)
        self.assertAlmostEqual(r["distance_seuil_ft"], 30 * FT_PAR_M - 300, delta=3)

    def test_cap_compatible(self):
        lat, lng = self.point(1000, 0)
        self.assertEqual(self.base.localiser(lat, lng, 90 + 29)["piste"], "09")
        self.assertIsNone(self.base.localiser(lat, lng, 90 + 45)["piste"])           # cap de travers : l'aéroport est reconnu, pas la piste
        self.assertEqual(self.base.localiser(lat, lng, 90 + 45)["aeroport"]["ident"], "LFXA")
        self.assertEqual(self.base.localiser(lat, lng, 359)["piste"], None)

    def test_pistes_paralleles_departagees_par_l_axe(self):
        centre = decaler(*CENTRE, 5000, 0)
        # cap 180 (vers le sud) : la gauche est à l'est, donc 18L à l'est de l'axe commun, 18R à l'ouest
        est = self.base.localiser(*decaler(*centre, 150, 0), 180)
        ouest = self.base.localiser(*decaler(*centre, -150, 0), 180)
        self.assertEqual((est["piste"], ouest["piste"]), ("18L", "18R"))
        self.assertLess(abs(est["ecart_axe_ft"]), 5)
        self.assertLess(abs(ouest["ecart_axe_ft"]), 5)

    def test_hors_de_la_piste(self):
        self.assertIsNone(self.base.localiser(*self.point(1000, 400), 90)["piste"])          # 400 m de l'axe
        self.assertIsNone(self.base.localiser(*self.point(-1000, 0), 90)["piste"])           # 1 km avant le bout
        self.assertIsNone(self.base.localiser(*self.point(4000, 0), 90)["piste"])            # 1 km après l'autre bout
        self.assertEqual(self.base.localiser(*self.point(-200, 0), 90)["piste"], "09")       # marge avant le seuil : envol depuis un parking en bout de piste

    def test_piste_fermee_ignoree(self):
        lat, lng = decaler(*CENTRE, -9000, 0)
        self.assertIsNone(self.base.localiser(lat, lng, 40))                                 # à 9 km : hors rayon ; et la piste 04 est fermée
        r = self.base.localiser(*decaler(*CENTRE, -4000, 0), 40)
        self.assertIsNone(r["piste"])


class TestSansCoordonnees(Jeu):
    def test_piste_reconnue_par_le_cap_sans_mesure(self):
        r = self.base.localiser(*AUTRE, 178)
        self.assertEqual((r["aeroport"]["ident"], r["piste"], r["fiable"]), ("LFXB", "18", False))      # cap déduit de l'identifiant « 18 » : 180°
        self.assertEqual((r["distance_seuil_ft"], r["ecart_axe_ft"], r["restant_ft"], r["seuil_decale_ft"]), (None, None, None, None))
        self.assertEqual(self.base.localiser(*AUTRE, 358)["piste"], "36")
        self.assertEqual(self.base.localiser(*AUTRE, 72)["piste"], "07")                                  # cap connu par OurAirports pour 07/25

    def test_cap_sans_piste_compatible(self):
        r = self.base.localiser(*AUTRE, 120)
        self.assertEqual((r["aeroport"]["ident"], r["piste"]), ("LFXB", None))

    def test_cap_de_piste(self):
        e = ourairports.Extremite
        self.assertEqual(ourairports.cap_de_piste(e("18L", None, None, None, 0)), 180)
        self.assertEqual(ourairports.cap_de_piste(e("36", None, None, None, 0)), 360 % 360)
        self.assertEqual(ourairports.cap_de_piste(e("9", None, None, None, 0)), 90)
        self.assertEqual(ourairports.cap_de_piste(e("07", None, None, 71.5, 0)), 71.5)
        for sans in ("H1", "N", "", "00", "37"):
            self.assertIsNone(ourairports.cap_de_piste(e(sans, None, None, None, 0)), sans)


class TestRecherche(Jeu):
    def test_codes(self):
        self.assertEqual(self.base.par_code("lfxa").ident, "LFXA")                           # insensible à la casse
        self.assertEqual(self.base.par_code("XAA").ident, "LFXA")                            # IATA
        self.assertEqual(self.base.par_code("FR-0001").ident, "FR-0001")                     # identifiant local
        self.assertIsNone(self.base.par_code("LFXC"))                                        # fermé : ignoré
        self.assertIsNone(self.base.par_code("INCONNU"))
        self.assertIsNone(self.base.par_code(None))
        self.assertIsNone(self.base.par_code(""))

    def test_code_ambigu_prefere_le_plus_important(self):
        self.assertEqual(self.base.par_code("LFXD").ident, "LFXD")                           # le grand aéroport, pas le petit terrain voisin

    def test_proches(self):
        proches = self.base.proches(CENTRE[0] + 0.003, CENTRE[1], 5)
        self.assertEqual([a.ident for _, a in proches], ["LFXA", "LFXH"])
        self.assertLess(proches[0][0], proches[1][0])
        self.assertEqual(self.base.proches(10.0, 10.0, 50), [])

    def test_recherche_a_cheval_sur_deux_cases_de_la_grille(self):
        """Un terrain à 44,0° est sur une limite de case de la grille : un point juste au sud (case voisine) doit le trouver."""
        self.assertEqual(44.0 % ourairports.CASE_DEG, 0)
        self.assertEqual([a.ident for _, a in self.base.proches(43.9995, 4.0, 1)], ["FR-0001"])
        self.assertEqual([a.ident for _, a in self.base.proches(44.0005, 4.0, 1)], ["FR-0001"])

    def test_aeroport_attendu_prefere_s_il_est_proche(self):
        """Un code donné par FsHub l'emporte sur un voisin plus proche sans piste reconnue ; un code lointain est ignoré."""
        lat, lng = self.point(1000, 0)
        self.assertEqual(self.base.localiser(lat, lng, 90, attendu="LFXA")["aeroport"]["ident"], "LFXA")
        self.assertEqual(self.base.localiser(lat, lng, 90, attendu="LFXB")["aeroport"]["ident"], "LFXA")      # LFXB est à 130 km

    def test_aucun_aeroport_proche(self):
        self.assertIsNone(self.base.localiser(10.0, 10.0, 90))
        self.assertIsNone(self.base.localiser(*decaler(*CENTRE, 8000, 0), 90))                # 8 km de LFXA, au-delà du rayon

    def test_heliport_n_est_pas_prefere_a_un_aeroport_a_piste(self):
        """L'héliport voisin (1,1 km) est plus proche du point que… rien : la piste de LFXA l'emporte quand elle correspond."""
        lat, lng = decaler(*CENTRE, 500, 900)
        r = self.base.localiser(lat, lng, None)
        self.assertIn(r["aeroport"]["ident"], ("LFXA", "LFXH"))
        self.assertEqual(self.base.localiser(*self.point(1000, 0), 90)["aeroport"]["ident"], "LFXA")


class TestEnrichissement(Jeu):
    def resultat(self):
        point = self.point(1000, 5)
        return {"resume": {}, "decollages": [{"t": 1, "lat": point[0], "lng": point[1], "route": 90.0}],
                "atterrissages": [{"t": 2, "type": "atterrissage", "lat": point[0], "lng": point[1], "route": 90.0},
                                  {"t": 3, "type": "rebond", "lat": point[0], "lng": point[1], "route": 90.0},
                                  {"t": 4, "type": "touch_and_go", "lat": AUTRE[0], "lng": AUTRE[1], "route": 180.0}]}

    def test_lieux_de_chaque_contact_et_aeroports_du_resume(self):
        r = self.resultat()
        ourairports.enrichir(r, self.base)
        self.assertEqual(r["decollages"][0]["lieu"]["piste"], "09")
        self.assertEqual(r["atterrissages"][0]["lieu"]["aeroport"]["ident"], "LFXA")
        self.assertIsNone(r["atterrissages"][1]["lieu"])                                     # un rebond n'est pas un contact à situer
        self.assertEqual(r["resume"]["depart"]["ident"], "LFXA")
        self.assertEqual(r["resume"]["arrivee"]["ident"], "LFXB")                            # le dernier atterrissage (touch-and-go compris)

    def test_mesures_arrondies_au_pied(self):
        r = self.resultat()
        ourairports.enrichir(r, self.base)
        for cle in ("distance_seuil_ft", "ecart_axe_ft", "restant_ft", "depuis_bout_ft"):
            self.assertIsInstance(r["decollages"][0]["lieu"][cle], int)

    def test_sans_vol_ni_position(self):
        r = {"resume": {}, "decollages": [], "atterrissages": [{"t": 1, "type": "atterrissage"}]}
        ourairports.enrichir(r, self.base)
        self.assertIsNone(r["resume"]["depart"])
        self.assertIsNone(r["resume"]["arrivee"])


class TestVolsImportes(Jeu):
    @staticmethod
    def vol_cap(identifiant=1, cap=90, **extra):
        """Vol FsHub dont les caps vrais au départ et à l'arrivée sont `cap`."""
        v = vol_fshub(identifiant, **extra)
        for extremite in ("departure", "arrival"):
            if v[extremite]:
                v[extremite]["hdg"] = {"true": cap}
        return v

    def trace_piste_09(self):
        """Trace alignée sur la piste 09 de LFXA, du bout ouest vers l'est."""
        points = [decaler(*CENTRE, -1400 + 50 * k, 0) for k in range(40)]
        return geo([[p[1], p[0]] for p in points])

    def test_piste_et_aeroports_d_un_vol_importe(self):
        [v] = fshub_import.construire_vols(self.vol_cap(), self.trace_piste_09(), 120.0, self.base)
        d, a = v["resultat"]["decollages"][0]["lieu"], v["resultat"]["atterrissages"][0]["lieu"]
        self.assertEqual((d["aeroport"]["ident"], d["piste"], d["fiable"]), ("LFXA", "09", True))
        self.assertEqual((a["aeroport"]["ident"], a["piste"]), ("LFXA", "09"))
        self.assertAlmostEqual(a["depuis_bout_ft"], (1500 - 1400 + 50 * 39) * FT_PAR_M, delta=5)            # dernier point : 2 050 m du bout ouest
        self.assertEqual((v["resultat"]["resume"]["depart"]["ident"], v["resultat"]["resume"]["arrivee"]["ident"]), ("LFXA", "LFXA"))

    def test_code_fshub_inconnu_l_aeroport_proche_est_reconnu(self):
        """FsHub donne un code absent d'OurAirports : la position suffit à reconnaître l'aéroport et la piste."""
        v = self.vol_cap()
        v["departure"]["icao"] = v["arrival"]["icao"] = "ZZZZ"
        [w] = fshub_import.construire_vols(v, self.trace_piste_09(), 120.0, self.base)
        self.assertEqual(w["resultat"]["decollages"][0]["lieu"]["aeroport"]["ident"], "LFXA")
        self.assertEqual(w["resultat"]["resume"]["arrivee"]["ident"], "LFXA")

    def test_loin_de_tout_aeroport_le_code_fshub_est_garde(self):
        lointain = geo([[10.0 + 0.01 * k, 10.0] for k in range(40)])
        [w] = fshub_import.construire_vols(self.vol_cap(), lointain, 120.0, self.base)
        self.assertIsNone(w["resultat"]["decollages"][0]["lieu"])
        self.assertEqual(w["resultat"]["resume"]["depart"]["ident"], "LFBO")                 # le code de FsHub, tel quel
        self.assertIsNone(w["resultat"]["resume"]["depart"]["nom"])

    def test_sans_base_les_codes_fshub_restent(self):
        [v] = fshub_import.construire_vols(self.vol_cap(), self.trace_piste_09(), 120.0, None)
        r = v["resultat"]
        self.assertIsNone(r["decollages"][0]["lieu"])
        self.assertEqual((r["resume"]["depart"]["ident"], r["resume"]["arrivee"]["ident"]), ("LFBO", "LFBH"))


class TestTelechargement(unittest.TestCase):
    def serveur(self, contenus):
        class G(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                nom = self.path.rsplit("/", 1)[-1].removesuffix(".csv")
                donnees = contenus.get(nom, b"")
                self.send_response(200 if nom in contenus else 404)
                self.send_header("Content-Length", str(len(donnees)))
                self.end_headers()
                self.wfile.write(donnees)
        s = ThreadingHTTPServer(("127.0.0.1", 0), G)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        return s

    def test_telechargement_atomique(self):
        gros = b"x" * 150_000
        s = self.serveur({"airports": gros, "runways": gros})
        try:
            with tempfile.TemporaryDirectory() as tmp:
                ourairports.telecharger(Path(tmp) / "o", journal=lambda _: None, url=f"http://127.0.0.1:{s.server_address[1]}/{{}}.csv")
                self.assertEqual((Path(tmp) / "o" / "airports.csv").read_bytes(), gros)
                self.assertEqual(list((Path(tmp) / "o").glob("*.part")), [])
        finally:
            s.shutdown(); s.server_close()

    def test_fichier_trop_petit_refuse_et_ancien_fichier_garde(self):
        s = self.serveur({"airports": b"vide", "runways": b"vide"})
        try:
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "airports.csv").write_bytes(b"ancien contenu")
                with self.assertRaises(RuntimeError):
                    ourairports.telecharger(Path(tmp), journal=lambda _: None, url=f"http://127.0.0.1:{s.server_address[1]}/{{}}.csv")
                self.assertEqual((Path(tmp) / "airports.csv").read_bytes(), b"ancien contenu")       # un téléchargement raté n'abîme rien
                self.assertEqual(list(Path(tmp).glob("*.part")), [])
        finally:
            s.shutdown(); s.server_close()

    def test_charger_sans_fichiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                ourairports.charger(tmp)


DONNEES = configuration.OURAIRPORTS / "airports.csv"


@unittest.skipUnless(DONNEES.is_file(), "OurAirports non téléchargé")
class TestDonneesReelles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ourairports.charger(configuration.OURAIRPORTS)

    def test_atterrissage_lfbh_09_contre_la_fiche_fshub(self):
        """Vol LFBH du 22/11/2026 21:56Z : FsHub donne 2 967,8 ft du seuil et 15,7 ft à gauche de l'axe, piste 09."""
        r = self.base.localiser(46.179236, -1.195224, 92, attendu="LFBH")
        self.assertEqual((r["aeroport"]["ident"], r["piste"], r["fiable"]), ("LFBH", "09", True))
        self.assertAlmostEqual(r["distance_seuil_ft"], 2967.8, delta=25)
        self.assertLess(r["ecart_axe_ft"], 0)                                                 # à gauche
        self.assertAlmostEqual(r["ecart_axe_ft"], -15.7, delta=12)

    def test_pistes_de_fshub_sur_les_vols_enregistres(self):
        """Pistes détectées par FsHub sur les vols enregistrés : Toulouse 32L au décollage et 14L à l'atterrissage, île de Ré 27 et 09."""
        attendu = {"toulouse": ("LFBO", "32L", "14L"), "ile_de_re": ("LFBH", "27", "09")}
        for nom, (aeroport, au_decollage, a_l_atterrissage) in attendu.items():
            with self.subTest(vol=nom):
                _, echantillons, _, _, _ = vol_reel(nom)
                resultat, _ = analyse.analyser_complet(echantillons)
                ourairports.enrichir(resultat, self.base)
                self.assertEqual(resultat["decollages"][0]["lieu"]["piste"], au_decollage)
                self.assertEqual(resultat["atterrissages"][0]["lieu"]["piste"], a_l_atterrissage)
                self.assertEqual((resultat["resume"]["depart"]["ident"], resultat["resume"]["arrivee"]["ident"]), (aeroport, aeroport))

    def test_lyon_corbas_aeroport_reconnu_piste_sans_mesure(self):
        _, echantillons, _, _, _ = vol_reel("lyon_corbas")
        resultat, _ = analyse.analyser_complet(echantillons)
        ourairports.enrichir(resultat, self.base)
        self.assertEqual(resultat["resume"]["depart"]["ident"], "LFHJ")
        self.assertFalse(resultat["decollages"][0]["lieu"]["fiable"])
        self.assertIsNone(resultat["decollages"][0]["lieu"]["ecart_axe_ft"])


class TestAnalyseDuService(unittest.TestCase):
    def test_analyse_d_un_vol_enrichie_par_le_traitement(self):
        """Le chaînage du service : analyse + OurAirports (base injectée) → lieux dans le résultat, ou rien si la base manque."""
        _, echantillons, _, _, _ = vol_reel("toulouse")
        avant = dict(traitement._aeroports)
        try:
            traitement._aeroports.clear()
            traitement._aeroports["base"] = None                                              # données absentes : pas d'enrichissement, pas d'échec
            resultat, _ = analyse.analyser_complet(echantillons)
            traitement._enrichir(resultat)
            self.assertNotIn("lieu", resultat["atterrissages"][0])
            self.assertEqual(analyse.VERSION_ANALYSE, 6)
        finally:
            traitement._aeroports.clear()
            traitement._aeroports.update(avant)


if __name__ == "__main__":
    unittest.main()
