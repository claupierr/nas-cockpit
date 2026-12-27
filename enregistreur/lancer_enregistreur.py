"""Enregistreur Cockpit : lit MSFS 2024 par SimConnect et envoie les vols au serveur Cockpit.

    python lancer_enregistreur.py                   # enregistre (adresse de Cockpit dans .env, à côté de ce fichier)
    python lancer_enregistreur.py --simule          # sans MSFS : rejoue un vol fictif de ~80 s (essai du circuit)
    python lancer_enregistreur.py --url http://192.168.1.20:8102   # autre adresse pour cet essai

Se lance avant ou après MSFS : tant que le simulateur est absent, il réessaie sans bruit. Ctrl+C l'arrête
proprement (le vol en cours est clos et ce qui reste est renvoyé au prochain lancement).
"""

from __future__ import annotations

import argparse
import sys
import threading
from dataclasses import replace
from pathlib import Path

RACINE = Path(__file__).resolve().parent


def main(argv=None) -> int:
    analyseur = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    analyseur.add_argument("--env", type=Path, default=RACINE / ".env", help="fichier de réglages (défaut : .env ici)")
    analyseur.add_argument("--url", help="adresse du serveur, prioritaire sur le .env")
    analyseur.add_argument("--simule", action="store_true", help="faux simulateur : un vol fictif, sans MSFS")
    analyseur.add_argument("--verbeux", action="store_true", help="journal détaillé (chaque requête)")
    arguments = analyseur.parse_args(argv)

    from cockpit_enr import VERSION, journal as module_journal, liaison
    from cockpit_enr.boucle import Enregistreur
    from cockpit_enr.config import ErreurConfiguration, charger
    from cockpit_enr.envoi import Expediteur, FilExpedition
    from cockpit_enr.horloge import Horloge
    from cockpit_enr.instance import DejaLance, verrouiller
    from cockpit_enr.simulateur import ErreurInstallation, SimulateurMSFS
    from cockpit_enr.tampon import Tampon

    try:
        config = charger(arguments.env)
    except ErreurConfiguration as erreur:
        print(f"Réglages invalides : {erreur}", file=sys.stderr)
        return 2
    if arguments.url:
        config = replace(config, url=arguments.url.rstrip("/"))

    journal = module_journal.configurer(config.dossier_journal, arguments.verbeux)
    # un seul enregistreur à la fois : sinon chaque vol part deux fois, et le second prendrait le vol en cours du premier
    # pour un orphelin. Le verrou est pris AVANT de toucher au tampon et gardé jusqu'à la fin du programme.
    try:
        verrou = verrouiller(config.dossier_tampon)
    except DejaLance:
        journal.error("Un enregistreur tourne déjà (fenêtre « Cockpit - Enregistreur ») : celui-ci s'arrête, "
                      "les vols sont enregistrés par l'autre.")
        return 4
    journal.info("enregistreur Cockpit %s ; site : %s ; tampon : %s", VERSION, config.url, config.dossier_tampon)
    config = liaison.configurer(config, arguments.env.resolve().parent, journal)

    tampon = Tampon(config.dossier_tampon, journal)
    tampon.recuperer_orphelins()
    horloge = Horloge()
    if arguments.simule:
        from outils.faux_simulateur import SimulateurScenario, vol_court
        arret = threading.Event()

        def creer():
            return SimulateurScenario(horloge, vol_court(), apres="arret", arret=arret)
    else:
        arret = threading.Event()

        def creer():
            return SimulateurMSFS(horloge, journal)

    expediteur = Expediteur(tampon, config.url, config.envoi_delai_s, journal)
    fil = FilExpedition(expediteur, config.envoi_intervalle_s)
    fil.start()
    enregistreur = Enregistreur(config, tampon, creer, horloge, journal)
    code = 0
    try:
        enregistreur.executer(arret)
    except KeyboardInterrupt:
        journal.info("arrêt demandé")
    except ErreurInstallation as erreur:
        journal.error("%s", erreur)
        code = 3
    finally:
        fil.arreter()
        fil.join(timeout=15.0)  # laisse finir un envoi en cours avant la vidange finale
        if fil.vider(15.0):
            journal.info("tout est envoyé à Cockpit")
        else:
            journal.warning("des données restent dans %s : elles seront envoyées au prochain lancement",
                            config.dossier_tampon)
    verrou.close()                      # rend le verrou (le système le rendrait aussi à la sortie)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
