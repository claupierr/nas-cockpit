import json
import tempfile
import unittest
import uuid
from pathlib import Path

from cockpit_enr.tampon import Tampon


def nouveau_vol(tampon, debut=1000, lots=2, termine=True):
    identifiant = str(uuid.uuid4())
    tampon.creer_vol(identifiant, {"format": 1, "debut_utc": debut, "avion": {"titre": "X"}})
    for n in range(lots):
        tampon.ecrire_lot(identifiant, n, {"format": 1, "echantillons": [{"t": debut + n}], "evenements": []})
    if termine:
        tampon.clore_vol(identifiant, {"lots": lots, "fin_utc": debut + 100, "cause": "test"})
    return identifiant


class TestTampon(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tampon = Tampon(Path(self._tmp.name) / "tampon")

    def tearDown(self):
        self._tmp.cleanup()

    def test_ecriture_atomique_sans_reste_temporaire(self):
        identifiant = nouveau_vol(self.tampon)
        noms = sorted(p.name for p in (self.tampon.dossier / identifiant).iterdir())
        self.assertEqual(noms, ["en-tete.json", "fin.json", "lot-000000.json", "lot-000001.json"])

    def test_vols_ordonnes_par_debut(self):
        a = nouveau_vol(self.tampon, debut=3000)
        b = nouveau_vol(self.tampon, debut=1000)
        c = nouveau_vol(self.tampon, debut=2000)
        self.assertEqual([v.uuid for v in self.tampon.vols()], [b, c, a])

    def test_vol_visible_seulement_avec_son_en_tete(self):
        (self.tampon.dossier / str(uuid.uuid4())).mkdir()
        self.assertEqual(self.tampon.vols(), [])

    def test_dossiers_etrangers_ignores(self):
        (self.tampon.dossier / "n-importe-quoi").mkdir()
        (self.tampon.dossier / "note.txt").write_text("x")
        self.assertEqual(self.tampon.vols(), [])

    def test_lots_envoyes_ne_sont_plus_a_envoyer_mais_comptent(self):
        identifiant = nouveau_vol(self.tampon, lots=3)
        vol = self.tampon.vols()[0]
        lots = self.tampon.lots_a_envoyer(vol)
        self.assertEqual([n for n, _ in lots], [0, 1, 2])
        self.tampon.marquer_lot_envoye(lots[0][1])
        self.assertEqual([n for n, _ in self.tampon.lots_a_envoyer(vol)], [1, 2])
        self.assertEqual(self.tampon.nombre_lots(identifiant), 3)

    def test_entete_envoyee(self):
        nouveau_vol(self.tampon)
        vol = self.tampon.vols()[0]
        self.assertFalse(vol.entete_envoyee)
        self.tampon.marquer_entete_envoyee(vol)
        self.assertTrue(self.tampon.vols()[0].entete_envoyee)

    def test_termine_suit_fin_json(self):
        nouveau_vol(self.tampon, termine=False)
        self.assertFalse(self.tampon.vols()[0].termine)

    def test_rejet_deplace_le_vol_et_garde_la_raison(self):
        identifiant = nouveau_vol(self.tampon)
        self.tampon.rejeter_vol(identifiant, "lot 0 refusé : HTTP 409")
        self.assertEqual(self.tampon.vols(), [])
        raison = (self.tampon.dossier / "rejets" / identifiant / "raison.txt").read_text(encoding="utf-8")
        self.assertIn("409", raison)
        self.assertTrue((self.tampon.dossier / "rejets" / identifiant / "lot-000000.json").exists())

    def test_en_tete_illisible_est_rejete_pas_ignore(self):
        identifiant = str(uuid.uuid4())
        (self.tampon.dossier / identifiant).mkdir()
        (self.tampon.dossier / identifiant / "en-tete.json").write_text("{pas du json", encoding="utf-8")
        self.assertEqual(self.tampon.vols(), [])
        self.assertTrue((self.tampon.dossier / "rejets" / identifiant / "raison.txt").exists())

    def test_orphelin_clos_avec_le_nombre_de_lots_ecrits(self):
        identifiant = nouveau_vol(self.tampon, lots=3, termine=False)
        self.assertEqual(self.tampon.recuperer_orphelins(), [identifiant])
        fin = json.loads((self.tampon.dossier / identifiant / "fin.json").read_text(encoding="utf-8"))
        self.assertEqual(fin["lots"], 3)
        self.assertTrue(fin["interrompu"])
        self.assertEqual(self.tampon.recuperer_orphelins(), [])   # une seule fois

    def test_orphelin_sans_lot(self):
        identifiant = nouveau_vol(self.tampon, lots=0, termine=False)
        self.tampon.recuperer_orphelins()
        fin = json.loads((self.tampon.dossier / identifiant / "fin.json").read_text(encoding="utf-8"))
        self.assertEqual(fin["lots"], 0)

    def test_taille(self):
        nouveau_vol(self.tampon)
        self.assertGreater(self.tampon.taille_octets(), 0)


if __name__ == "__main__":
    unittest.main()
