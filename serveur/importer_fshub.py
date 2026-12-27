"""Import de l'historique FsHub en ligne de commande : téléchargement dans un cache disque, rapport hors ligne, reconstruction complète.
Pour un usage normal, la page Paramètres, onglet FsHub, suffit (sources/fshub/mise_a_jour.py : elle n'ajoute que les vols manquants).

    python serveur/importer_fshub.py telecharger                    # liste des vols et trace de chacun, mise en cache (reprenable)
    python serveur/importer_fshub.py rapport                        # analyse hors ligne du cache : vols sans trace, sans départ, sauts
    python serveur/importer_fshub.py importer --simuler             # ce que l'import créerait, sans toucher à la base
    python serveur/importer_fshub.py importer                       # import dans la base (sauvegardée avant), idempotent

Le jeton FsHub (https://fshub.io/settings/integrations) est lu dans la variable d'environnement FSHUB_TOKEN, sinon demandé à
l'écran sans être affiché. Il n'est jamais passé en argument (visible dans `ps`), ni écrit sur le disque par cette
commande, ni affiché.
Cache : `data/fshub/` (vols.json, geo/<id>.json) ; hors dépôt Git (`.gitignore`).
"""

import argparse
import getpass
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import configuration  # noqa: E402
from sources.fshub import traces as fshub_traces  # noqa: E402
from sources import ourairports  # noqa: E402
from sources.fshub import client as source_fshub  # noqa: E402
from sources.fshub.importation import PIECE_MIN_S_DEFAUT, chevauchements, construire_tout, sauvegarder_avant  # noqa: E402,F401
import stockage  # noqa: E402

DOSSIER_DEFAUT = configuration.FSHUB


def lire_jeton() -> str:
    jeton = os.environ.get("FSHUB_TOKEN", "").strip()
    if not jeton:
        if not sys.stdin.isatty():
            sys.exit("Jeton FsHub absent : variable FSHUB_TOKEN, ou lancer ce script dans un terminal (saisie masquée).")
        jeton = getpass.getpass("Jeton FsHub (X-Pilot-Token, la saisie n'est pas affichée) : ").strip()
    if not jeton:
        sys.exit("Jeton FsHub vide.")
    return jeton


def commande_telecharger(args) -> None:
    client = source_fshub.Client(lire_jeton(), pause_s=args.pause)
    cache = source_fshub.Cache(args.dossier)
    pilote = args.pilote
    if pilote is None:
        utilisateur = client.utilisateur()
        pilote = utilisateur["id"]
        print(f"Pilote : {utilisateur.get('name', '')} (id {pilote})")
    try:
        bilan = source_fshub.telecharger(client, cache, pilote, args.max)
    except source_fshub.ErreurFsHub as erreur:
        sys.exit(f"Arrêt : {erreur}\nCe qui est déjà en cache n'est pas perdu : relancer la même commande reprend là où elle s'est arrêtée.")
    print(f"\nTerminé : {bilan['vols']} vols listés, {bilan['sans_date']} sans date, {bilan['telechargees']} traces téléchargées, "
          f"{bilan['depuis_cache']} déjà en cache, {bilan['sans_trace']} sans trace ({client.requetes} requêtes). Cache : {cache.dossier}")


def analyse_vol(vol: dict, geo, piece_min_s: float) -> dict:
    pts = fshub_traces.points(geo)
    depart, arrivee = vol.get("departure") or {}, vol.get("arrival") or {}
    return {"id": vol["id"], "jour": (source_fshub.heure_du_vol(vol).strftime("%Y-%m-%d") if source_fshub.heure_du_vol(vol) else ""), "dep": depart.get("icao"), "arr": arrivee.get("icao"),
            "points": len(pts), "sauts": fshub_traces.sauts(pts), "troncons": fshub_traces.troncons(pts, vol.get("time"), piece_min_s), "trace_nm": fshub_traces.longueur_nm(pts),
            "declare_nm": (vol.get("distance") or {}).get("nm"), "duree_s": vol.get("time"),
            "ecarts": fshub_traces.resume_ecarts(pts), "avion": (vol.get("aircraft") or {}).get("icao_name")}


