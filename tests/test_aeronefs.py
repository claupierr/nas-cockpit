"""Classement des avions : type → famille → sous-type, nom simplifié (serveur/aeronefs.py)."""

import json
import tempfile
import unittest
from pathlib import Path

from aides import RACINE

from fastapi.testclient import TestClient

import aeronefs
import configuration
from sources.fshub import construction as fshub_import
import principal
import stockage
from test_fshub_import import geo, ligne, vol as vol_fshub


def avion(titre, icao=None, modele_brut=None):
    return {"titre": titre, "icao": icao, "modele_brut": modele_brut}


# (titre, icao, modele_brut) → (type, famille, nom, sous-type) : écritures réelles de FsHub (tronquées à 24 caractères) et de l'enregistreur
CAS = [
    (("C172SP G1000 Cargo", "C172", "Cessna Skyhawk"), ("leger", "Cessna 172", "Cessna 172 Cargo", "Cargo")),
    (("Cessna Skyhawk G1000 Aso", "C172", "Cessna Skyhawk"), ("leger", "Cessna 172", "Cessna 172", "Standard")),
    (("Cessna Skyhawk G1000 Ski", "C172", "Cessna Skyhawk"), ("leger", "Cessna 172", "Cessna 172 Skis", "Skis")),
    (("C172SP G1000 Cargo", None, "ATCCOM.AC_MODEL C172.0.text"), ("leger", "Cessna 172", "Cessna 172 Cargo", "Cargo")),     # vol enregistré par Cockpit
    (("Optica: Scientific Research", None, "$$:Optica"), ("leger", "Edgley Optica", "Edgley Optica Recherche", "Recherche")),
    (("Airbus A320 Neo Asobo", "A20N", "Airbus A320 neo"), ("ligne", "Airbus A320", "Airbus A320neo", "neo")),
    (("A320neo V2 VIP", "A20N", "Airbus A320 neo"), ("ligne", "Airbus A320", "Airbus A320neo VIP", "neo VIP")),
    (("Airbus A320 Global Liver", "A320", "Airbus A320"), ("ligne", "Airbus A320", "Airbus A320ceo", "ceo")),
    (("737 Max 8 Passengers", "B38M", "Boeing 737 MAX 8"), ("ligne", "Boeing 737", "Boeing 737 MAX 8 Passagers", "MAX 8 Passagers")),
    (("747-8i", "B748", "Boeing 747-8"), ("ligne", "Boeing 747", "Boeing 747-8", "-8")),
    (("DHC-6-300 Twin Otter Whe", "DHC6", "x"), ("turbo", "DHC-6 Twin Otter", "DHC-6 Twin Otter Roues", "Roues")),
    (("DHC-6-300 Twin Otter Flo", "DHC6", "x"), ("turbo", "DHC-6 Twin Otter", "DHC-6 Twin Otter Flotteurs", "Flotteurs")),
    (("XCub Passengers Skis", "CC19", "x"), ("leger", "CubCrafters XCub", "CubCrafters XCub Skis Passagers", "Skis Passagers")),
    (("Asobo XCub Red Bull", "CC19", "x"), ("leger", "CubCrafters XCub", "CubCrafters XCub Red Bull", "Red Bull")),
    (("PC-12 NGX Air Ambulance", "PC12", "x"), ("turbo", "Pilatus PC-12", "Pilatus PC-12 Médical", "Médical")),
    (("Beechcraft King Air 350i", "B350", "x"), ("turbo", "Beechcraft King Air", "Beechcraft King Air", "Standard")),
    (("Microsoft Vision Jet Exe", "SF50", "x"), ("jet", "Cirrus Vision Jet", "Cirrus Vision Jet", "Standard")),
    (("FA18E SuperHornet", "F18S", "x"), ("militaire", "Boeing F/A-18 Super Hornet", "Boeing F/A-18 Super Hornet", "Standard")),
    (("A400M Cargo", "A400", "x"), ("militaire", "Airbus A400M", "Airbus A400M Cargo", "Cargo")),
    (("Extra 330 Asobo", "HXC", "Experimental >200kts"), ("voltige", "Extra 330", "Extra 330", "Standard")),               # code générique : on lit le nom
    (("Extra 330 Kenmore Livery", "ZZZZ", "Unknown/Generic Undesignated"), ("voltige", "Extra 330", "Extra 330", "Standard")),
    (("Ornithopter", "HXC", "Experimental >200kts"), ("voltige", "Ornithopter", "Ornithopter", "Standard")),
    (("Aviat Pitts S1", "PTS1", "x"), ("voltige", "Pitts Special", "Pitts Special S-1", "S-1")),
    (("Spirit of St.Louis", "????", "Unknown"), ("historique", "Spirit of St. Louis", "Spirit of St. Louis", "Standard")),
    (("MXS-R Race", "????", "Unknown"), ("voltige", "MXS", "MXS Course", "Course")),
    (("Douglas DC-3 EMERALD HAR", "DC3", "x"), ("historique", "Douglas DC-3", "Douglas DC-3", "Standard")),
    (("CL415 Firefighting", "CL2T", "x"), ("amphibie", "Canadair CL-415", "Canadair CL-415 Lutte incendie", "Lutte incendie")),
    (("Cabri G2 Passengers", "G2CA", "x"), ("helico", "Guimbal Cabri G2", "Guimbal Cabri G2 Passagers", "Passagers")),
    (("DG-1001-E Neo", "DG1T", "x"), ("planeur", "DG-1001", "DG-1001", "Standard")),
    (("Pilatus PC-6 Gauge Wheel", "PC6P", "x"), ("leger", "Pilatus PC-6 Porter", "Pilatus PC-6 Porter Roues", "Roues")),
    (("Pilatus PC-6 G950 Wheels", "PC6T", "x"), ("turbo", "Pilatus PC-6 Turbo Porter", "Pilatus PC-6 Turbo Porter Roues", "Roues")),
]


