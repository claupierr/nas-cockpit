"""Nettoyage des vols déjà enregistrés : ne garder que les mesures que Cockpit utilise (altitude, terrain, vitesse sol, taux
vertical, g), et supprimer les sessions où l'avion n'a jamais bougé (écrans de chargement).

    python serveur/alleger.py --simuler    # ce qui changerait, sans rien écrire
    python serveur/alleger.py              # copie de la base, puis nettoyage ; relançable : sans effet s'il n'y a rien à faire

Les nouveaux vols sont déjà réduits à la réception (reception.alleger) : cette commande ne sert que pour le passé. Avant
d'écrire, la base est copiée dans data/sauvegardes/avant-allegement-*.sqlite (seul endroit, avec les sauvegardes du jeudi
et le cache de FsHub, où les données complètes subsistent). Les vols importés de FsHub sont reconstruits depuis ce cache.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import analyse  # noqa: E402
import configuration  # noqa: E402
import stockage  # noqa: E402
import traitement  # noqa: E402
from sources.fshub import importation  # noqa: E402

PREFIXE_SAUVEGARDE = "avant-allegement"
AVION_RETIRES = ("nb_moteurs",)


class VolEnCours(RuntimeError):
    """Un vol est ouvert : ses lots arrivent encore."""


def inventaire(connexion) -> dict:
    """Ce qu'il y a à faire, sans rien écrire : {alleger: [(vol, lots, avion)], fantomes: [vol], fshub, avant, apres}."""
    bilan: dict = {"alleger": [], "fantomes": [], "fshub": stockage.importes_a_alleger(connexion), "avant": 0, "apres": 0}
    for vol in stockage.vols_enregistres(connexion):
        if vol["statut"] == "ouvert":
            raise VolEnCours(f"le vol {vol['uuid'][:8]} est en cours : relancer quand il sera terminé")
        lots, avant, apres = stockage.lots_allegeables(connexion, vol["id"])
        bilan["avant"] += avant
        echantillons, _ = stockage.echantillons_evenements(connexion, vol["id"])
        if analyse.immobile(echantillons):
            bilan["fantomes"].append((vol, len(echantillons)))
            continue
        bilan["apres"] += apres
        avion = json.loads(vol["avion"])
        reduit = {cle: v for cle, v in avion.items() if cle not in AVION_RETIRES}
        if lots or reduit != avion:
            bilan["alleger"].append((vol, lots, reduit))
    return bilan


def _nom(vol) -> str:
    return f"{vol['uuid'][:8]} {datetime.fromtimestamp(vol['debut_utc'] / 1000):%d/%m/%Y %H:%M:%S} {json.loads(vol['avion']).get('titre') or '?'}"


def afficher(bilan: dict) -> None:
    print(f"Vols à alléger : {len(bilan['alleger'])}")
    for vol, lots, _ in bilan["alleger"]:
        print(f"  {_nom(vol)} : {len(lots)} lot(s)")
    print(f"Sessions sans mouvement à supprimer : {len(bilan['fantomes'])}")
    for vol, nombre in bilan["fantomes"]:
        print(f"  {_nom(vol)} : {nombre} échantillon(s)")
    print(f"Vols FsHub à reconstruire : {bilan['fshub']}")
    print(f"Échantillons compressés : {bilan['avant'] / 1e6:.2f} Mo → {bilan['apres'] / 1e6:.2f} Mo")


def executer(connexion, bilan: dict) -> bool:
    """Écrit ce que l'inventaire annonce, la base copiée avant. Faux s'il n'y avait rien à faire."""
    if not (bilan["alleger"] or bilan["fantomes"] or bilan["fshub"]):
        print("Rien à faire.")
        return False
    copie = importation.sauvegarder_avant(configuration.BASE, PREFIXE_SAUVEGARDE)
    print(f"Base copiée : {copie} ({copie.stat().st_size / 1e6:.1f} Mo)")
    if bilan["fshub"]:
        print(f"Vols FsHub reconstruits : {importation.reimporter(connexion, traitement.base_aeroports(), None)}")
    for vol, lots, avion in bilan["alleger"]:
        stockage.alleger_vol(connexion, vol["id"], lots, avion)
    for vol, _ in bilan["fantomes"]:
        stockage.supprimer(connexion, vol["uuid"])
    reussies, echecs = traitement.reanalyser(connexion, tous=True)
    connexion.execute("VACUUM")
    print(f"Vols allégés : {len(bilan['alleger'])} ; sessions supprimées : {len(bilan['fantomes'])} ; "
          f"analyses recalculées : {reussies}, en échec : {echecs}")
    print(f"Base : {configuration.BASE.stat().st_size / 1e6:.1f} Mo")
    reste = stockage.importes_a_alleger(connexion)
    if reste:
        print(f"ATTENTION : {reste} vol(s) FsHub absents du cache ({configuration.FSHUB}) gardent leurs anciennes mesures")
    if echecs:
        raise SystemExit("Des analyses sont en échec : voir `python serveur/reanalyser.py --uuid …`")
    return True


def main(argv=None) -> int:
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--simuler", action="store_true", help="ne rien écrire : seulement le bilan")
    arguments = analyseur.parse_args(argv)
    if not configuration.BASE.is_file():
        sys.exit(f"Base introuvable : {configuration.BASE}")
    connexion = stockage.ouvrir(configuration.BASE)
    try:
        bilan = inventaire(connexion)
        afficher(bilan)
        if arguments.simuler:
            print("Simulation : rien n'a été écrit.")
        else:
            executer(connexion, bilan)
    except VolEnCours as erreur:
        sys.exit(f"Arrêt : {erreur}")
    finally:
        connexion.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