def commande_rapport(args) -> None:
    cache = source_fshub.Cache(args.dossier)
    vols = cache.lire_vols()
    analyses, sans_trace, manquants = [], 0, 0
    sans_date = [v for v in vols if not source_fshub.a_importer(v)]
    vols = [v for v in vols if source_fshub.a_importer(v)]
    for vol in vols:
        if not cache.a_la_trace(vol["id"]):
            manquants += 1
            continue
        geo = cache.lire_trace(vol["id"])
        if not fshub_traces.points(geo):
            sans_trace += 1
            continue
        analyses.append(analyse_vol(vol, geo, args.piece_min_s))
    sans_depart = [a for a in analyses if not a["dep"]]
    avec_sauts = [a for a in analyses if a["sauts"]]
    print(f"{len(sans_date)} vols sans date, non analysés")
    print(f"{len(vols)} vols en cache : {len(analyses)} avec trace, {sans_trace} sans trace (ne seront pas importés)"
          + (f", {manquants} dont la trace n'a pas été téléchargée" if manquants else ""))
    print(f"Sans aéroport de départ (commencent en l'air) : {len(sans_depart)} ; sans arrivée : {sum(1 for a in analyses if not a['arr'])}")
    print(f"Avec au moins un saut (déplacement isolé : au moins {fshub_traces.SAUT_MIN_KM:g} km et {fshub_traces.SAUT_RAPPORT:g} fois l'écart habituel) : "
          f"{len(avec_sauts)} (dont {sum(1 for a in avec_sauts if not a['dep'])} sans départ)")
    tous = [t for a in avec_sauts for t in a["troncons"]]
    print(f"Découpés aux sauts : {len(avec_sauts)} vols → {len(tous)} tronçons : "
          + ", ".join(f"{sum(1 for t in tous if t['statut'] == s)} {nom}" for s, nom in (("garde", "retenus"), ("court", f"trop courts (< {args.piece_min_s:g} s)"), ("fantome", "fantômes (à l'arrêt)"))))
    if analyses:
        medianes = sorted(a["ecarts"]["mediane_km"] for a in analyses)
        print(f"Écart médian entre points d'une trace : {medianes[len(medianes) // 2]:.2f} km "
              f"(de {medianes[0]:.2f} à {medianes[-1]:.2f} selon les vols)")
    suspects = sorted(avec_sauts, key=lambda a: -max(km for _, km in a["sauts"]))
    print(f"\n{'vol':>9} {'jour':10} {'dép':5} {'arr':5} {'pts':>5} {'sauts':>5} {'plus grand saut':>16} {'trace NM':>9} {'déclaré NM':>10} {'durée':>7}")
    for a in suspects[: None if args.tout else 40]:
        duree = f"{a['duree_s'] // 3600}h{a['duree_s'] % 3600 // 60:02d}" if isinstance(a["duree_s"], int) else "-"
        print(f"{a['id']:>9} {a['jour'] or '-':10} {a['dep'] or '-':5} {a['arr'] or '-':5} {a['points']:>5} {len(a['sauts']):>5} "
              f"{max(km for _, km in a['sauts']):>13.0f} km {a['trace_nm']:>9.0f} {a['declare_nm'] if a['declare_nm'] is not None else '-':>10} {duree:>7}")
    if len(suspects) > 40 and not args.tout:
        print(f"… {len(suspects) - 40} autres (--tout pour tout voir)")
    if args.decoupe:
        print("\nDécoupe proposée (tronçon : points, durée estimée, longueur, vitesse moyenne, statut) :")
        for a in sorted(avec_sauts, key=lambda a: a["jour"]):
            print(f"  vol {a['id']} {a['jour']} {a['dep'] or '-'}→{a['arr'] or '-'} ({a['points']} points)")
            for k, t in enumerate(a["troncons"], 1):
                vit = f"{t['vitesse_kt']:.0f} kt" if t["vitesse_kt"] is not None else "-"
                print(f"      {k}. pts {t['debut']}-{t['fin']:<4} {t['n']:>3} pts {t['duree_s']:>5.0f} s {t['longueur_km']:>7.1f} km {vit:>7}  {t['statut']}")