class TestClassement(unittest.TestCase):
    def test_cas_reels(self):
        for (titre, icao, brut), (type_, famille, nom, sous_type) in CAS:
            with self.subTest(titre=titre, icao=icao):
                c = aeronefs.classer(avion(titre, icao, brut))
                self.assertEqual((c["type"], c["famille"], c["nom"], c["sous_type"]), (type_, famille, nom, sous_type))

    def test_le_code_oaci_prime_sur_le_nom(self):
        """Un nom qui évoque un autre avion ne détourne pas un code OACI connu."""
        c = aeronefs.classer(avion("Nom trompeur Cessna 152", "C172", "x"))
        self.assertEqual(c["famille"], "Cessna 172")

    def test_avion_inconnu_est_range_sous_autre_sans_rien_perdre(self):
        c = aeronefs.classer(avion("Super Avion Mystère Cargo", "QQQQ", "x"))
        self.assertEqual((c["type"], c["type_nom"], c["famille"], c["sous_type"], c["nom"]), ("autre", "Autre", "Super Avion Mystère Cargo", "Standard", "Super Avion Mystère Cargo"))

    def test_avion_vide_ou_absent(self):
        for vide in (None, {}, {"titre": None}):
            c = aeronefs.classer(vide)
            self.assertEqual((c["type"], c["famille"], c["nom"]), ("autre", "Avion inconnu", "Avion inconnu"))

    def test_sous_type_standard_quand_rien_ne_s_ajoute(self):
        self.assertEqual(aeronefs.classer(avion("Cessna 152 Asobo", "C152"))["sous_type"], "Standard")

    def test_configuration(self):
        for titre, attendu in [("Asobo XCub Red Bull", "Red Bull"), ("Twin Otter Whe", "Roues"), ("Twin Otter Flo", "Flotteurs"), ("Skis Cargo", "Skis Cargo"),
                               ("Livery Microsoft Asobo", ""), ("", ""), (None, ""), ("A320neo V2 VIP", "VIP"), ("Beaver Wheels / Cargo", "Roues Cargo"),
                               ("FA18E SuperHornet", "")]:
            self.assertEqual(aeronefs.configuration(titre), attendu, titre)

    def test_modele_brut_de_l_enregistreur(self):
        self.assertEqual(aeronefs._oaci({"modele_brut": "ATCCOM.AC_MODEL C172.0.text"}), "C172")
        self.assertEqual(aeronefs._oaci({"modele_brut": "ATCCOM.AC_MODEL A20N.0.text"}), "A20N")
        self.assertEqual(aeronefs._oaci({"icao": "da62", "modele_brut": "ATCCOM.AC_MODEL C172.0.text"}), "DA62")
        self.assertEqual(aeronefs._oaci({"modele_brut": "$$:Optica"}), "")


