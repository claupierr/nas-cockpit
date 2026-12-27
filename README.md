# Cockpit

**Le carnet de vol de Microsoft Flight Simulator 2024, chez vous.** Un petit programme enregistre vos vols sur le PC de jeu ; un site, sur
la machine de votre choix, en fait un carnet : carte de tous les vols, décollages et atterrissages analysés, vue 3D, statistiques.

![Un vol : trace, profil et atterrissages](docs/vol.png)

- Taux vertical et g au toucher, distance au seuil, écart à l'axe, piste reconnue : l'enregistreur lit le simulateur environ 37 fois par
  seconde près du sol.
- Rien ne se perd : si le site est éteint pendant un vol, l'enregistreur le garde et l'envoie plus tard.
- Vos données restent chez vous : ni compte, ni abonnement. Interface en français, sur ordinateur et téléphone.

> ⚠️ **Cockpit n'a pas de mot de passe** : quiconque atteint l'adresse peut voir, ajouter et supprimer des vols. Gardez-le sur un réseau
> local de confiance ou derrière un VPN (Tailscale, WireGuard…). **Ne l'exposez jamais sur Internet.**

## Démarrer

### 1. Le site

Sur un serveur domestique, un NAS, un mini-PC, ou le PC de jeu lui-même, avec [Docker](https://docs.docker.com/get-docker/) et Git :

```bash
git clone https://github.com/claupierr/nas-cockpit.git cockpit
cd cockpit
docker compose up -d
```

Ouvrez **http://localhost:8102**, ou `http://adresse-du-serveur:8102` depuis un autre appareil.

### 2. Les aéroports

Molette en haut à droite → **Aéroports** → « Mettre à jour ». Cockpit télécharge la base libre OurAirports (≈ 17 Mo) et saura nommer les
aéroports et les pistes. Sans elle, tout marche, mais les vols n'ont pas de noms de lieux.

### 3. L'enregistreur, sur le PC de jeu

Ouvrez le site **depuis le PC de jeu**, puis molette → **Enregistreur Windows**. La page guide pas à pas : installer Python, télécharger
l'enregistreur (déjà réglé sur l'adresse du site), double-cliquer. Une ligne passe au vert quand la liaison est établie.

Volez : le vol apparaît dans le Carnet une fois terminé.

![Carnet : tous les vols sur une carte](docs/carnet.png)

## Ce que l'on peut faire

| Page | Contenu |
|---|---|
| **Carnet** | toutes les traces, à plat ou sur un globe ; filtres par période, distance et avion ; table et cumuls de ce qui est visible |
| **Vol** | trace colorée par altitude, vitesse, taux vertical ou g ; profil avec le terrain survolé ; vue 3D ; fiche de chaque décollage et atterrissage, jusqu'au détail du toucher |
| **Tableau de bord** | heures, distances et atterrissages ; évolution, comparaison des années, avions, aéroports, qualité des atterrissages |
| **Paramètres** | aéroports, guide et réglages de l'enregistreur, compte FsHub, fonctionnement du site |

## Réglages

Tout se fait dans **Paramètres** :

| Onglet | Réglages | Pris en compte |
|---|---|---|
| Aéroports | mise à jour d'OurAirports | à la fin de la mise à jour |
| Enregistreur Windows | seuils des mesures rapides, pause qui termine un vol, envois | au prochain lancement de l'enregistreur |
| FsHub | clé du compte, import des anciens vols | aussitôt |
| Application | clôture d'un vol interrompu, taille maximale d'un envoi | aussitôt |

Le **port** se change dans `docker-compose.yml` (téléchargez ensuite l'enregistreur de nouveau, ou corrigez l'adresse dans son `.env`).
Côté serveur, le fichier `.env` est facultatif : il ne sert qu'à déplacer les données (`.env.example`).

## Mettre à jour, sauvegarder

```bash
git pull && docker compose up -d --build                      # mettre à jour ; la page Enregistreur dit s'il faut le télécharger de nouveau
docker compose exec cockpit python serveur/sauvegarde.py      # copie vérifiée et compressée de la base, 5 dernières gardées
docker compose cp cockpit:/app/data ./copie-cockpit           # emporter toutes les données (la clé FsHub comprise)
```

Les données sont dans le volume Docker `donnees`. ⚠️ `docker compose down -v` l'efface ; `docker compose down` le garde.

## Reprendre son historique FsHub (facultatif)