def commande_importer(args) -> None:
    cache = source_fshub.Cache(args.dossier)
    try:
        base = ourairports.charger(configuration.OURAIRPORTS)
    except FileNotFoundError:
        base = None
        print(f"OurAirports absent ({configuration.OURAIRPORTS}) : import SANS aéroports ni pistes. Pour les avoir : python serveur/ourairports.py telecharger, puis relancer l'import.")
    produits, bilan = construire_tout(cache, args.piece_min_s, base)
    print(f"{bilan['fshub']} vols FsHub avec trace ({bilan['sans_date']} sans date, {bilan['sans_trace']} sans trace) "
          f"→ {bilan['vols']} vols Cockpit : {bilan['decoupes']} vols FsHub découpés aux sauts, "
          f"{bilan['fantomes']} tronçons fantômes écartés, {bilan['fragments']} fragments (< {args.piece_min_s:g} s) gardés")
    dates = [v["debut_ms"] for _, vols in produits for v in vols]
    if dates:
        print(f"Du {datetime.fromtimestamp(min(dates) / 1000):%d/%m/%Y} au {datetime.fromtimestamp(max(dates) / 1000):%d/%m/%Y}")
    base = args.base
    if not base.is_file():
        sys.exit(f"Base introuvable : {base}")
    connexion = stockage.ouvrir(base)
    try:
        doubles = chevauchements(connexion, produits)            # vols déjà enregistrés par Cockpit : écartés, comme dans la page
        ecartes = {fshub_id for _, fshub_id in doubles}
        print(f"Vols FsHub écartés, déjà enregistrés par Cockpit au même moment : {len(ecartes)}")
        for uuid, fshub_id in doubles[:10]:
            print(f"   le vol FsHub {fshub_id} chevauche le vol Cockpit {uuid[:8]}")
        produits = [(fshub_id, vols) for fshub_id, vols in produits if fshub_id not in ecartes]
        if args.simuler:
            print("Simulation : rien n'a été écrit.")
            return
        stockage.initialiser(base)
        copie = sauvegarder_avant(base)
        print(f"Base sauvegardée : {copie.name} ({copie.stat().st_size / 1e6:.1f} Mo)")
        supprimes = crees = 0
        for n, (fshub_id, vols) in enumerate(produits, 1):
            s, c = stockage.importer_vols(connexion, fshub_id, vols)
            supprimes, crees = supprimes + s, crees + c
            if n % 100 == 0:
                print(f"  {n}/{len(produits)} vols FsHub")
        print(f"Terminé : {crees} vols créés ({supprimes} remplacés). Les pages relisent la base à chaque chargement ; le service n'a pas besoin de redémarrer pour ces données, "
              "seulement pour charger une nouvelle version du code.")
    finally:
        connexion.close()


def main(argv=None) -> None:
    parseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parseur.add_argument("--dossier", type=Path, default=DOSSIER_DEFAUT, help="cache (défaut : data/fshub)")
    sous = parseur.add_subparsers(dest="commande", required=True)
    t = sous.add_parser("telecharger", help="liste des vols et traces, mises en cache")
    t.add_argument("--pilote", type=int, help="identifiant du pilote FsHub (défaut : titulaire du jeton)")
    t.add_argument("--max", type=int, help="ne traiter que les N premiers vols (essai)")
    t.add_argument("--pause", type=float, default=0.4, help="pause entre requêtes, en secondes (défaut 0,4)")
    t.set_defaults(fonction=commande_telecharger)
    r = sous.add_parser("rapport", help="analyse hors ligne du cache")
    r.add_argument("--piece-min-s", type=float, default=PIECE_MIN_S_DEFAUT, help="durée sous laquelle un tronçon est « trop court » (défaut 120)")
    r.add_argument("--decoupe", action="store_true", help="détailler la découpe proposée vol par vol")
    r.add_argument("--tout", action="store_true", help="lister tous les vols suspects")
    r.set_defaults(fonction=commande_rapport)
    i = sous.add_parser("importer", help="importer le cache dans la base de Cockpit")
    i.add_argument("--base", type=Path, default=configuration.BASE, help="base de Cockpit (défaut : celle du service)")
    i.add_argument("--simuler", action="store_true", help="ne rien écrire : seulement le bilan")
    i.add_argument("--piece-min-s", type=float, default=PIECE_MIN_S_DEFAUT, help="sous cette durée, un tronçon est marqué « fragment » (défaut 120)")
    i.set_defaults(fonction=commande_importer)
    args = parseur.parse_args(argv)
    args.fonction(args)


if __name__ == "__main__":
    main()