class TestTable(unittest.TestCase):
    def test_coherence_de_la_table(self):
        noms, oaci = set(), {}
        for famille, type_, codes, motifs, variantes in aeronefs.FAMILLES:
            self.assertIn(type_, aeronefs.TYPE_PAR_ID, famille)
            self.assertNotIn(famille, noms, f"famille en double : {famille}")
            noms.add(famille)
            for code in codes:
                self.assertNotIn(code, oaci, f"code OACI {code} dans {oaci.get(code)} et {famille}")
                self.assertNotIn(code, aeronefs.OACI_GENERIQUES)
                oaci[code] = famille
            self.assertTrue(codes or motifs, f"{famille} ne peut être reconnue ni par code ni par nom")
            self.assertTrue(set(variantes) <= set(codes), f"{famille} : variante pour un code absent")
        self.assertEqual(len({t[0] for t in aeronefs.TYPES}), len(aeronefs.TYPES))
        self.assertEqual(len({t[2] for t in aeronefs.TYPES}), len(aeronefs.TYPES), "deux types de même couleur")
        self.assertEqual(aeronefs.TYPES[-1][0], "autre")                                   # « Autre » toujours en dernier
        for _, _, couleur in aeronefs.TYPES:
            self.assertRegex(couleur, r"^#[0-9a-f]{6}$")

    @unittest.skipUnless((RACINE / "data" / "fshub" / "vols.json").is_file(), "cache FsHub absent")
    def test_tous_les_avions_du_cache_fshub_sont_ranges(self):
        """Aucun vol de l'historique FsHub ne doit tomber dans « Autre » : un nouvel avion se range dans la table, pas dans l'oubli."""
        inconnus = set()
        for v in json.loads((RACINE / "data" / "fshub" / "vols.json").read_text(encoding="utf-8")):
            a = v.get("aircraft") or {}
            c = aeronefs.classer({"titre": a.get("name"), "modele_brut": a.get("icao_name"), "icao": a.get("icao")})
            if c["type"] == "autre":
                inconnus.add((a.get("icao"), a.get("name")))
        self.assertEqual(inconnus, set())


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


class TestApi(Base):
    def test_vol_importe_porte_son_classement_dans_la_liste_et_le_detail(self):
        a = {"name": "A320neo V2 VIP", "icao_name": "Airbus A320 neo", "icao": "A20N"}
        vols = fshub_import.construire_vols(vol_fshub(5, aircraft=a), geo(ligne(30)))
        stockage.importer_vols(self.connexion, 5, vols)
        [v] = self.client.get("/api/vols").json()["vols"]
        self.assertEqual((v["aeronef"]["type"], v["aeronef"]["famille"], v["aeronef"]["nom"]), ("ligne", "Airbus A320", "Airbus A320neo VIP"))
        self.assertEqual(v["avion"]["icao"], "A20N")                                        # le code OACI est gardé par l'import
        d = self.client.get(f"/api/vols/{v['uuid']}").json()
        self.assertEqual(d["aeronef"]["sous_type"], "neo VIP")
        self.assertEqual(d["aeronef"]["couleur"], "#0c8599")

    def test_avions_masques_cles_de_sous_types(self):
        masques = ["ligne/Airbus A320/neo VIP", "leger/Cessna 172/Standard"]
        r = self.client.patch("/api/reglages", json={"avions_masques": masques})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(sorted(r.json()["avions_masques"]), sorted(masques))
        self.assertEqual(self.client.patch("/api/reglages", json={"avions_masques": [f"k{i}" for i in range(1001)]}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
