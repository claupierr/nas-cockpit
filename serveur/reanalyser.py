"""Recalcul des analyses et rapport d'un vol : l'outil de calage des règles.

    python serveur/reanalyser.py                     # analyses absentes ou d'une version plus ancienne
    python serveur/reanalyser.py --tout              # toutes les analyses de la base
    python serveur/reanalyser.py --fichier vol.json  # rapport d'un vol enregistré (.json ou .json.gz, format du
                                                     # faux serveur : {"entete", "lots", "fin"}), sans toucher à la base
    python serveur/reanalyser.py --uuid <uuid>       # rapport d'un vol de la base

Les règles se règlent dans `analyse.Parametres` ; relancer ce script pour comparer aux valeurs de FsHub et de LRM.
"""

import argparse
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import analyse  # noqa: E402
import configuration  # noqa: E402
import stockage  # noqa: E402
import traitement  # noqa: E402


def _heure(ms) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%H:%M:%S") if ms else "-"


def _lieu(contact: dict) -> str:
    """Aéroport, piste et mesures d'un contact (à comparer à FsHub), si OurAirports les a reconnus."""
    lieu = contact.get("lieu")
    if not lieu:
        return ""
    mesures = (f" ; {lieu['distance_seuil_ft']} ft du seuil, {lieu['ecart_axe_ft']} ft de l'axe (négatif = à gauche), {lieu['restant_ft']} ft restants"
               if lieu["fiable"] and contact.get("type") else "")
    if lieu["fiable"] and not contact.get("type"):
        mesures = f" ; {lieu['depuis_bout_ft']} ft depuis le bout de piste, {lieu['ecart_axe_ft']} ft de l'axe"
    return f"\n      → {lieu['aeroport']['ident']} {lieu['aeroport']['nom']}, piste {lieu['piste'] or '?'}{mesures}"


def rapport(resultat: dict) -> str:
    resume = resultat["resume"]
    lignes = []
    if resultat.get("vide"):
        lignes.append(f"vol sans analyse possible ({resume.get('nb_echantillons', 0)} échantillon(s) exploitables)")
    else:
        lignes.append(f"{_heure(resume['debut'])} → {_heure(resume['fin'])} UTC ; {resume['nb_echantillons']} échantillons ; "
                      f"actif {resume['duree_active_s']:.0f} s, en vol {resume['duree_vol_s']:.0f} s, pauses {resume['duree_pause_s']:.0f} s ; "
                      f"{resume['distance_nm']} NM ; altitude max {resume['alt_mer_max_ft']} ft")
    for x in resultat["pauses"]:
        lignes.append(f"  pause {_heure(x['debut'])}–{_heure(x['fin'])} ({x['origine']})")
    for x in resultat["sauts"]:
        lignes.append(f"  saut {_heure(x['t'])} : {x['distance_m']} m, {x['delta_alt_ft']} ft")
    for d in resultat["decollages"]:
        lignes.append(f"DÉCOLLAGE {_heure(d['t'])} (course dès {_heure(d['t_debut_course'])}) : route {d['route']}°, "
                      f"vitesse sol {d['vs_sol']} kt" + _lieu(d))
    for x in resultat["atterrissages"]:
        marques = ", ".join(m for m, v in (("violent", x["violent"]), ("crash", x["crash"])) if v)
        lignes.append(f"ATTERRISSAGE {_heure(x['t'])} [{x['type']}{', ' + marques if marques else ''}] : {x['vz_contact']} ft/min, "
                      f"g {x['g']} (max 1 s {x['g_max_1s']}), route {x['route']}°, vitesse sol {x['vs_sol']} kt, "
                      f"{x['rebonds']} rebond(s)" + _lieu(x))
    lignes.append("phases : " + " | ".join(f"{p['phase']} {_heure(p['debut'])}–{_heure(p['fin'])}" for p in resultat["phases"]))
    return "\n".join(lignes)


def charger_fichier(chemin: Path) -> list[dict]:
    ouvrir = gzip.open if chemin.suffix == ".gz" else open
    with ouvrir(chemin, "rt", encoding="utf-8") as fichier:
        vol = json.load(fichier)
    return [e for n in sorted(vol["lots"], key=int) for e in vol["lots"][n]["echantillons"]]


def main(argv=None) -> int:
    analyseur = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    analyseur.add_argument("--tout", action="store_true", help="recalcule toutes les analyses, même à jour")
    analyseur.add_argument("--fichier", type=Path, help="rapport d'un vol enregistré, sans toucher à la base")
    analyseur.add_argument("--uuid", help="rapport d'un vol de la base")
    arguments = analyseur.parse_args(argv)

    if arguments.fichier:
        print(rapport(traitement.analyser_et_situer(charger_fichier(arguments.fichier))))
        return 0
    stockage.initialiser(configuration.BASE)
    connexion = stockage.ouvrir(configuration.BASE)
    try:
        if arguments.uuid:
            vol = stockage.detail(connexion, arguments.uuid)
            if vol is None or vol["analyse"] is None:
                print("vol ou analyse introuvable", file=sys.stderr)
                return 1
            if vol["analyse"]["erreur"]:
                print("analyse en erreur :\n" + vol["analyse"]["erreur"], file=sys.stderr)
                return 1
            print(rapport(vol["analyse"]["resultat"]))
            return 0
        reussies, echecs = traitement.reanalyser(connexion, arguments.tout)
        print(f"analyses recalculées : {reussies} réussie(s), {echecs} en échec")
        return 1 if echecs else 0
    finally:
        connexion.close()


if __name__ == "__main__":
    raise SystemExit(main())