Si vous utilisez [FsHub](https://fshub.io), Cockpit peut ajouter vos anciens vols au carnet :

1. sur FsHub, créez une clé personnelle (Settings → [Integrations](https://fshub.io/settings/integrations)) ;
2. dans Cockpit, **Paramètres → FsHub** : collez-la, puis « Vérifier et enregistrer la clé » ;
3. « Importer mes vols ». Comptez une seconde environ par vol la première fois ; ensuite, seuls les nouveaux sont ajoutés.

Un vol que Cockpit a déjà enregistré au même moment n'est pas importé, un vol que vous avez supprimé ne revient pas. Une fois
l'enregistreur de Cockpit en service, vous pouvez arrêter FsHub. FsHub ne donne que la position : ces vols n'ont ni altitude, ni
phases, ni courbe de g.

## Installer le site sans Docker

Python 3.12 ou plus récent (essayé sous Linux, avec Python 3.12 et 3.14). Sous Ubuntu et Debian, installez d'abord
`sudo apt install python3-venv`.

```bash
git clone https://github.com/claupierr/nas-cockpit.git cockpit && cd cockpit
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn principal:app --app-dir serveur --host 0.0.0.0 --port 8102
```

`--host 0.0.0.0` ouvre le site au réseau, ce qu'il faut pour que le PC de jeu l'atteigne.

<details>
<summary>Lancer Cockpit au démarrage de Linux, avec systemd</summary>

Le dossier `systemd/` contient le service, durci (système en lecture seule sauf les données), et une sauvegarde chaque jeudi. Les
chemins y sont ceux du serveur de l'auteur ; ces commandes les adaptent. Le projet doit être hors de `/home`, que le service ne voit
pas : par exemple `/opt/cockpit`.

```bash
cd /opt/cockpit && mkdir -p data
for u in cockpit-web.service cockpit-sauvegarde.service cockpit-sauvegarde.timer; do
  sed -e "s#/srv/data/server/cockpit#$PWD#g" -e "s#/opt/miniconda3/bin/python#$PWD/.venv/bin/python#" -e '/^RequiresMountsFor=/d' \
      -e "s#^User=.*#User=$(id -un)#" -e "s#^Group=.*#Group=$(id -gn)#" systemd/$u | sudo tee /etc/systemd/system/$u > /dev/null
done
sudo systemctl daemon-reload && sudo systemctl enable --now cockpit-web cockpit-sauvegarde.timer
curl -s http://localhost:8102/sante        # ok
```
</details>

## Vie privée

- **L'enregistreur** ne lit que le simulateur et n'écrit qu'à votre site. Au premier lancement, il installe la bibliothèque SimConnect
  depuis PyPI, dans son propre dossier.
- **Le serveur** ne contacte qu'OurAirports, et FsHub si vous y reliez votre compte, toujours à votre demande. La
  clé FsHub reste sur le serveur, dans un fichier lisible par lui seul ; elle n'est jamais renvoyée au navigateur.
- **Votre navigateur** demande les images des cartes à leurs fournisseurs, qui voient donc votre adresse IP et les zones affichées : IGN,
  OpenStreetMap, OpenTopoMap, EOX (Sentinel-2), Mapterhorn et AWS (relief). Ces services ont leurs propres conditions d'utilisation.

## Contribuer

```
PC Windows (MSFS 2024)                          Serveur (port 8102)
┌─────────────────────────────┐                 ┌──────────────────────────────────────────┐
│ enregistreur/ (Python)      │  HTTP (JSON)    │ serveur/ : réception → SQLite → analyse  │
│ SimConnect, 1 à ≈ 37 Hz     │ ──────────────► │ web/ : Carnet · Vol · Tableau de bord ·  │
│ tampon sur disque et renvoi │                 │        Paramètres                        │
└─────────────────────────────┘                 └──────────────────────────────────────────┘
```

L'enregistreur transmet des mesures brutes ; toutes les décisions (décollage, atterrissage, phases) sont prises par le serveur, qui peut
donc refaire ses analyses. Serveur en Python (FastAPI, SQLite), pages en JavaScript natif : ni framework, ni étape de construction. Le
code, les commentaires et la documentation sont en français.

```
enregistreur/   cockpit_enr/ (programme) · outils/ (faux simulateur, faux serveur) · tests/
serveur/        principal.py (point d'entrée) · api/ (routes) · analyse/ · stockage/ (SQLite) · sources/ (OurAirports, FsHub)
web/            pages, css/app.css, js/ : noyau/ · donnees/ (calculs purs) · rendu/ · gestes/ · pages/ ; vendor/ (MapLibre GL)
tests/          serveur et pages, vols réels (donnees/), calculs JavaScript (js/)
```

```bash
.venv/bin/pip install httpx websockets
COCKPIT_TESTS_RAPIDES=1 .venv/bin/python -m unittest discover -s tests     # sans navigateur
.venv/bin/python -m unittest discover -s tests                             # complète : pages dans Firefox, calculs avec Deno, s'ils sont installés
(cd enregistreur && ../.venv/bin/python -m unittest discover -s tests)     # l'enregistreur se teste sous Linux, sans MSFS
python lancer_enregistreur.py --simule                                     # depuis enregistreur/ : un vol fictif de 80 s vers votre site
```

Le format d'échange entre l'enregistreur et le site est vérifié par `tests/test_contrat.py` ; les règles d'analyse sont décrites en tête de
`serveur/analyse/__init__.py`.

## Licence

[MIT](LICENSE). MapLibre GL JS, fourni dans `web/vendor/`, est sous [licence BSD](web/vendor/maplibre-gl/LICENSE.txt) ; les données
d'OurAirports sont dans le domaine public. Projet personnel, sans lien avec Microsoft, Asobo Studio ni FsHub.
