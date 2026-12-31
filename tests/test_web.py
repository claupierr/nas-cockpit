"""Pages web : cohérence statique, logique JavaScript (Deno) et essai réel dans Firefox sans fenêtre.

Trois niveaux, du plus léger au plus complet ; chacun est ignoré (et non réussi à tort) si son outil manque :
  - statique : toute référence d'une page HTML ou d'un module JS pointe vers un fichier qui existe, un import nommé
    existe bien dans le module visé, aucun script ni gestionnaire en ligne (la CSP les refuserait) ;
  - Deno     : `deno test` sur tests/js/ (format, échelles, palette, agrégats, polyligne) et lecture de chaque module ;
  - Firefox  : un vrai serveur chargé de vols réels, les trois pages ouvertes en bureau et en téléphone (WebDriver BiDi,
    tests/navigateur.py) : aucune erreur JavaScript, contenu présent, aucun défilement horizontal de la page.
"""

import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

from aides import F18_VOL, RACINE, sessions_f18

from sources.fshub import construction as fshub_import
import reglages
from reglages_application import BORNES_APPLICATION, BORNES_ENREGISTREUR
import stockage
from test_fshub_import import geo, ligne, vol as vol_fshub

WEB = RACINE / "web"
HTML = sorted(WEB.glob("*.html"))
JS = sorted((WEB / "js").rglob("*.js"))          # modules rangés par rôle : noyau, donnees, rendu, gestes, pages
DENO = shutil.which("deno") or (str(Path.home() / ".deno/bin/deno") if (Path.home() / ".deno/bin/deno").exists() else None)


def exports(source: str) -> set[str]:
    noms = set(re.findall(r"^export\s+(?:async\s+)?(?:function\*?|class)\s+([A-Za-z_$][\w$]*)", source, re.M))
    for declaration in re.findall(r"^export\s+(?:const|let|var)\s+([^\n]*)", source, re.M):
        # tous les déclarateurs de premier niveau : « export const A = 1, B = 2; » exporte A et B
        niveau, courant, morceaux = 0, "", []
        for c in declaration:
            niveau += c in "([{"
            niveau -= c in ")]}"
            if c == "," and niveau == 0:
                morceaux.append(courant)
                courant = ""
            else:
                courant += c
        morceaux.append(courant)
        noms |= {m.group(1) for x in morceaux if (m := re.match(r"\s*([A-Za-z_$][\w$]*)\s*(?:=|;|$)", x))}
    for groupe in re.findall(r"^export\s*\{([^}]*)\}", source, re.M):
        noms |= {n.split(" as ")[-1].strip() for n in groupe.split(",") if n.strip()}
    return noms


class TestStatique(unittest.TestCase):
    def test_pages_et_modules_presents(self):
        self.assertEqual({p.name for p in HTML}, {"index.html", "vol.html", "tableau.html", "parametres.html"})
        self.assertGreaterEqual(len(JS), 12)

    def test_references_des_pages_html(self):
        for page in HTML:
            texte = page.read_text(encoding="utf-8")
            with self.subTest(page=page.name):
                self.assertIn('lang="fr"', texte)
                self.assertRegex(texte, r"<title>[^<]+</title>")
                self.assertIn('name="viewport"', texte)
                for cible in re.findall(r'(?:src|href)="([^"]+)"', texte):
                    if cible.startswith(("http:", "https:", "#", "data:")):
                        continue
                    chemin = (WEB / cible.split("?")[0].split("#")[0]).resolve()
                    self.assertTrue(chemin.exists() or cible in ("./",), f"{page.name} : {cible} introuvable")

    def test_pas_de_script_ni_de_gestionnaire_en_ligne(self):
        """La politique de sécurité n'autorise que les scripts du site : un script en ligne ne s'exécuterait pas."""
        for page in HTML:
            texte = page.read_text(encoding="utf-8")
            with self.subTest(page=page.name):
                self.assertNotRegex(texte, r"<script(?![^>]*\bsrc=)[^>]*>", "script en ligne")
                self.assertNotRegex(texte, r"\son[a-z]+\s*=", "gestionnaire d'événement en ligne")

    def test_ondulations_meme_liste_en_css_et_en_js(self):
        """L'ondulation (dom.js) ne s'affiche bien que sur un élément en position relative, débordement coupé : règle :where(…) de app.css."""
        source = (WEB / "js" / "noyau" / "dom.js").read_text(encoding="utf-8")
        js = re.search(r"const ONDULABLES = ((?:'[^']*'\s*\+?\s*)+);", source).group(1)
        liste_js = {x.strip() for x in "".join(re.findall(r"'([^']*)'", js)).split(",") if x.strip()}
        css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
        liste_css = set()
        for groupe in re.findall(r":where\(([^)]*)\)\s*\{\s*position: relative; overflow: hidden;", css):
            liste_css |= {x.strip() for x in groupe.split(",") if x.strip()}
        self.assertEqual(liste_js, liste_css)

    def test_imports_des_modules_javascript(self):
        sources = {p.resolve(): p.read_text(encoding="utf-8") for p in JS}
        for chemin, source in sources.items():
            nom = chemin.relative_to((WEB / "js").resolve())
            for noms, cible in re.findall(r"^import\s+(?:\{([^}]*)\}\s+from\s+)?['\"]([^'\"]+)['\"]", source, re.M):
                with self.subTest(module=str(nom), importe=cible):
                    self.assertTrue(cible.startswith(("./", "../")), f"import non relatif : {cible}")
                    destination = (chemin.parent / cible).resolve()
                    self.assertIn(destination, sources, f"{nom} importe {cible}, introuvable")
                    disponibles = exports(sources[destination])
                    for demande in (n.split(" as ")[0].strip() for n in noms.split(",") if n.strip()):
                        self.assertIn(demande, disponibles, f"{nom} importe {demande}, que {destination} n'exporte pas")

    def test_pages_chargent_un_module_qui_existe(self):
        for page in HTML:
            texte = page.read_text(encoding="utf-8")
            modules = re.findall(r'<script type="module" src="([^"]+)"', texte)
            with self.subTest(page=page.name):
                self.assertEqual(len(modules), 1)
                self.assertTrue((WEB / modules[0]).exists())

    def test_aucune_ressource_externe_dans_le_css(self):
        css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
        self.assertNotRegex(css, r"url\(\s*['\"]?https?:", "le CSS charge une ressource extérieure")
        self.assertNotIn("@import", css)


class TestCoherenceClientServeur(unittest.TestCase):
    """Ce que le JavaScript propose, le serveur doit l'accepter (serveur/reglages.py) : sans cela, un réglage serait refusé en 422
    au premier clic. Lecture du code des pages par expressions régulières (les identifiants y sont écrits en clair)."""

    def source(self, nom):
        """Module des pages par son nom (« filtres.js ») ou son chemin (« pages/vol.js ») : les noms de fichiers sont uniques."""
        trouves = [p for p in JS if p.as_posix().endswith("/" + nom)]
        self.assertEqual(len(trouves), 1, f"{nom} : {trouves}")
        return trouves[0].read_text(encoding="utf-8")

    def test_series_du_profil(self):
        """Les courbes proposées dans le profil (hors `profil: false`, la hauteur sol gardée pour la coloration) = celles qu'accepte le serveur."""
        lignes = re.findall(r"^\s*\{ cle: '(\w+)', nom: .*$", self.source("vol-etat.js"), re.M)
        toutes = re.findall(r"^\s*(\{ cle: '\w+', nom: .*)$", self.source("vol-etat.js"), re.M)
        cles = [re.match(r"\{ cle: '(\w+)'", x).group(1) for x in toutes if "profil: false" not in x]
        self.assertGreaterEqual(len(lignes), 6)
        self.assertEqual(set(cles), set(reglages.SERIES_PROFIL))
        self.assertIn("terrain", cles)
        self.assertNotIn("alt_sol", cles, "la hauteur sol n'est plus une courbe du profil")

    def test_variables_de_coloration(self):
        source = self.source("coloration.js")
        cles = [c for c in re.findall(r"\{ cle: '(\w+)', libelle: ", source) if c != "aucune"]
        self.assertGreaterEqual(len(cles), 5)
        for cle in cles:
            with self.subTest(cle=cle):
                self.assertIn(cle, reglages.COLORATIONS)
                reglages.verifier("vol", {**reglages.REGLAGES_DEFAUT["vol"], "couleur": cle, "paliers": {cle: [1, 2]}})

    def test_teintes_des_paliers(self):
        teintes = re.findall(r"\['(#[0-9A-F]{6})', '[^']+'\]", self.source("coloration.js"))
        self.assertEqual(sorted(teintes), sorted(reglages.TEINTES_PALIERS))

    def test_periodes_et_cartes(self):
        self.assertEqual(re.findall(r"^  '(\w+)': \{ (?:jours|mois): ", self.source("filtres.js"), re.M), list(reglages.GLISSANTES))
        self.assertEqual(re.findall(r"SEUILS_DISTANCE = \[([^\]]+)\]", self.source("filtres.js"))[0], ", ".join(map(str, reglages.SEUILS_DISTANCE)))
        self.assertEqual(re.findall(r"\{ id: '(\w+)', libelle: '[^']+', mois:", self.source("tableau-etat.js")), list(reglages.PERIODES_TABLEAU))
        self.assertEqual(sorted(set(re.findall(r"carte\('(\w+)', '", "".join(p.read_text(encoding="utf-8") for p in JS if p.name.startswith("tableau-"))))), sorted(reglages.CARTES_TABLEAU))
        self.assertEqual(re.findall(r"const CARTES = \[([^\]]+)\]", self.source("tableau-etat.js"))[0].replace("'", "").replace(" ", "").split(","), list(reglages.CARTES_TABLEAU))

    def test_metriques_et_types_du_tableau(self):
        metriques = re.search(r"const METRIQUES = \{(.*?)\n\};", self.source("tableau-etat.js"), re.S).group(1)
        self.assertEqual(re.findall(r"^  (\w+): \{", metriques, re.M), list(reglages.METRIQUES_TABLEAU))
        self.assertEqual(re.findall(r"JOURS_MIN = (\d+), JOURS_MAX = (\d+)", self.source("evolution.js")), [tuple(map(str, reglages.EVOLUTION_JOURS))])
        self.assertIn(f"JOURS_COMPARAISON_MIN = {reglages.COMPARAISON_JOURS_MIN};", self.source("evolution.js"))
        import aeronefs
        self.assertEqual(reglages.TYPES_AERONEFS, tuple(t[0] for t in aeronefs.TYPES))

    def test_exageration_du_relief(self):
        """Bornes et pas du curseur « x3D » (vol-3d.js) = ceux qu'accepte le serveur."""
        bornes = re.search(r"EXAGERATION = \{ min: ([\d.]+), max: ([\d.]+), pas: ([\d.]+) \}", self.source("vol-3d.js"))
        self.assertIsNotNone(bornes)
        self.assertEqual(tuple(float(x) for x in bornes.groups()), tuple(float(x) for x in reglages.EXAGERATION))

    def test_fond_relief_et_sa_configuration(self):
        """Fonds Relief et Pente : mêmes identifiants et bornes que le serveur ; palettes et ombrage dans config/relief.js seulement."""
        config = self.source("config/relief.js")
        self.assertEqual(tuple(re.findall(r"^  id: '(\w+)'", config, re.M)), reglages.FONDS_VOL_SEULS)
        bornes = re.findall(r"bornes: \{ min: (\d+), max: (\d+),( exclus: true,)? nombreMin: (\d+), nombreMax: (\d+) \}", config)
        self.assertEqual([(int(a), int(b), bool(e), (int(c), int(d))) for a, b, e, c, d in bornes],
                         [(x["min"], x["max"], x["exclus"], x["nombre"]) for x in reglages.BORNES_RELIEF.values()])
        for nom in ("fond-relief.js", "panneau-relief.js", "rendu/relief.js", "pages/vol.js", "style-relief.js", "pente.js"):
            with self.subTest(module=nom):
                self.assertNotRegex(self.source(nom), r"#[0-9a-fA-F]{6}|rgba?\(\d", "couleur hors de la configuration")

    def test_reglages_de_fonctionnement(self):
        """Champs de la page Paramètres = clés, bornes et type (entier ou non) du serveur : ni réglage oublié, ni valeur refusée après coup."""
        source = self.source("config/application.js")
        def champs(nom):
            bloc = re.search(rf"export const {nom} = \[(.*?)\n\];", source, re.S).group(1)
            return {c: (float(a), float(b)) for c, a, b in re.findall(r"cle: '(\w+)', nom: '[^']+', unite: '[^']+', min: ([\d.]+), max: ([\d.]+), pas:", bloc)}
        for noms, bornes in ((("CHAMPS_APPLICATION",), BORNES_APPLICATION), (("CHAMPS_ENREGISTREUR", "CHAMPS_ENREGISTREUR_TECHNIQUES"), BORNES_ENREGISTREUR)):
            page = {}
            for nom in noms:
                page |= champs(nom)
            self.assertEqual(page, {cle: (float(a), float(b)) for cle, (_, a, b) in bornes.items()})

    def test_fonds_de_plan(self):
        ids = re.findall(r"^\s*(?:\{ )?id: '([\w-]+)', court:", self.source("fonds.js"), re.M)
        self.assertEqual(ids[:5], ["plan-ign", "photo-ign", "opentopomap", "osm", "sentinel"])      # même ordre que tracker
        for identifiant in ids:
            self.assertEqual(reglages.verifier("fond", identifiant), identifiant)
        self.assertEqual(reglages.verifier("fond", reglages.REGLAGES_DEFAUT["fond"]), "plan-ign")


@unittest.skipUnless(DENO, "Deno absent")
class TestDeno(unittest.TestCase):
    def test_valeurs_de_secours_egales_a_celles_du_serveur(self):
        """Si le serveur ne répond pas, la page marche avec reglages.js/DEFAUTS : ce doit être la même chose que le serveur."""
        resultat = subprocess.run([DENO, "eval", f"import('file://{WEB}/js/noyau/reglages.js').then((m) => console.log(JSON.stringify(m.DEFAUTS)))"],
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(json.loads(resultat.stdout), reglages.REGLAGES_DEFAUT)

    def test_logique_javascript(self):
        resultat = subprocess.run([DENO, "test", "--no-check", str(RACINE / "tests" / "js")], capture_output=True, text=True, timeout=180)
        self.assertEqual(resultat.returncode, 0, resultat.stdout + resultat.stderr)

    def test_chaque_module_se_lit_et_se_resout(self):
        """Erreur de syntaxe ou import introuvable : `deno check` les voit sans lancer la page."""
        resultat = subprocess.run([DENO, "check", "--no-lock", *map(str, JS)], capture_output=True, text=True, timeout=180)
        sortie = resultat.stdout + resultat.stderr
        self.assertEqual(resultat.returncode, 0, sortie)


try:
    from navigateur import Firefox, disponible
except ImportError:      # pragma: no cover - sans `websockets`
    disponible = lambda: False  # noqa: E731

# Suite rapide (≈ 70 s au lieu de ≈ 5 min) pendant un développement : COCKPIT_TESTS_RAPIDES=1 ignore les pages dans Firefox.
# La suite complète reste à passer avant chaque commit.
RAPIDE = os.environ.get("COCKPIT_TESTS_RAPIDES") == "1"


@unittest.skipIf(RAPIDE, "suite rapide (COCKPIT_TESTS_RAPIDES=1) : pages dans Firefox non essayées")
@unittest.skipUnless(disponible(), "Firefox ou websockets absent")
class TestPagesDansFirefox(unittest.TestCase):
    """Un seul Firefox pour toute la classe (son lancement coûte ≈ 9 s) ; chaque usage ouvre un onglet neuf (`self.onglet`), qui vaut
    un autre appareil : la page ne garde rien dans le navigateur hors de l'onglet."""
    firefox = None

    @classmethod
    def setUpClass(cls):
        from charger_demo import charger
        from serveur_reel import ServeurReel
        cls.serveur = ServeurReel().__enter__()
        cls.addClassCleanup(cls.serveur.__exit__, None, None, None)
        charger(cls.serveur.url)
        with urllib.request.urlopen(f"{cls.serveur.url}/api/vols") as reponse:
            cls.vols = json.load(reponse)["vols"]
        cls.avec_atterrissage = next(v["uuid"] for v in cls.vols if v.get("atterrissages"))
        cls.firefox = Firefox()
        cls.addClassCleanup(cls.firefox.fermer)

    def onglet(self, largeur: int = 1400, hauteur: int = 900):
        """Onglet neuf du Firefox partagé ; un Firefox arrêté en route est relancé (un plantage ne fait pas échouer les tests suivants)."""
        if self.firefox.processus.poll() is not None:
            type(self).firefox = Firefox()
            self.addClassCleanup(self.firefox.fermer)
        return self.firefox.onglet(largeur, hauteur)

    def setUp(self):
        """Le serveur de test est partagé : chaque test repart des réglages par défaut."""
        corps = json.dumps(reglages.REGLAGES_DEFAUT).encode()
        demande = urllib.request.Request(f"{self.serveur.url}/api/reglages", data=corps, method="PATCH", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(demande):
            pass

    def pages(self):
        base = self.serveur.url
        return {
            "vols": (f"{base}/?fond=aucun", "document.querySelectorAll('#table tbody tr[data-uuid]').length > 0"),
            "vol": (f"{base}/vol.html?id={self.avec_atterrissage}&fond=aucun", "document.querySelector('#toile canvas') && document.querySelector('.fiche')"),
            "tableau": (f"{base}/tableau.html", "document.querySelectorAll('.carte-tableau').length >= 4"),
            "parametres": (f"{base}/parametres.html", "document.querySelectorAll('#faits-aeroports div').length >= 3"),
        }

    DEBORDEMENT = "document.documentElement.scrollWidth - innerWidth"

    def parcourir(self, largeur, hauteur):
        with self.onglet(largeur, hauteur) as n:
            for nom, (url, attente) in self.pages().items():
                with self.subTest(page=nom, largeur=largeur):
                    n.aller(url, attendre=attente)
                    self.assertEqual(n.erreurs(), [], f"erreurs JavaScript sur {nom}")
                    self.assertIsNone(n.evaluer("document.querySelector('#message.erreur:popover-open')"), "message d'erreur affiché")
                    self.assertLessEqual(n.evaluer(self.DEBORDEMENT), 0, f"{nom} défile horizontalement à {largeur} px")

    def test_trois_pages_sur_ordinateur(self):
        self.parcourir(1400, 900)

    def test_trois_pages_sur_telephone(self):
        self.parcourir(390, 844)

    def test_page_vols_liste_et_cumuls(self):
        with self.onglet(1400, 900) as n:
            n.aller(self.pages()["vols"][0], attendre=self.pages()["vols"][1])
            reels = [v for v in self.vols if ((v.get("resume") or {}).get("duree_vol_s") or 0) > 0]
            self.assertEqual(n.evaluer("document.getElementById('kpi-vols').textContent"), str(len(reels)))
            self.assertEqual(n.evaluer("document.querySelectorAll('#table tbody tr[data-uuid]').length"), len(self.vols))
            self.assertEqual(n.evaluer("document.querySelectorAll('.maplibregl-canvas').length"), 1)
            self.assertEqual(n.erreurs(), [])

    def test_page_vol_et_fenetre_de_contact(self):
        base = self.serveur.url
        with self.onglet(1400, 900) as n:
            n.aller(f"{base}/vol.html?id={self.avec_atterrissage}&fond=aucun#atterrissage-0",
                    attendre="document.getElementById('fenetre-contact')?.open && document.querySelector('#toile-contact canvas')")
            self.assertEqual(n.evaluer("document.querySelectorAll('#valeurs-contact dd').length"), 5)
            self.assertEqual(n.evaluer("pageVol.contact.o.panneaux.length"), 3, "taux vertical, g, hauteur sol : plus d'assiette")
            texte = n.evaluer("document.getElementById('titre-contact').textContent")
            self.assertRegex(texte, r"^(Atterrissage|Posé-décollé|Rebond) de \d")
            self.assertRegex(n.evaluer("document.querySelector('#valeurs-contact dd').textContent"), r"ft/min")
            self.assertEqual(n.erreurs(), [])

    def serveur_base(self):
        import configuration
        return configuration.BASE

    def reglages_serveur(self):
        with urllib.request.urlopen(f"{self.serveur.url}/api/reglages") as reponse:
            return json.load(reponse)

    def attendre_serveur(self, condition, delai=10):
        """Les réglages partent au serveur 500 ms après le dernier changement : on attend qu'ils y soient."""
        limite = time.monotonic() + delai
        while time.monotonic() < limite:
            if condition(self.reglages_serveur()):
                return
            time.sleep(0.2)
        self.fail(f"réglage jamais arrivé au serveur : {self.reglages_serveur()}")

    # Hauteurs successives du bloc des fonds, image par image, jusqu'à ce que l'attribution du nouveau fond ait remplacé l'ancienne
    SUIVRE_BLOC = """(() => { const h = window.hauteurs = new Set(), attribution = document.querySelector('.maplibregl-ctrl-attrib');
        window.vides = 0;
        const image = () => { h.add(Math.round(document.querySelector('.boutons-fonds').getBoundingClientRect().bottom));
            window.vides += attribution.classList.contains('maplibregl-attrib-empty'); requestAnimationFrame(image); };
        image(); })()"""

    def test_fond_de_plan_regle_et_memorise_sur_le_serveur(self):
        """Choix du fond et réglages propres à ce fond : enregistrés sur le serveur, retrouvés sur un autre navigateur."""
        url = f"{self.serveur.url}/"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre="document.querySelectorAll('.boutons-fonds button').length > 0")
            self.assertEqual(n.evaluer("[...document.querySelectorAll('.boutons-fonds button')].map((b) => b.textContent || 'roue')"),
                             ["IGN", "Ortho", "Topo", "OSM", "SENT", "roue"])           # même ordre que tracker
            n.attendre("document.querySelector('.maplibregl-ctrl-attrib').textContent.includes('IGN')")
            n.evaluer(self.SUIVRE_BLOC)
            n.cliquer(".boutons-fonds button[title='Photographies aériennes IGN']")
            n.attendre("window.vides > 0 && !document.querySelector('.maplibregl-attrib-empty')", 10)
            self.assertEqual(n.evaluer("window.hauteurs.size"), 1, "le bloc des fonds saute quand le fond change")
            n.cliquer(".boutons-fonds .roue")
            n.attendre("document.querySelector('.reglages-fond p')")                                  # fenêtre ouverte avant d'y lire
            self.assertEqual(n.evaluer("document.querySelector('.reglages-fond p').firstChild.textContent"), "Photographies aériennes IGN")
            n.evaluer("""(() => { const c = document.querySelectorAll('.reglages-fond input[type=range]')[1];
                c.value = -0.5; c.dispatchEvent(new Event('input', { bubbles: true })); })()""")
            self.attendre_serveur(lambda r: r["fond"] == "photo-ign" and r["fonds_reglages"].get("photo-ign", {}).get("saturation") == -0.5)
            # un fond réel est chargé ici : les erreurs de tuiles (HTTP 400 d'un serveur de tuiles pour une zone hors couverture) viennent du
            # réseau, pas de la page ; toute autre erreur reste une défaillance
            self.assertEqual([e for e in n.erreurs() if "AJAXError" not in e], [])
        with self.onglet(1400, 900) as autre:                                              # un autre appareil
            autre.aller(url, attendre="document.querySelectorAll('.boutons-fonds button').length > 0")
            self.assertEqual(autre.evaluer("document.querySelector('.boutons-fonds [aria-pressed=true]').textContent"), "Ortho")
            autre.cliquer(".boutons-fonds .roue")
            autre.attendre("document.querySelector('.reglages-fond output')")                         # fenêtre ouverte avant d'y lire
            self.assertEqual(autre.evaluer("[...document.querySelectorAll('.reglages-fond output')].map((o) => o.textContent)"),
                             ["1,00", "\u22120,50", "0,00", "0,00"])
            autre.cliquer(".reglages-fond .bouton")                                       # Couleurs d'origine
            self.attendre_serveur(lambda r: r["fonds_reglages"]["photo-ign"]["saturation"] == 0)
            self.assertEqual([e for e in autre.erreurs() if "AJAXError" not in e], [])

    def hauteur(self, n, selecteur):
        return n.evaluer(f"Math.round(document.querySelector({json.dumps(selecteur)}).getBoundingClientRect().height)")

    def test_table_et_filtres_se_replient_et_se_retrouvent(self):
        url = f"{self.serveur.url}/?fond=aucun"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre=self.pages()["vols"][1])
            ouverte = self.hauteur(n, "#panneau-table")
            self.assertEqual(n.evaluer("document.getElementById('panneau-table').dataset.repli"), "ouvert")
            n.cliquer("#b-replier")
            n.attendre("document.getElementById('panneau-table').dataset.repli === 'ferme' && document.getElementById('panneau-table').getBoundingClientRect().height < 60")
            self.assertLess(self.hauteur(n, "#panneau-table"), ouverte / 3)
            n.cliquer("#filtres summary")
            n.attendre("document.querySelector('#filtres details').open === false")
            self.attendre_serveur(lambda r: r["table"]["repliee"] is True and r["filtres_replie"] is True)
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:                                           # autre appareil : même état
            autre.aller(url, attendre=self.pages()["vols"][1])
            self.assertEqual(autre.evaluer("document.getElementById('panneau-table').dataset.repli"), "ferme")
            self.assertFalse(autre.evaluer("document.querySelector('#filtres details').open"))
            autre.cliquer("#b-replier")                                               # on le rouvre : la hauteur réglée revient
            # le mouvement dure 250 ms : on attend sa fin (l'état arrive au serveur ensuite) avant de viser la poignée, qui se déplace pendant l'animation
            self.attendre_serveur(lambda r: r["table"]["repliee"] is False)
            autre.attendre("document.getElementById('panneau-table').dataset.repli === 'ouvert'")
            autre.cliquer("#poignee")                                                 # focus sur la poignée (clic simple : pas de déplacement)
            autre.evaluer("document.getElementById('poignee').dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true }))")
            self.attendre_serveur(lambda r: r["table"]["repliee"] is False and r["table"]["hauteur"] > 0.35)
            self.assertEqual(autre.erreurs(), [])

    def test_page_vol_profil_et_panneau_se_replient(self):
        url = f"{self.serveur.url}/vol.html?id={self.avec_atterrissage}&fond=aucun"
        attente = "document.querySelector('#toile canvas') && document.querySelector('.fiche')"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre=attente)
            profil = self.hauteur(n, "#zone-profil")
            self.assertGreater(profil, 200)
            n.cliquer("#b-replier-profil")
            n.attendre("document.getElementById('zone-profil').dataset.repli === 'ferme' && document.getElementById('zone-profil').getBoundingClientRect().height < 60")
            n.cliquer("#b-panneau")
            n.attendre("document.getElementById('panneau').getBoundingClientRect().width < 5")
            self.assertGreater(n.evaluer("Math.round(document.getElementById('carte').getBoundingClientRect().width)"), 1300)   # la carte prend la place
            self.attendre_serveur(lambda r: r["vol"]["profil_replie"] is True and r["vol"]["panneau_replie"] is True)
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:
            autre.aller(url, attendre="document.querySelector('.bloc-coloration')")
            self.assertEqual(autre.evaluer("document.getElementById('zone-profil').dataset.repli"), "ferme")
            self.assertLess(autre.evaluer("Math.round(document.getElementById('panneau').getBoundingClientRect().width)"), 5)
            self.assertEqual(autre.erreurs(), [])

    def test_legende_et_reglages_de_la_coloration(self):
        url = f"{self.serveur.url}/vol.html?id={self.avec_atterrissage}&fond=aucun"
        textes = "[...document.querySelectorAll('.paliers li span:last-child')].map((s) => s.textContent)"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre="document.querySelector('.bloc-legende')")
            self.assertEqual(n.evaluer("document.querySelector('.titre-legende').textContent"), "Vitesse sol")        # coloration par défaut, légende visible
            self.assertEqual(len(n.evaluer("[...document.querySelectorAll('.bloc-legende .bornes span')]")), 2)
            n.cliquer(".molette")
            n.attendre("document.querySelectorAll('[name=mode-couleur]').length > 1")                                # réglages ouverts avant d'y cliquer
            n.evaluer("document.querySelectorAll('[name=mode-couleur]')[1].click()")
            n.attendre("document.querySelector('.paliers')")
            n.evaluer("(() => { const f = document.querySelector('.seuils'); f.elements.seuils.value = '10, 5'; f.requestSubmit(); })()")
            n.attendre("document.querySelector('.note.erreur')")                                                      # seuils non croissants : refusés sur place
            n.evaluer("(() => { const f = document.querySelector('.seuils'); f.elements.seuils.value = '40, 60, 80'; f.requestSubmit(); })()")
            n.attendre(f"{textes}.join() === '< 40 kt,≥ 40 kt,≥ 60 kt,≥ 80 kt'")
            n.cliquer(".pastille-palier")
            n.attendre("document.querySelector('.palette-palier button:nth-child(7)')")                             # palette ouverte avant le clic
            n.cliquer(".palette-palier button:nth-child(7)")                                                         # rouge
            self.attendre_serveur(lambda r: r["vol"]["mode"] == "paliers" and r["vol"]["paliers"] == {"vs_sol": [40.0, 60.0, 80.0]}
                                  and (r["vol"]["couleurs_paliers"].get("vs_sol") or [None])[0] == "#FF0000")
            n.cliquer(".bloc-legende .titre-legende")                                                                # un clic masque la légende
            n.attendre("!document.querySelector('.bloc-legende')")
            self.attendre_serveur(lambda r: r["vol"]["legende_masquee"] is True)
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:                                                                         # autre appareil
            autre.aller(url, attendre="document.querySelector('.picto-indicateur')")
            self.assertIsNone(autre.evaluer("document.querySelector('.bloc-legende')"))                              # légende restée masquée
            autre.cliquer(".picto-indicateur[aria-pressed=true]")                                                    # le picto actif la rappelle
            autre.attendre(f"{textes}.join() === '< 40 kt,≥ 40 kt,≥ 60 kt,≥ 80 kt'")                                  # paliers retrouvés
            autre.cliquer(".picto-indicateur[title='Taux vertical']")
            autre.attendre(f"{textes}.length === 7")                                                                 # seuils par défaut propres au taux vertical
            self.assertEqual(autre.erreurs(), [])

    def test_cartes_du_tableau_de_bord_se_replient(self):
        url = f"{self.serveur.url}/tableau.html"
        attente = "document.querySelectorAll('.carte-tableau').length >= 4"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre=attente)
            n.cliquer(".carte-tableau[data-carte=avions] .replier")
            n.attendre("document.querySelector('.carte-tableau[data-carte=avions]').classList.contains('replie')")
            self.attendre_serveur(lambda r: r["tableau"]["replies"] == ["avions"])
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:
            autre.aller(url, attendre=attente)
            self.assertEqual(autre.evaluer("[...document.querySelectorAll('.carte-tableau.replie h2')].map((h) => h.textContent)"), ["Avions"])
            autre.cliquer(".carte-tableau[data-carte=avions] .replier")                                                # dépliée : le contenu est bien dessiné
            autre.attendre("!document.querySelector('.carte-tableau[data-carte=avions]').classList.contains('replie')")
            self.assertGreater(autre.evaluer("document.querySelectorAll('.carte-tableau[data-carte=avions] table').length"), 0)
            self.attendre_serveur(lambda r: r["tableau"]["replies"] == [])
            self.assertEqual(autre.erreurs(), [])

    def test_cadrage_par_defaut_de_la_page_vols(self):
        url = f"{self.serveur.url}/?fond=aucun"
        echelle = "document.querySelector('.maplibregl-ctrl-scale')?.textContent"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre=self.pages()["vols"][1])
            n.attendre(echelle)
            large = n.evaluer(echelle)                                          # cadrage sur toutes les traces : une grande échelle
            for _ in range(3):
                n.cliquer(".maplibregl-ctrl-zoom-in")
                time.sleep(0.8)
            n.cliquer("button[title='Retenir cette vue comme cadrage par défaut']")
            n.attendre("document.querySelector('#message:popover-open')?.textContent.startsWith('Cadrage retenu')", 5)
            self.attendre_serveur(lambda r: isinstance(r["cadrage"], list) and len(r["cadrage"]) == 4 and r["cadrage"][0] < r["cadrage"][2])
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:                                    # autre appareil : la carte naît sur la vue retenue
            autre.aller(url, attendre="window.carteCarnet && carteCarnet.loaded()")    # aucune trace n'y passe forcément : pas d'attente d'une ligne
            autre.attendre(echelle)
            time.sleep(1)
            self.assertNotEqual(autre.evaluer(echelle), large)
            autre.cliquer("button[title='Revenir au cadrage par défaut']")
            self.assertEqual(autre.erreurs(), [])

    def test_vue_globe(self):
        """Bouton planète / carte : bascule la carte en globe, retenu sur le serveur, retrouvé au chargement ; la table suit en globe."""
        projection = "(carteCarnet.getProjection()?.type ?? 'mercator')"
        lignes = "document.querySelectorAll('#table tbody tr[data-uuid]').length"
        with self.onglet(1400, 900) as n:
            n.aller(self.pages()["vols"][0], attendre=self.pages()["vols"][1])
            n.attendre("document.querySelector('.projection button')")
            self.assertEqual(n.evaluer("document.querySelector('.projection button').title"), "Vue globe")
            n.cliquer(".projection button")
            self.assertEqual(n.evaluer(projection), "globe")
            self.assertEqual(n.evaluer("document.querySelector('.projection button').title"), "Vue à plat")
            self.attendre_serveur(lambda r: r["projection"] == "globe")
            self.assertEqual(n.evaluer(lignes), len(self.vols), "vue sur tous les vols : la table les garde en globe")
            # Pacifique Sud : ne restent que les vols sans trace (toujours listés), les mêmes qu'à plat
            n.evaluer("void carteCarnet.jumpTo({ center: [-150, -40], zoom: 4 })")
            n.attendre(f"{lignes} < {len(self.vols)}", 5)
            en_globe = n.evaluer(lignes)
            n.cliquer(".projection button")
            time.sleep(1.5)
            self.assertEqual(n.evaluer(projection), "mercator")
            self.assertEqual(n.evaluer(lignes), en_globe)
            n.cliquer(".projection button")
            self.attendre_serveur(lambda r: r["projection"] == "globe")
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:                                    # autre appareil : la carte naît en globe
            autre.aller(self.pages()["vols"][0], attendre=self.pages()["vols"][1])
            self.assertEqual(autre.evaluer(projection), "globe")
            autre.attendre("document.querySelector('.projection button')")
            autre.cliquer(".projection button")
            self.assertEqual(autre.evaluer(projection), "mercator")
            self.attendre_serveur(lambda r: r["projection"] == "mercator")
            self.assertEqual(autre.erreurs(), [])
        with self.onglet(1400, 900) as n:                                        # page d'un vol : jamais de globe (01/12/2026), même retenu au Carnet
            n.aller(self.pages()["vol"][0], attendre=self.pages()["vol"][1])
            n.attendre("document.querySelector('.relief button')")
            self.assertIsNone(n.evaluer("document.querySelector('.projection')"))
            self.assertEqual(n.evaluer("pageVol.carte.getProjection()?.type ?? 'mercator'"), "mercator")
            self.assertEqual(n.erreurs(), [])

    # --- Vue 3D de la page d'un vol (relief d'essai généré dans le navigateur : aucun accès à Internet) ------------------------------
    # Le bouton change en dernier, une fois l'inclinaison finie : l'angle seul serait atteint juste avant
    EN_3D = ("pageVol.en3d && pageVol.carte.getTerrain() && pageVol.carte.getLayer('trace-3d') && Math.abs(pageVol.carte.getPitch() - 45) < 0.5"
             " && document.querySelector('.relief button').title === 'Vue 2D'")
    EN_2D = ("!pageVol.en3d && !pageVol.carte.getTerrain() && !pageVol.carte.getLayer('trace-3d') && !pageVol.carte.getSource('mnt')"
             " && pageVol.carte.getPitch() === 0 && pageVol.carte.getMaxPitch() === 0 && !document.querySelector('.relief button').disabled")

    def url_3d(self, uuid=None):
        return f"{self.serveur.url}/vol.html?id={uuid or self.avec_atterrissage}&fond=aucun&mnt=essai"

    def test_vue_3d(self):
        """Première visite en 2D (sans relief, inclinaison bloquée) ; le bouton à la planète passe en 3D : relief et son attribution, inclinaison, trace en
        altitude jamais sous le relief, rideaux, bouton x3D ; l'exagération agit sur le relief et la trace, retenue sur le serveur ; survol et
        boussole en 3D ; retour en 2D à l'identique. La dernière vue choisie est
        retenue sur le serveur : la page s'y rouvre, 3D ou 2D."""
        visibilite = "['ligne-halo', 'segments', 'curseur'].map((c) => pageVol.carte.getLayoutProperty(c, 'visibility') ?? 'visible')"
        with self.onglet(1400, 900) as n:
            n.aller(self.url_3d(), attendre=self.VOL_PRET)
            n.attendre("document.querySelector('.relief button')")
            self.assertEqual(n.evaluer("document.querySelector('.relief button').title"), "Vue 3D")
            self.assertEqual(n.evaluer("[pageVol.carte.getPitch(), pageVol.carte.getTerrain(), pageVol.carte.getMaxPitch()]"), [0, None, 0])
            self.assertEqual(n.evaluer("pageVol.carte.setPitch(30), pageVol.carte.getPitch()"), 0, "en 2D, pas d'inclinaison")
            self.assertIsNone(n.evaluer("document.querySelector('.x3d')"))
            n.cliquer(".relief button")
            n.attendre(self.EN_3D, 20)
            self.assertEqual(n.evaluer("document.querySelector('.relief button').title"), "Vue 2D")
            self.assertEqual(n.evaluer(visibilite), ["none"] * 3)
            self.assertIn("Relief d’essai", n.evaluer("document.querySelector('.maplibregl-ctrl-attrib').textContent"))
            self.assertTrue(n.evaluer("pageVol.vue3d.couche.donnees.rideau !== null"))
            # jamais sous le relief : chaque point affiché au-dessus du MNT échantillonné (avec sa marge), à toute exagération
            self.assertEqual(n.evaluer("pageVol.vue3d.haut.filter((h, i) => pageVol.vue3d.mnt[i] !== null && h !== null && h < pageVol.vue3d.mnt[i] + 3 - 1e-6).length"), 0)
            self.assertGreater(n.evaluer("pageVol.vue3d.mnt.filter((m) => m !== null).length"), 10)
            # survol en 3D : le point de la trace le plus proche du centre de la carte, pointé, devient le point suivi et ouvre sa bulle
            n.attendre("pageVol.vue3d.couche.ecran()?.some(Boolean)")
            i, x, y = n.evaluer("""(() => {
              const t = pageVol.carte.getCanvas(), r = t.getBoundingClientRect(), c = [t.clientWidth / 2, t.clientHeight / 2];
              let m = null, d = Infinity;
              pageVol.vue3d.couche.ecran().forEach((p, i) => { const k = p && Math.hypot(p[0] - c[0], p[1] - c[1]); if (p && k < d) { d = k; m = i; } });
              const p = pageVol.vue3d.couche.ecran()[m];
              return [m, Math.round(r.left + p[0]), Math.round(r.top + p[1])];
            })()""")
            n.pointer(x, y)
            n.attendre("document.querySelector('.maplibregl-popup.survol')")
            self.assertLessEqual(abs(n.evaluer("pageVol.vue3d.couche.curseur") - i), 1)
            # exagération : bouton x3D, curseur ; relief et trace ensemble ; retenue sur le serveur
            n.cliquer(".x3d")
            n.attendre("document.querySelector('.reglages-relief input')")
            n.evaluer("(() => { const c = document.querySelector('.reglages-relief input'); c.value = 3; c.dispatchEvent(new Event('input')); })()")
            self.assertEqual(n.evaluer("[pageVol.carte.getTerrain().exaggeration, pageVol.vue3d.couche.exageration]"), [3, 3])
            self.assertEqual(n.evaluer("document.querySelector('.reglages-relief output').textContent"), "×3")
            self.attendre_serveur(lambda r: r["vol"]["exageration"] == 3)
            self.assertLessEqual(n.evaluer(self.DEBORDEMENT), 0)
            # boussole : nord et vue de dessus, en restant en 3D
            n.evaluer("void pageVol.carte.jumpTo({ bearing: 40, pitch: 60 })")
            n.cliquer(".maplibregl-ctrl-compass")
            n.attendre("pageVol.carte.getBearing() === 0 && pageVol.carte.getPitch() === 0", 5)
            self.assertTrue(n.evaluer("pageVol.en3d"))
            self.attendre_serveur(lambda r: r["vol"]["en3d"] is True)
            # retour en 2D : tout revient, l'inclinaison est de nouveau bloquée
            n.cliquer(".relief button")
            n.attendre(self.EN_2D, 10)
            self.assertEqual(n.evaluer(visibilite), ["visible"] * 3)
            self.assertIsNone(n.evaluer("document.querySelector('.x3d')"))
            self.attendre_serveur(lambda r: r["vol"]["en3d"] is False)
            # attribution du relief retirée : MapLibre masque le contrôle vide (sans effacer son ancien texte)
            n.attendre("document.querySelector('.maplibregl-ctrl-attrib').classList.contains('maplibregl-attrib-empty')", 5)
            self.assertEqual(n.erreurs(), [])
            self.assertIsNone(n.evaluer("document.querySelector('#message.erreur:popover-open')"))
        with self.onglet(1400, 900) as autre:                                    # autre appareil : arrivée en 2D, exagération retrouvée en 3D
            autre.aller(self.url_3d(), attendre=self.VOL_PRET)
            autre.attendre("document.querySelector('.relief button')")
            self.assertFalse(autre.evaluer("pageVol.en3d"))
            autre.cliquer(".relief button")
            autre.attendre(self.EN_3D, 20)
            self.assertEqual(autre.evaluer("pageVol.carte.getTerrain().exaggeration"), 3)
            self.attendre_serveur(lambda r: r["vol"]["en3d"] is True)
            self.assertEqual(autre.erreurs(), [])
        with self.onglet(1400, 900) as n:                                        # quittée en 3D : la page s'y ouvre, le bouton le montre
            n.aller(self.url_3d(), attendre=f"window.pageVol && {self.EN_3D}", delai=40)
            self.assertEqual(n.evaluer("document.querySelectorAll('.x3d').length"), 1)
            n.cliquer(".relief button")
            n.attendre(self.EN_2D, 10)
            self.attendre_serveur(lambda r: r["vol"]["en3d"] is False)
            self.assertEqual(n.erreurs(), [])

    def test_vol_commence_et_fini_en_l_air(self):
        """F-18 du 15/12/2026 : MSFS a ouvert cinq sessions pour un vol lancé en l'air et quitté sans atterrir. Les quatre écrans de chargement
        sont écartés ; le vol est au Carnet, avec sa trace et le trajet « En vol » ; sa page s'ouvre, carte et profil compris."""
        from charger_demo import envoyer
        envois = [envoyer(self.serveur.url, session) for session in sessions_f18()]      # analyse : None pour une session écartée
        uuid = envois[F18_VOL][0]
        try:
            self.assertEqual([a for _, a in envois], ["ok" if i == F18_VOL else None for i in range(5)])
            with urllib.request.urlopen(f"{self.serveur.url}/api/vols") as reponse:
                gardes = {v["uuid"] for v in json.load(reponse)["vols"]} & {u for u, _ in envois}
            self.assertEqual(gardes, {uuid}, "les écrans de chargement ne sont pas gardés")
            with self.onglet(1400, 900) as n:
                n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.PRET)
                self.assertEqual(n.evaluer("document.querySelectorAll('#table tbody tr[data-uuid]').length"), len(self.vols) + 1)
                self.assertEqual(n.evaluer(f"document.querySelector('#table tr[data-uuid=\"{uuid}\"]').cells[2].textContent"), "En vol")
                self.assertTrue(n.evaluer(f"carteCarnet.querySourceFeatures('traces').some((f) => f.properties.uuid === '{uuid}')"), "trace sur la carte")
                n.aller(f"{self.serveur.url}/vol.html?id={uuid}&fond=aucun", attendre=self.VOL_PRET)
                self.assertIn("En vol", n.evaluer("[...document.querySelectorAll('.entete-vol .sous-titre')].map((e) => e.textContent)"))
                self.assertGreater(n.evaluer("pageVol.segments.length"), 200)
                self.assertEqual(n.evaluer("document.querySelectorAll('.fiche').length"), 0)
                self.assertEqual(n.erreurs(), [])
        finally:
            requete = urllib.request.Request(f"{self.serveur.url}/api/vols/{uuid}", method="DELETE")
            with urllib.request.urlopen(requete):
                pass

    def test_fonds_relief_et_pente(self):
        """Boutons à picto Relief et Pente de la page d'un vol, comme tracker : couleurs puis ombrage, sur leur propre source MNT, sous la trace ;
        roue : ombrage, légende, seuils, couleurs, retenus sur le serveur ; en 3D, terrain et fond sur deux sources ; retour à un fond raster.
        Le Carnet n'a pas ces fonds."""
        fonds = "[...document.querySelectorAll('.boutons-fonds button:not(.roue):not(.x3d)')].map((b) => b.textContent || b.getAttribute('aria-label'))"
        choisir = "[...document.querySelectorAll('.boutons-fonds button')].find((b) => (b.textContent || b.title).startsWith('{}')).click()"
        ombre = "pageVol.carte.getPaintProperty('fond-relief-ombrage', 'hillshade-shadow-color')"
        legende = "[...document.querySelectorAll('.reglages-fond .paliers li')].map((l) => l.textContent)"
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.pages()["vols"][1])
            n.attendre("document.querySelector('.boutons-fonds')")
            self.assertEqual(n.evaluer(fonds), ["IGN", "Ortho", "Topo", "OSM", "SENT"])
            n.aller(self.url_3d(), attendre=self.VOL_PRET)
            n.attendre("document.querySelector('.boutons-fonds')")
            self.assertEqual(n.evaluer(fonds), ["IGN", "Ortho", "Topo", "OSM", "SENT", "Relief (altitudes en couleurs)", "Pente"])
            self.assertEqual(n.evaluer("document.querySelectorAll('.boutons-fonds .picto-fond svg').length"), 2)
            n.evaluer(choisir.format("Relief"))
            n.attendre("pageVol.carte.getLayer('fond-relief-ombrage')", 10)
            ordre = n.evaluer("pageVol.carte.getStyle().layers.map((c) => c.id)")
            self.assertLess(ordre.index("fond-relief-couleurs"), ordre.index("fond-relief-ombrage"))
            self.assertLess(ordre.index("fond-relief-ombrage"), ordre.index("ligne-halo"))
            self.assertNotIn("fond", ordre)
            self.assertEqual(n.evaluer("['fond-relief-couleurs', 'fond-relief-ombrage'].map((c) => [pageVol.carte.getLayer(c).type, pageVol.carte.getLayer(c).source])"),
                             [["color-relief", "mnt-fond"], ["hillshade", "mnt-fond"]])
            self.attendre_serveur(lambda r: r["fond_vol"] == "relief")
            # roue du Relief : ombrage, seuils (refusés sur place s'ils ne conviennent pas), légende
            n.cliquer(".boutons-fonds .roue")
            n.attendre("document.querySelector('.reglages-fond .seuils')")
            self.assertEqual(len(n.evaluer(legende)), 9)
            n.evaluer("(() => { const c = document.querySelector('.reglages-fond input[type=range]'); c.value = 1; c.dispatchEvent(new Event('input')); })()")
            n.attendre(f"{ombre}.endsWith(', 1)')", 5)
            n.evaluer("(() => { const f = document.querySelector('.reglages-fond .seuils'); f.elements.seuils.value = '5, 1'; f.requestSubmit(); })()")
            n.attendre("document.querySelector('#message.erreur:popover-open')?.textContent.startsWith('Seuils')", 5)
            n.evaluer("(() => { const f = document.querySelector('.reglages-fond .seuils'); f.elements.seuils.value = '0, 400, 800'; f.requestSubmit(); })()")
            n.attendre(f"{legende}.join() === '0 m,400 m,800 m'", 5)
            self.attendre_serveur(lambda r: (r["fonds_reglages"].get("relief") or {}).get("seuils") == [0, 400, 800] and r["fonds_reglages"]["relief"]["ombrage"] == 1)
            # Pente : tuiles calculées dans le navigateur, une classe de plus que de seuils, couleur changée par sa pastille
            n.evaluer(choisir.format("Pente"))
            n.attendre("pageVol.carte.getSource('pente-fond') && pageVol.carte.getLayer('fond-relief-couleurs').type === 'raster'", 10)
            n.attendre(f"{legende}.length === 8 && {legende}[0] === '< 5°'", 5)
            n.cliquer(".reglages-fond .pastille-palier")
            n.attendre("document.querySelectorAll('.reglages-fond .palette-palier button').length === 16", 5)
            n.evaluer("document.querySelector('.reglages-fond .palette-palier button[title=rouge]').click()")
            n.attendre("pageVol.carte.getSource('pente-fond').tiles[0].includes('/0-e31a1c_')", 5)
            self.attendre_serveur(lambda r: r["fond_vol"] == "pente" and (r["fonds_reglages"].get("pente") or {}).get("couleurs", [None])[0] == "#e31a1c")
            self.assertLessEqual(n.evaluer(self.DEBORDEMENT), 0)
            haut, bas = n.evaluer("[document.querySelector('.bloc-fonds').getBoundingClientRect().top, document.querySelector('.relief button').getBoundingClientRect().bottom]")
            self.assertGreaterEqual(haut, bas, "le panneau recouvre le bouton de la vue 3D")
            # 3D : terrain sur « mnt », fond sur « mnt-fond » ; retour en 2D : seule « mnt » part
            n.cliquer(".relief button")
            n.attendre(self.EN_3D, 20)
            self.assertEqual(n.evaluer("[pageVol.carte.getTerrain().source, pageVol.carte.getLayer('fond-relief-ombrage').source]"), ["mnt", "mnt-fond"])
            n.cliquer(".relief button")
            n.attendre(self.EN_2D, 10)
            self.assertTrue(n.evaluer("Boolean(pageVol.carte.getSource('mnt-fond') && pageVol.carte.getLayer('fond-relief-couleurs'))"))
            self.assertEqual([e for e in n.erreurs() if "AJAXError" not in e], [])
        with self.onglet(1400, 900) as autre:                                                    # autre appareil : fond et réglages retrouvés
            autre.aller(self.url_3d().replace("&fond=aucun", ""), attendre=self.VOL_PRET)
            autre.attendre("pageVol.carte.getSource('pente-fond')?.tiles[0].includes('/0-e31a1c_')", 10)
            # retour à un fond raster : couches et sources du relief retirées, les quatre curseurs de nouveau dans la roue
            autre.evaluer(choisir.format("OSM"))
            autre.attendre("pageVol.carte.getLayer('fond') && !pageVol.carte.getLayer('fond-relief-couleurs') && !pageVol.carte.getSource('mnt-fond') && !pageVol.carte.getSource('pente-fond')", 10)
            autre.cliquer(".boutons-fonds .roue")
            autre.attendre("document.querySelectorAll('.reglages-fond input[type=range]').length === 4")
            self.assertEqual([e for e in autre.erreurs() if "AJAXError" not in e], [])

    def test_vue_3d_sur_telephone(self):
        with self.onglet(390, 800) as n:
            n.aller(self.url_3d(), attendre=self.VOL_PRET)
            n.attendre("document.querySelector('.relief button')")
            n.cliquer(".relief button")
            n.attendre(self.EN_3D, 20)
            n.cliquer(".x3d")
            n.attendre("document.querySelector('.reglages-relief input')")
            self.assertLessEqual(n.evaluer(self.DEBORDEMENT), 0)
            # sept fonds, x3D et roue : la barre tient dans l'écran
            self.assertLessEqual(n.evaluer("document.querySelector('.boutons-fonds').scrollWidth - document.querySelector('.boutons-fonds').clientWidth"), 0)
            g, d = n.evaluer("(() => { const r = document.querySelector('.bloc-fonds').getBoundingClientRect(); return [r.left, r.right]; })()")
            self.assertTrue(0 <= g and d <= 390, (g, d))
            self.assertEqual(n.erreurs(), [])

    def test_vue_entiere_du_vol(self):
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/vol.html?id={self.avec_atterrissage}&fond=aucun", attendre="document.querySelector('.bloc-coloration')")
            n.attendre("document.querySelector('button[title=\"Rétablir la vue entière du vol\"]')")
            n.cliquer(".maplibregl-ctrl-zoom-in")
            n.cliquer("button[title='Rétablir la vue entière du vol']")
            self.assertEqual(n.erreurs(), [])

    def test_vol_importe_de_fshub_sans_altitude(self):
        """Un vol importé (ni altitude, ni g, ni heure par point) : les pages ne proposent que la vitesse, sans erreur ni ligne vide."""
        vols = fshub_import.construire_vols(vol_fshub(777), geo(ligne(40)))
        connexion = stockage.ouvrir(self.serveur_base())
        try:
            stockage.importer_vols(connexion, 777, vols)
        finally:
            connexion.close()
        uuid = vols[0]["uuid"]
        try:
            with self.onglet(1400, 900) as n:
                n.aller(f"{self.serveur.url}/vol.html?id={uuid}&fond=aucun", attendre="document.querySelector('#toile canvas') && document.querySelector('.bloc-coloration')")
                self.assertEqual(n.evaluer("[...document.querySelectorAll('.commandes-profil .pastilles label')].map((l) => l.textContent)"), ["Vitesse sol"])
                self.assertEqual(n.evaluer("[...document.querySelectorAll('.picto-indicateur')].map((b) => b.title.split(' :')[0])"), ["Couleur unie", "Vitesse sol"])
                self.assertEqual(n.evaluer("document.querySelector('.titre-legende').textContent"), "Vitesse sol")          # la coloration par défaut existe pour ce vol
                texte = n.evaluer("document.getElementById('panneau').textContent")
                self.assertIn("Importé de FsHub", texte)
                self.assertIn("Vol importé de FsHub", texte)
                self.assertNotIn("Altitude max", texte)
                self.assertEqual(n.evaluer("document.querySelector('#panneau a[href^=\"https://fshub.io/flight/777/\"]') !== null"), True)
                self.assertEqual(n.evaluer("[...document.querySelectorAll('.fiche dd')].filter((d) => d.textContent.replace(/[—\\s]/g, '') === '').length"), 0)   # aucune ligne vide
                self.assertEqual(n.erreurs(), [])
                n.aller(self.url_3d(uuid), attendre="document.querySelector('.relief button')")      # en 3D : posé sur le relief, sans rideau
                n.cliquer(".relief button")
                n.attendre(self.EN_3D, 20)
                self.assertTrue(n.evaluer("pageVol.vue3d.couche.donnees.rideau === null && pageVol.vue3d.couche.donnees.ligne.length > 0"))
                self.assertEqual(n.erreurs(), [])
                n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.pages()["vols"][1])
                self.assertIn("FsHub", n.evaluer(f"document.querySelector('#table tr[data-uuid=\"{uuid}\"]').textContent"))
                self.assertEqual(n.erreurs(), [])
        finally:
            with urllib.request.urlopen(urllib.request.Request(f"{self.serveur.url}/api/vols/{uuid}", method="DELETE")):
                pass

    def test_menu_deroulant_des_avions(self):
        """Types → familles → sous-types : cases à trois états, filtre immédiat de la table, mémorisé sur le serveur, retrouvé ailleurs."""
        url = f"{self.serveur.url}/?fond=aucun"
        lignes = "document.querySelectorAll('#table tbody tr[data-uuid]').length"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre=self.pages()["vols"][1])
            total = n.evaluer(lignes)
            n.cliquer(".menu-avions > summary")
            n.attendre("document.querySelector('.menu-avions').open && document.querySelector('.arbre li')")
            self.assertEqual(n.evaluer("[...document.querySelectorAll('.arbre > li > details > summary .nom')].map((e) => e.textContent)"), ["Avion léger"])
            n.evaluer("document.querySelector('.arbre > li > details > summary .chevron').click()")                    # déplie le type
            n.attendre("document.querySelector('.noeud.niveau-2, .feuille.niveau-2')")
            familles = n.evaluer("[...document.querySelectorAll('.arbre > li > details > ul > li .nom')].map((e) => e.textContent)")
            self.assertIn("Cessna 172", " ".join(familles))
            n.evaluer("document.querySelector('.arbre > li > details > summary input').click()")                       # décoche tout le type
            n.attendre(f"{lignes} === 0")
            self.assertTrue(n.evaluer("document.querySelector('.menu-avions').open"))                          # le menu reste ouvert après le filtrage
            self.assertEqual(n.evaluer("(() => { const i = document.querySelector('.arbre > li > details > summary input'); return [i.checked, i.indeterminate]; })()"), [False, False])
            self.attendre_serveur(lambda r: len(r["avions_masques"]) >= 1 and all(k.count("/") == 2 for k in r["avions_masques"]))     # clés « type/famille/sous-type »
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:
            autre.aller(url, attendre="document.querySelector('.menu-avions')")
            autre.attendre(f"{lignes} === 0")                                                                          # le filtre est celui du serveur
            self.assertIn("0 sur", autre.evaluer("document.querySelector('.menu-avions summary small').textContent"))
            autre.cliquer(".menu-avions > summary")
            autre.attendre("document.querySelector('.menu-avions').open && document.querySelector('.outils-arbre .bouton')")    # menu ouvert avant le clic
            autre.cliquer(".outils-arbre .bouton:first-child")                                                         # Tout afficher
            autre.attendre(f"{lignes} > 0")
            self.attendre_serveur(lambda r: r["avions_masques"] == [])
            self.assertEqual(autre.erreurs(), [])

    def test_cles_masquees_perimees_sont_retirees_a_l_ouverture(self):
        """Des clés qui ne correspondent à aucun avion (classement périmé, ou posées quand le service n'avait pas encore le classement) sont effacées."""
        with urllib.request.urlopen(f"{self.serveur.url}/api/vols") as reponse:
            a = json.load(reponse)["vols"][0]["aeronef"]
        valide = f"{a['type']}/{a['famille']}/{a['sous_type']}"
        corps = json.dumps({"avions_masques": ["autre/ancien nom/Standard", valide, "n'importe/quoi/Standard"]}).encode()
        with urllib.request.urlopen(urllib.request.Request(f"{self.serveur.url}/api/reglages", data=corps, method="PATCH", headers={"Content-Type": "application/json"})):
            pass
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/?fond=aucun", attendre="document.querySelector('.menu-avions')")
            self.attendre_serveur(lambda r: r["avions_masques"] == [valide])
            self.assertEqual(n.erreurs(), [])

    @unittest.skipUnless((RACINE / "data" / "ourairports" / "airports.csv").is_file(), "OurAirports non téléchargé")
    def test_aeroports_pistes_et_trajets(self):
        """Colonne Trajet, aéroport et piste dans les fiches (pistes de FsHub : Toulouse 32L → 14L), carte Aéroports du tableau de bord."""
        with urllib.request.urlopen(f"{self.serveur.url}/api/vols") as reponse:
            vols = json.load(reponse)["vols"]
        toulouse = next(v for v in vols if (v["resume"] or {}).get("depart", {}) and v["resume"]["depart"]["ident"] == "LFBO")
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.pages()["vols"][1])
            self.assertIn("Trajet", n.evaluer("[...document.querySelectorAll('#table thead th')].map((t) => t.textContent)"))
            trajets = n.evaluer("[...document.querySelectorAll('#table tbody tr[data-uuid]')].map((r) => r.cells[2].textContent)")
            for attendu in ("LFBO → LFBO", "LFBH → LFBH", "LFHJ → LFHJ"):
                self.assertIn(attendu, trajets)
            n.aller(f"{self.serveur.url}/vol.html?id={toulouse['uuid']}&fond=aucun", attendre="document.querySelector('.fiche .lieu')")
            lieux = n.evaluer("[...document.querySelectorAll('.fiche .lieu')].map((e) => e.textContent)")
            self.assertIn("Piste 32L", lieux[0])
            self.assertIn("du bout de piste", lieux[0])
            self.assertIn("Piste 14L", lieux[1])
            self.assertIn("après le seuil", lieux[1])
            self.assertIn("LFBO Toulouse", n.evaluer("[...document.querySelectorAll('.entete-vol .sous-titre')].map((e) => e.textContent).join(' | ')"))
            self.assertEqual(n.erreurs(), [])
            n.aller(f"{self.serveur.url}/tableau.html", attendre="document.querySelectorAll('.carte-tableau').length >= 5")
            n.evaluer("[...document.querySelectorAll('.segments label')].at(-1).click()")                               # période : tout
            n.attendre("[...document.querySelectorAll('.carte-tableau h2')].some((h) => h.textContent.startsWith('Aéroports'))")
            self.assertIn("LFBO", n.evaluer("[...document.querySelectorAll('.carte-tableau')].find((c) => c.textContent.startsWith('Aéroports')).textContent"))
            self.assertEqual(n.erreurs(), [])

    def test_carte_garde_sa_vue_et_la_ligne_ouvre_le_vol(self):
        """Un filtre ne recadre pas la carte ; un clic sur une ligne ouvre le vol ; « ← Carnet » ramène la carte telle qu'on l'a quittée."""
        echelle = "document.querySelector('.maplibregl-ctrl-scale')?.textContent"
        vue = "(() => { const c = document.querySelector('.maplibregl-canvas'); return c && c.width; })() && " + echelle
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.pages()["vols"][1])
            n.attendre(vue)
            # sur une trace : après le zoom, la table (vols visibles seulement) garde une ligne à ouvrir
            n.attendre("carteCarnet.loaded() && carteCarnet.querySourceFeatures('departs').length > 0")
            n.evaluer("void carteCarnet.jumpTo({ center: carteCarnet.querySourceFeatures('departs')[0].geometry.coordinates, zoom: 9 })")
            time.sleep(0.8)
            for _ in range(2):
                n.cliquer(".maplibregl-ctrl-zoom-in")
                time.sleep(0.8)
            avant = n.evaluer(echelle)
            n.evaluer("document.querySelector('.filtre-periode input[value=\"glissante\"]').click()")  # changer la période…
            time.sleep(0.6)
            n.evaluer("document.querySelector('.filtre-periode input[value=\"tout\"]').click()")      # …puis revenir à « Tout »
            time.sleep(1.2)
            self.assertEqual(n.evaluer(echelle), avant)                                                    # la carte n'a pas été recadrée
            n.cliquer("#table tbody tr[data-uuid] td:nth-child(2)")
            n.attendre("location.pathname.endsWith('vol.html') && document.querySelector('.barre')")
            self.assertEqual(n.evaluer("[...document.querySelectorAll('.barre a')].map((a) => a.textContent.trim())"), ["← Carnet"])
            self.assertIsNone(n.evaluer("document.querySelector('.onglets-page')"))                       # seulement le retour au Carnet
            n.cliquer(".barre a")
            n.attendre(self.pages()["vols"][1])
            n.attendre(vue)
            time.sleep(1)
            self.assertEqual(n.evaluer(echelle), avant)                                                    # vue retrouvée
            self.assertEqual([e for e in n.erreurs() if "AJAXError" not in e], [])

    def test_bulles_de_la_page_vol(self):
        """Comme tracker : bulle translucide au survol de la trace, bulle figée avec croix au clic, bulle du profil qui suit le pointeur,
        bulle épinglée par un appui du doigt ; même contenu « temps · distance » partout."""
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow absent : impossible de repérer la trace sur une capture")
        vol = next(v for v in self.vols if (v.get("resume") or {}).get("duree_vol_s") and v.get("atterrissages"))
        titre = r"^\d+:\d\d · \d+,\d NM"
        with self.onglet(1400, 900) as n, tempfile.TemporaryDirectory() as tmp:
            n.aller(f"{self.serveur.url}/vol.html?id={vol['uuid']}&fond=aucun", attendre="document.querySelector('#toile canvas') && document.querySelector('.bloc-coloration')")
            time.sleep(1.5)
            n.capture(Path(tmp) / "vol.png")
            g, h, d, b = n.evaluer("(() => { const r = document.getElementById('carte').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })()")
            image = Image.open(Path(tmp) / "vol.png").convert("RGB")
            point = next(((x, y) for y in range(int(h) + 60, int(b) - 90, 3) for x in range(int(g) + 340, int(d) - 70, 3)
                          if (lambda c: max(c) - min(c) > 120 and not (c[0] > 200 and c[1] > 200))(image.getpixel((x, y)))), None)
            self.assertIsNotNone(point, "trace introuvable sur la capture")
            n.pointer(*point)
            n.attendre("document.querySelector('.maplibregl-popup.survol')")
            self.assertRegex(n.evaluer("document.querySelector('.maplibregl-popup.survol .titre').textContent"), titre)
            self.assertTrue(n.evaluer("document.querySelector('.info-profil').hidden"))                      # au survol de la carte, la bulle est sur la carte
            n.pointer(*point, clic=True)
            n.attendre("document.querySelector('.maplibregl-popup:not(.survol) .maplibregl-popup-close-button')")
            self.assertIsNone(n.evaluer("document.querySelector('.maplibregl-popup.survol')"))
            cx, cy = n.centre("#toile canvas")
            n.pointer(cx, cy)                                                                                   # de la carte au profil
            n.attendre("!document.querySelector('.info-profil').hidden")
            time.sleep(0.8)                                                                                     # la sortie de la carte ne doit pas l'effacer
            self.assertFalse(n.evaluer("document.querySelector('.info-profil').hidden"))
            self.assertRegex(n.evaluer("document.querySelector('.info-profil .titre').textContent"), titre)
            gauche = n.evaluer("parseFloat(document.querySelector('.info-profil').style.left)")
            self.assertAlmostEqual(gauche, cx - n.evaluer("document.getElementById('toile').getBoundingClientRect().left") + 14, delta=2)   # à 14 px du pointeur
            n.pointer(cx, int(h) + 5)                                                                           # la souris quitte le profil : la bulle part
            n.attendre("document.querySelector('.info-profil').hidden")
            n.toucher(cx - 80, cy)                                                                              # appui du doigt : bulle épinglée
            n.attendre("!document.querySelector('.info-profil').hidden")
            time.sleep(1)
            self.assertFalse(n.evaluer("document.querySelector('.info-profil').hidden"))
            self.assertEqual([e for e in n.erreurs() if "AJAXError" not in e], [])

    def test_page_tableau_de_bord(self):
        with self.onglet(1400, 900) as n:
            n.aller(*self.pages()["tableau"])
            titres = n.evaluer("[...document.querySelectorAll('.carte-tableau h2')].map((h) => h.firstChild.textContent)")
            for attendu in ("Évolution", "Comparaison des années", "Avions", "Qualité des atterrissages"):
                self.assertIn(attendu, titres)
            self.assertEqual(n.erreurs(), [])

    def test_balayage_entre_onglets_au_doigt(self):
        """Au doigt, un glissé vers la gauche sur la bannière ou la table passe au Tableau de bord, vers la droite revient au Carnet ;
        un glissé sur la carte la déplace sans changer de page ; au premier onglet, un glissé vers la droite résiste et reste."""
        base = self.serveur.url
        page = "location.pathname"
        with self.onglet(390, 844) as n:
            n.aller(f"{base}/?fond=aucun", attendre=self.pages()["vols"][1])
            _, y = n.centre("#carte")
            n.glisser_doigt(320, y, 60, y)                                   # sur la carte : pas de changement de page
            time.sleep(1.2)
            self.assertEqual(n.evaluer(page), "/")
            _, y = n.centre(".kpi")
            n.glisser_doigt(60, y, 330, y)                                   # premier onglet : rien à gauche
            time.sleep(1.2)
            self.assertEqual(n.evaluer(page), "/")
            n.glisser_doigt(330, y, 60, y)
            n.attendre("location.pathname.endsWith('/tableau.html') && document.querySelectorAll('.carte-tableau').length >= 4", 15)
            self.assertEqual(n.evaluer("document.querySelector('.onglets-page [aria-current=page]').textContent"), "Tableau de bord")
            _, y = n.centre(".kpis-tableau")
            n.glisser_doigt(60, y, 330, y)
            n.attendre("location.pathname === '/' && document.querySelectorAll('#table tbody tr[data-uuid]').length > 0", 15)
            self.assertEqual(n.erreurs(), [])

    # --- Lot 2 : Carnet ---------------------------------------------------------------------------------------------------
    PRET = "window.carteCarnet && carteCarnet.loaded() && carteCarnet.getSource('traces') && document.querySelectorAll('#table tbody tr[data-uuid]').length > 0"

    def point_de_trace(self, n, uuid):
        """Point d'écran (dans la page) du départ de la trace `uuid`, et son conteneur."""
        return n.evaluer(f"""(() => {{
          const f = carteCarnet.querySourceFeatures('departs').find((x) => x.properties.uuid === {json.dumps(uuid)});
          const p = carteCarnet.project(f.geometry.coordinates), r = carteCarnet.getCanvas().getBoundingClientRect();
          return [r.left + p.x, r.top + p.y]; }})()""")

    def test_survol_partage_entre_table_et_carte(self):
        """Survol d'une ligne : la trace s'épaissit (état « survol ») ; survol d'une trace à quelques pixels près : sa ligne s'éclaire ;
        le pointeur qui quitte la carte efface tout."""
        etat = "(u) => carteCarnet.getFeatureState({ source: 'traces', id: u }).survol === true"
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.PRET)
            uuid = n.evaluer("document.querySelector('#table tbody tr[data-uuid]').dataset.uuid")
            x, y = self.point_de_trace(n, uuid)
            # un point à 10 px du départ où rien n'est dessiné (ni repère, ni trait) : seule la tolérance de 7 px y trouve la trace
            pres = n.evaluer(f"""(() => {{ const r = carteCarnet.getCanvas().getBoundingClientRect();
              for (let k = 0; k < 16; k++) {{ const a = k * Math.PI / 8, px = {x} - r.left + 10 * Math.cos(a), py = {y} - r.top + 10 * Math.sin(a);
                if (!carteCarnet.queryRenderedFeatures([px, py], {{ layers: ['traces', 'departs'] }}).length) return [r.left + px, r.top + py]; }}
              return null; }})()""")
            self.assertIsNotNone(pres, "aucun point libre autour du départ")
            n.survoler(f'#table tbody tr[data-uuid="{uuid}"] td:nth-child(3)')
            n.attendre(f"({etat})({json.dumps(uuid)})", 5)
            self.assertTrue(n.evaluer(f"document.querySelector('#table tr[data-uuid=\"{uuid}\"]').classList.contains('survol')"))
            n.survoler(".barre .marque")                                       # la table quittée : plus rien de surligné
            n.attendre("!document.querySelector('#table tr.survol')", 5)
            n.pointer(*pres)
            n.attendre(f"document.querySelector('#table tr.survol')?.dataset.uuid === {json.dumps(uuid)}", 5)
            self.assertEqual(n.evaluer("carteCarnet.getCanvas().style.cursor"), "pointer")
            n.survoler(".barre .marque")                                       # hors de la carte
            n.attendre("!document.querySelector('#table tr.survol')", 5)
            self.assertFalse(n.evaluer(f"({etat})({json.dumps(uuid)})"))
            self.assertEqual(n.erreurs(), [])

    def test_bulle_des_vols_sous_le_clic(self):
        """Clic sur une trace : bulle figée listant le ou les vols du point (filet de couleur, lien vers la page du vol, croix) ; clic dans le vide :
        la bulle se ferme."""
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.PRET)
            uuid = n.evaluer("document.querySelector('#table tbody tr[data-uuid]').dataset.uuid")
            x, y = self.point_de_trace(n, uuid)
            n.pointer(x + 3, y - 3, clic=True)
            n.attendre("document.querySelector('.maplibregl-popup .bulle li')", 5)
            liens = n.evaluer("[...document.querySelectorAll('.bulle li a')].map((a) => a.getAttribute('href'))")
            self.assertIn(f"vol.html?id={uuid}", liens)
            self.assertLessEqual(len(liens), 6)
            self.assertTrue(n.evaluer("getComputedStyle(document.querySelector('.bulle li')).borderLeftWidth === '3px'"))
            self.assertIsNotNone(n.evaluer("document.querySelector('.maplibregl-popup-close-button')"))
            vide = n.evaluer("""(() => { const c = carteCarnet.getCanvas(), r = c.getBoundingClientRect();
              for (let y = r.height - 60; y > 60; y -= 37) for (let x = r.width - 80; x > 420; x -= 41)
                if (!carteCarnet.queryRenderedFeatures([[x - 20, y - 20], [x + 20, y + 20]], { layers: ['traces', 'departs'] }).length
                    && !document.elementFromPoint(r.left + x, r.top + y).closest('.maplibregl-ctrl, .maplibregl-popup, .bloc-carte')) return [r.left + x, r.top + y];
              return null; })()""")
            self.assertIsNotNone(vide, "aucun endroit vide trouvé sur la carte")
            n.pointer(*vide, clic=True)
            n.attendre("!document.querySelector('.maplibregl-popup')", 5)
            self.assertEqual(n.erreurs(), [])

    def test_table_et_indicateurs_suivent_la_vue(self):
        """Comme tracker : la table et les indicateurs ne gardent que les vols dont la trace passe dans la vue ; loin de tout, message dédié
        (seuls restent les vols sans trace, qu'aucune position ne permet d'écarter)."""
        with urllib.request.urlopen(f"{self.serveur.url}/api/traces?niveau=0") as reponse:
            traces = {t["uuid"]: t["emprise"] for t in json.load(reponse)["traces"]}
        sans_trace = [v["uuid"] for v in self.vols if v["uuid"] not in traces]
        lignes = "[...document.querySelectorAll('#table tbody tr[data-uuid]')].map((l) => l.dataset.uuid)"
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.PRET)
            self.assertEqual(len(n.evaluer(lignes)), len(self.vols), "vue de départ : toutes les traces")
            uuid, emprise = next(iter(traces.items()))
            o, s_, e, no = emprise
            n.evaluer(f"void carteCarnet.fitBounds([[{o}, {s_}], [{e}, {no}]], {{ padding: 200, duration: 0 }})")
            n.attendre(f"{lignes}.includes({json.dumps(uuid)}) && {lignes}.length < {len(self.vols)}", 5)
            self.assertEqual(n.evaluer("document.getElementById('nombre-table').textContent"), str(len(n.evaluer(lignes))))
            n.evaluer("void carteCarnet.jumpTo({ center: [-35, 40], zoom: 7 })")       # plein Atlantique
            n.attendre(f"{lignes}.length === {len(sans_trace)}", 5)
            if not sans_trace:
                self.assertEqual(n.evaluer("document.querySelector('.vide-table').textContent"), "Aucun vol dans cette partie de la carte.")
            self.assertEqual(n.evaluer("document.getElementById('kpi-vols').textContent"), "0")
            self.assertEqual(n.evaluer("document.getElementById('kpi-vols-libelle').textContent"), "vol")
            self.assertEqual(n.erreurs(), [])

    def test_table_par_tranches_et_colonnes_du_telephone(self):
        """260 vols importés : 200 lignes d'abord, la suite au défilement ; tri départagé par la date ; au téléphone, trois colonnes masquées."""
        connexion = stockage.ouvrir(self.serveur_base())
        try:
            for k in range(260):
                jour = f"2024-03-{1 + k % 28:02d}T{8 + k // 28:02d}:00:00.000000Z"
                fin = f"2024-03-{1 + k % 28:02d}T{8 + k // 28:02d}:19:00.000000Z"
                stockage.importer_vols(connexion, 800_000 + k, fshub_import.construire_vols(vol_fshub(800_000 + k, depart=jour, arrivee=fin), geo(ligne(61))))
        finally:
            connexion.close()
        lignes = "document.querySelectorAll('#table tbody tr[data-uuid]').length"
        try:
            with self.onglet(1400, 900) as n:
                n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.PRET)
                total = len(self.vols) + 260
                self.assertEqual(n.evaluer("document.getElementById('nombre-table').textContent"), str(total))
                self.assertEqual(n.evaluer(lignes), 200)
                n.evaluer("document.getElementById('defilement').scrollTop = 1e6")
                n.attendre(f"{lignes} === {total}", 5)
                n.cliquer("#table thead th:nth-child(5) button")                  # tri par distance : toutes égales, départagées par la date
                n.attendre(f"{lignes} === 200", 5)
                self.assertEqual(n.evaluer("document.getElementById('defilement').scrollTop"), 0)
                dates = n.evaluer("[...document.querySelectorAll('#table tbody tr[data-uuid]')].slice(0, 40).map((l) => l.firstChild.textContent)")
                self.assertGreater(len(set(dates)), 1)
                self.assertEqual(n.erreurs(), [])
            with self.onglet(390, 844) as n:
                n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.PRET)
                caches = n.evaluer("[...document.querySelectorAll('#table thead th')].filter((t) => getComputedStyle(t).display === 'none').map((t) => t.textContent)")
                self.assertEqual(caches, ["Alt. max", "g", "État"])
                self.assertLessEqual(n.evaluer(self.DEBORDEMENT), 0)
        finally:
            connexion = stockage.ouvrir(self.serveur_base())
            try:
                for (uuid,) in connexion.execute("SELECT uuid FROM vols WHERE json_extract(avion, '$.fshub_id') >= 800000").fetchall():
                    stockage.supprimer(connexion, uuid)                       # nouvelle version : les pages suivantes ne gardent pas l'ancienne liste
            finally:
                connexion.close()

    # --- Lot 3 : page d'un vol --------------------------------------------------------------------------------------------
    VOL_PRET = "window.pageVol && pageVol.graphique && pageVol.graphique.dernier && pageVol.carte && pageVol.carte.loaded()"

    def ouvrir_vol(self, n):
        n.aller(f"{self.serveur.url}/vol.html?id={self.avec_atterrissage}&fond=aucun", attendre=self.VOL_PRET)

    def test_zoom_synchronise_et_portion_affichee(self):
        """Molette sur le profil : la carte se recadre sur la portion et les indicateurs « Portion affichée » apparaissent ; carte déplacée : le profil
        montre la portion visible ; Sync coupé (mémorisé) : la carte ne suit plus ; « Vue entière » remet tout."""
        zoom = "pageVol.carte.getZoom()"
        with self.onglet(1400, 900) as n:
            self.ouvrir_vol(n)
            self.assertTrue(n.evaluer("document.getElementById('portion').hidden"))
            avant = n.evaluer(zoom)
            x, y = n.centre("#toile canvas")
            for _ in range(3):
                n.molette(x, y, -600)
                time.sleep(0.2)
            n.attendre("!document.getElementById('portion').hidden", 5)
            self.assertIn("Portion affichée", n.evaluer("document.getElementById('portion').textContent"))
            n.attendre(f"{zoom} > {avant} + 0.5", 5)                                # la carte a suivi le profil
            a, b = n.evaluer("pageVol.portion")
            self.assertGreater(b, a)
            # carte déplacée par l'utilisateur sur le milieu de la trace (loin de l'aéroport, que le tour de piste quitte et retrouve) :
            # le profil montre la portion visible, qui contient ce point
            m = n.evaluer("Math.floor(pageVol.serie.t.length / 2)")
            n.evaluer(f"void pageVol.carte.jumpTo({{ center: [pageVol.serie.lng[{m}], pageVol.serie.lat[{m}]], zoom: 15 }})")
            n.attendre(f"pageVol.portion && pageVol.portion[0] <= {m} && pageVol.portion[1] >= {m}", 5)
            debut, fin = n.evaluer("[pageVol.graphique.vue.debut, pageVol.graphique.vue.fin]")
            self.assertTrue(debut <= n.evaluer(f"pageVol.serie.t[{m}]") <= fin)
            # Sync coupé : mémorisé, et la carte ne suit plus le profil
            n.cliquer("#b-sync")
            self.attendre_serveur(lambda r: r["vol"]["synchro"] is False)
            self.assertEqual(n.evaluer("document.getElementById('b-sync').getAttribute('aria-pressed')"), "false")
            fige = n.evaluer(zoom)
            n.molette(x, y, -300)
            n.attendre("!document.getElementById('portion').hidden", 5)
            time.sleep(0.6)
            self.assertEqual(n.evaluer(zoom), fige)
            n.cliquer("#portion .bouton")                                          # « Vue entière »
            n.attendre("document.getElementById('portion').hidden && pageVol.portion === null", 5)
            self.assertEqual(n.evaluer("pageVol.graphique.vue.fin - pageVol.graphique.vue.debut"),
                             n.evaluer("pageVol.graphique.complet.fin - pageVol.graphique.complet.debut"))
            self.assertEqual(n.erreurs(), [])

    def test_abscisse_temps_ou_distance(self):
        """Profil en distance parcourue : abscisse croissante en milles, choix mémorisé et retrouvé ailleurs ; les marqueurs suivent."""
        with self.onglet(1400, 900) as n:
            self.ouvrir_vol(n)
            self.assertEqual(n.evaluer("pageVol.abscisse"), "temps")
            n.evaluer("document.querySelector('input[name=abscisse][value=distance]').click()")
            n.attendre("pageVol.abscisse === 'distance' && pageVol.graphique.t === pageVol.distanceNm", 5)
            self.attendre_serveur(lambda r: r["vol"]["abscisse"] == "distance")
            fin = n.evaluer("pageVol.graphique.complet.fin")
            self.assertAlmostEqual(fin, n.evaluer("pageVol.distanceNm.at(-1)"), places=6)
            self.assertLess(fin, 1000, "des milles, pas des millisecondes")
            self.assertTrue(all(0 <= m["t"] <= fin for m in n.evaluer("pageVol.graphique.o.marqueurs")))
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:
            self.ouvrir_vol(autre)
            self.assertEqual(autre.evaluer("pageVol.abscisse"), "distance")
            self.assertTrue(autre.evaluer("document.querySelector('input[name=abscisse][value=distance]').checked"))

    def test_pincement_du_profil(self):
        """Deux doigts qui s'écartent sur le profil : zoom avant autour de leur milieu, sans bulle ni glissement parasite."""
        with self.onglet(390, 844) as n:
            self.ouvrir_vol(n)
            largeur = "pageVol.graphique.vue.fin - pageVol.graphique.vue.debut"
            avant = n.evaluer(largeur)
            x, y = n.centre("#toile canvas")
            n.pincer(x, y, 60, 240)
            n.attendre(f"{largeur} < {avant} * 0.6", 5)
            self.assertTrue(n.evaluer("pageVol.graphique.info.hidden"))
            self.assertIsNotNone(n.evaluer("pageVol.portion"))
            self.assertEqual(n.erreurs(), [])

    def test_plein_ecran_carte_et_profil(self):
        """Le bouton plein écran de la carte emmène carte ET profil ; un second appui en sort."""
        with self.onglet(1400, 900) as n:
            self.ouvrir_vol(n)
            actif = "(document.fullscreenElement === document.querySelector('.zone-vol') || document.querySelector('.zone-vol').classList.contains('plein-ecran'))"
            n.cliquer(".maplibregl-ctrl-fullscreen")
            n.attendre(actif, 5)
            self.assertTrue(n.evaluer("document.querySelector('.zone-vol').contains(document.getElementById('zone-profil'))"))
            n.attendre("document.querySelector('.maplibregl-ctrl-shrink')", 5)
            n.cliquer(".maplibregl-ctrl-shrink")
            n.attendre(f"!{actif}", 5)
            self.assertEqual(n.erreurs(), [])

    def test_vol_sur_un_seul_ecran_au_telephone(self):
        """Téléphone : la page ne défile pas, carte et profil se partagent l'écran ; « Stats » fait glisser le volet des statistiques, sa croix le referme."""
        with self.onglet(390, 844) as n:
            self.ouvrir_vol(n)
            self.assertLessEqual(n.evaluer("document.documentElement.scrollHeight - innerHeight"), 0)
            boite = "(s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.top, r.bottom, r.height]; }"
            carte, profil = n.evaluer(f"({boite})('#carte')"), n.evaluer(f"({boite})('#zone-profil')")
            self.assertGreater(carte[2], 150)
            self.assertGreater(profil[2], 150)
            self.assertLessEqual(profil[1], 844 + 1)
            visible = "getComputedStyle(document.getElementById('panneau')).visibility === 'visible'"
            self.assertFalse(n.evaluer(visible))
            n.cliquer("#b-stats")
            n.attendre(f"{visible} && document.querySelector('.vol').classList.contains('stats-ouvert')", 5)
            self.assertEqual(n.evaluer("document.getElementById('b-stats').getAttribute('aria-expanded')"), "true")
            time.sleep(0.4)                                                         # fin de la glissade
            n.cliquer("#panneau .fermer-volet")
            n.attendre("!document.querySelector('.vol').classList.contains('stats-ouvert')", 5)
            self.assertEqual(n.erreurs(), [])

    # --- Lot 4 : tableau de bord ------------------------------------------------------------------------------------------
    TABLEAU_PRET = "window.choixTableau && document.querySelector('.carte-tableau[data-carte=evolution] .zone-graphique svg')"

    def test_indicateurs_365_jours_types_et_metrique(self):
        """Indicateurs des 365 derniers jours (pas de la période) ; un type masqué disparaît de tout le tableau (mémorisé) ; la métrique est mémorisée."""
        url = f"{self.serveur.url}/tableau.html"
        kpi = "[...document.querySelectorAll('#kpi-tableau dt')].map((d) => d.textContent)"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre=self.TABLEAU_PRET)
            self.assertEqual(n.evaluer("document.querySelector('#kpi-tableau .legende-kpi').textContent"), "365 derniers jours")
            self.assertEqual(n.evaluer(kpi)[1:3], ["heures de vol", "distance"])
            self.assertIsNone(n.evaluer("document.querySelector('.barre .kpi')"), "plus d'indicateurs dans la bannière")
            avant = n.evaluer("document.querySelector('#kpi-tableau dd').textContent")
            self.assertNotEqual(avant, "0")
            n.cliquer(".legende.types button[aria-pressed=true]")                    # le seul type présent (avion léger) : tout est masqué
            n.attendre("document.querySelector('#kpi-tableau dd').textContent === '0'", 5)
            self.attendre_serveur(lambda r: r["tableau"]["types_masques"] == ["leger"])
            self.assertEqual(n.evaluer("document.querySelector('.legende.types button').getAttribute('aria-pressed')"), "false")
            n.evaluer("document.querySelector('input[name=metrique][value=distance]').click()")
            self.attendre_serveur(lambda r: r["tableau"]["metrique"] == "distance")
            self.assertEqual(n.erreurs(), [])
        with self.onglet(1400, 900) as autre:
            autre.aller(url, attendre="window.choixTableau && document.querySelector('.legende.types button')")
            self.assertEqual(autre.evaluer("document.querySelector('#kpi-tableau dd').textContent"), "0")
            self.assertTrue(autre.evaluer("document.querySelector('input[name=metrique][value=distance]').checked"))
            autre.cliquer(".legende.types button")
            autre.attendre(f"document.querySelector('#kpi-tableau dd').textContent === {json.dumps(avant)}", 5)

    def test_evolution_molette_glisser_et_par_defaut(self):
        """Évolution : molette = changement d'échelle (mois → semaines), glisser = remonter le temps, mémorisés ; « Par défaut » revient aux 12 mois."""
        url = f"{self.serveur.url}/tableau.html"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre=self.TABLEAU_PRET)
            zone = ".carte-tableau[data-carte=evolution] .zone-graphique"
            self.assertTrue(n.evaluer(f"document.querySelector('[data-carte=evolution] header .bouton').disabled"))
            x, y = n.centre(zone)
            n.molette(x, y, -700)
            n.attendre("choixTableau.evolution.jours < 183", 5)
            n.attendre("document.querySelector('[data-carte=evolution] header small').textContent.endsWith('par semaine')", 5)
            self.attendre_serveur(lambda r: r["tableau"]["evolution"]["jours"] < 183)
            self.glisser_souris(n, x, y, x + 250, y)
            n.attendre("choixTableau.evolution.fin !== null", 5)
            self.attendre_serveur(lambda r: r["tableau"]["evolution"]["fin"] is not None)
            n.cliquer("[data-carte=evolution] header .bouton")
            n.attendre("choixTableau.evolution.jours === 365 && choixTableau.evolution.fin === null", 5)
            self.attendre_serveur(lambda r: r["tableau"]["evolution"] == {"jours": 365, "fin": None})
            self.assertEqual(n.erreurs(), [])

    def glisser_souris(self, n, x0, y0, x1, y1, pas=10):
        n._appeler("input.performActions", {"context": n.contexte, "actions": [{"type": "pointer", "id": "souris", "parameters": {"pointerType": "mouse"},
            "actions": [{"type": "pointerMove", "x": int(x0), "y": int(y0)}, {"type": "pointerDown", "button": 0},
                        *[{"type": "pointerMove", "x": int(x0 + (x1 - x0) * k / pas), "y": int(y0 + (y1 - y0) * k / pas), "duration": 30} for k in range(1, pas + 1)],
                        {"type": "pointerUp", "button": 0}]}]})

    def test_infobulle_survol_et_appui_et_comparaison(self):
        """Info-bulle commune : au survol (souris) d'une colonne, titre et une ligne par type ; au doigt, un appui l'épingle. Comparaison :
        une année masquée (bouton estompé) est mémorisée."""
        url = f"{self.serveur.url}/tableau.html"
        bulle = "document.querySelector('.infobulle-graphique')"
        with self.onglet(1400, 900) as n:
            n.aller(url, attendre=self.TABLEAU_PRET)
            # dernière colonne de l'évolution qui a des vols (l'info-bulle n'a une ligne que par type présent : le mois en cours peut être
            # vide, les vols de démonstration datant de novembre 2026 ; viser la colonne du mois en cours a échoué dès le 01/12/2026)
            r = n.evaluer("""(() => {
              const zone = document.querySelector('[data-carte=evolution] .zone-graphique').getBoundingClientRect();
              const pleines = [...document.querySelectorAll('[data-carte=evolution] .colonne')].filter((g) => g.querySelector('.segment'));
              const b = pleines.at(-1).getBoundingClientRect();
              return [b.left + b.width / 2, zone.top + zone.height / 2]; })()""")
            n.pointer(*r)
            n.attendre(f"!{bulle}.hidden && {bulle}.querySelector('.valeurs div')", 5)
            self.assertIn(":", n.evaluer(f"{bulle}.querySelector('.titre').textContent"))
            n.survoler(".barre .marque")
            n.attendre(f"{bulle}.hidden", 5)
            n.toucher(*r)
            n.attendre(f"!{bulle}.hidden", 5)
            time.sleep(0.5)
            self.assertFalse(n.evaluer(f"{bulle}.hidden"), "épinglée après l'appui")
            annee = n.evaluer("document.querySelector('.legende.annees button').textContent")
            n.cliquer(".legende.annees button")
            self.attendre_serveur(lambda reglages_: reglages_["tableau"]["comparaison"]["masquees"] == [int(annee)])
            self.assertEqual(n.evaluer("document.querySelector('.legende.annees button').getAttribute('aria-pressed')"), "false")
            self.assertEqual(n.erreurs(), [])

    def test_bloc_filtres_comme_tracker(self):
        """Période : Glissante → pastilles 1m 3m 6m 1a 2a ; Année et Mois → listes ; distance : Tout, <, > puis 10, 50, 100 ou 200 NM. La table suit,
        le résumé du bloc le dit, les choix sont mémorisés sur le serveur."""
        lignes = "document.querySelectorAll('#table tbody tr[data-uuid]').length"
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/?fond=aucun", attendre=self.PRET)
            total = n.evaluer(lignes)
            self.assertEqual(n.evaluer("[...document.querySelectorAll('.filtre-periode .segments span')].map((s) => s.textContent)"), ["Glissante", "Année", "Mois", "Tout"])
            n.evaluer("document.querySelector('.filtre-periode input[value=glissante]').click()")
            n.attendre("document.querySelectorAll('.filtre-periode .pastilles span').length === 5", 5)
            self.assertEqual(n.evaluer("[...document.querySelectorAll('.filtre-periode .pastilles span')].map((s) => s.textContent)"), ["1m", "3m", "6m", "1a", "2a"])
            self.attendre_serveur(lambda r: r["periode"] == {"mode": "glissante", "valeur": "1a"})
            n.evaluer("document.querySelector('.filtre-periode input[value=mois]').click()")
            n.attendre("document.querySelectorAll('.filtre-periode select').length === 2", 5)
            n.evaluer("document.querySelector('.filtre-periode input[value=tout]').click()")
            # distance : plus de 200 NM → aucun des vols de démonstration (quelques milles)
            n.evaluer("document.querySelector('.filtre-distance input[value=plus]').click()")
            n.attendre("document.querySelector('.filtre-distance select')", 5)
            self.assertEqual(n.evaluer("[...document.querySelectorAll('.filtre-distance option')].map((o) => o.textContent)"), ["10 NM", "50 NM", "100 NM", "200 NM"])
            n.evaluer("(() => { const s = document.querySelector('.filtre-distance select'); s.value = '200'; s.dispatchEvent(new Event('change')); })()")
            n.attendre(f"{lignes} === 0", 5)
            self.assertIn("> 200 NM", n.evaluer("document.querySelector('.bloc-filtres summary small').textContent"))
            self.attendre_serveur(lambda r: r["distance"] == {"mode": "plus", "seuil": 200})
            n.evaluer("document.querySelector('.filtre-distance input[value=moins]').click()")
            connus = sum(1 for v in self.vols if isinstance((v.get("resume") or {}).get("distance_nm"), (int, float)))
            n.attendre(f"{lignes} === {connus}", 5)                                  # moins de 200 NM : tous ceux dont la distance est connue
            n.evaluer("document.querySelector('.filtre-distance input[value=toutes]').click()")
            n.attendre("!document.querySelector('.filtre-distance select')", 5)
            self.assertEqual(n.erreurs(), [])

    def test_guide_de_l_enregistreur(self):
        """Onglet Enregistreur Windows : ouvert par son ancre, zip à l'adresse du site, témoin qui passe au vert au premier contact."""
        for largeur, hauteur in ((1400, 900), (390, 844)):
            with self.subTest(largeur=largeur), self.onglet(largeur, hauteur) as n:
                n.aller(f"{self.serveur.url}/parametres.html#enregistreur", attendre="document.getElementById('temoin-enregistreur').textContent.includes('elié')")
                self.assertTrue(n.evaluer("document.getElementById('aeroports').hidden && !document.getElementById('enregistreur').hidden"))
                self.assertEqual(n.evaluer("document.querySelectorAll('.etapes > li').length"), 6)
                self.assertLessEqual(n.evaluer(self.DEBORDEMENT), 0)
                lien = n.evaluer("document.getElementById('lien-enregistreur').href")
                with urllib.request.urlopen(lien) as reponse:
                    self.assertIn(f"COCKPIT_URL={self.serveur.url}".encode(), zipfile.ZipFile(io.BytesIO(reponse.read())).read("Cockpit-Enregistreur/.env"))
                self.assertFalse(n.evaluer("document.getElementById('note-adresse').hidden"), "127.0.0.1 : avertissement")
                n.evaluer("(() => { const c = document.getElementById('adresse-site'); c.value = 'http://192.168.1.20:8102'; c.dispatchEvent(new Event('input')); })()")
                self.assertTrue(n.evaluer("document.getElementById('note-adresse').hidden"))
                self.assertIn("192.168.1.20", n.evaluer("document.getElementById('lien-enregistreur').href"))
                contact = urllib.request.Request(f"{self.serveur.url}/api/enregistreur/contact", data=b'{"version": "0.0.1"}', method="POST",
                                                 headers={"Content-Type": "application/json"})
                urllib.request.urlopen(contact).close()
                n.attendre("document.getElementById('temoin-enregistreur').classList.contains('relie')"
                           " && document.querySelector('#message:popover-open')?.textContent.startsWith('Enregistreur relié')", 12)
                self.assertFalse(n.evaluer("document.getElementById('note-version').hidden"), "version plus ancienne que celle du site")
                self.assertEqual(n.erreurs(), [])

    def test_reglages_de_fonctionnement_enregistres_ou_expliques(self):
        saisir = "(() => {{ const c = document.getElementById('reglage-{}'); c.value = '{}'; c.dispatchEvent(new Event('change')); }})()"
        with self.onglet(1400, 900) as n:
            n.aller(f"{self.serveur.url}/parametres.html", attendre="document.getElementById('reglage-inactif_min')")
            n.cliquer("[aria-controls=application]")
            self.assertFalse(n.evaluer("document.getElementById('application').hidden"))
            n.evaluer(saisir.format("inactif_min", 45))
            self.attendre_serveur(lambda r: r["application"]["inactif_min"] == 45)
            n.evaluer(saisir.format("inactif_min", 5000))                             # hors limites : expliqué, valeur en service remise
            n.attendre("document.querySelector('#message.erreur:popover-open')?.textContent.includes('1440')", 5)
            self.assertEqual(n.evaluer("document.getElementById('reglage-inactif_min').value"), "45")
            n.evaluer(saisir.format("seuil_vitesse_sortie_kt", 60))                    # refusé par le serveur seulement (dépasse l'entrée)
            n.attendre("document.querySelector('#message.erreur:popover-open')?.textContent.includes('vitesse de sortie')", 5)
            self.assertEqual(n.evaluer("document.getElementById('reglage-seuil_vitesse_sortie_kt').value"), "25")
            n.cliquer("#application .bouton")
            self.attendre_serveur(lambda r: r["application"] == reglages.REGLAGES_DEFAUT["application"])
            self.assertEqual(n.erreurs(), [])

    def test_compte_fshub_relie_puis_import_suivi(self):
        """Clé refusée : expliquée ; acceptée : le champ se vide et le bouton d'import apparaît ; le bilan arrive en message, les vols au Carnet."""
        import configuration
        from test_fshub import JETON, FauxFsHub
        from test_fshub_import import geo, ligne, vol
        saisir = "document.getElementById('cle-fshub').value = '{}'"
        with FauxFsHub([vol(9001)], {9001: geo(ligne(61))}) as faux, mock.patch.object(configuration, "FSHUB_URL", faux.url):
            for largeur in (1400, 390):
                with self.subTest(largeur=largeur), self.onglet(largeur, 900) as n:
                    n.aller(f"{self.serveur.url}/parametres.html#fshub", attendre="!document.getElementById('form-fshub').hidden")
                    self.assertLessEqual(n.evaluer(self.DEBORDEMENT), 0)
                    self.assertTrue(n.evaluer("document.getElementById('actions-fshub').hidden"))
                    n.evaluer(saisir.format("mauvaise-cle-0123"))
                    n.cliquer("#b-cle-fshub")
                    n.attendre("document.querySelector('#message.erreur:popover-open')?.textContent.includes('refuse cette clé')", 10)
                    n.evaluer(saisir.format(JETON))
                    n.cliquer("#b-cle-fshub")
                    n.attendre("!document.getElementById('actions-fshub').hidden && document.getElementById('form-fshub').hidden", 10)
                    self.assertEqual(n.evaluer("document.getElementById('cle-fshub').value"), "")
                    self.assertIn("Pilote Test", n.evaluer("document.getElementById('faits-fshub').textContent"))
                    self.assertLessEqual(n.evaluer(self.DEBORDEMENT), 0)
                    n.cliquer("#b-fshub")
                    attendu = "1 vol FsHub importé" if largeur == 1400 else "Aucun nouveau vol"
                    n.attendre(f"document.querySelector('#message:popover-open')?.textContent.includes('{attendu}')", 20)
                    n.attendre("!document.getElementById('b-fshub').disabled", 5)
                    self.assertNotIn(JETON, n.evaluer("document.documentElement.outerHTML"))
                    n.cliquer("#b-remplacer-fshub")
                    n.attendre("!document.getElementById('form-fshub').hidden && !document.getElementById('b-annuler-fshub').hidden", 5)
                    urllib.request.urlopen(urllib.request.Request(f"{self.serveur.url}/api/fshub/cle", method="DELETE")).close()
                    self.assertEqual([e for e in n.erreurs() if "422" not in e], [])
        with urllib.request.urlopen(f"{self.serveur.url}/api/vols") as reponse:             # serveur partagé : on rend le carnet comme on l'a trouvé
            for v in json.load(reponse)["vols"]:
                if v["avion"].get("fshub_id") == 9001:
                    urllib.request.urlopen(urllib.request.Request(f"{self.serveur.url}/api/vols/{v['uuid']}", method="DELETE")).close()

    def test_bouton_parametres_et_mise_a_jour_suivie(self):
        """Le bouton de la bannière ouvre Paramètres ; « Mettre à jour » se désactive et son picto tourne pendant la tâche, l'étape s'affiche,
        puis le bilan arrive en message passager (ici un échec du téléchargement : rien n'est modifié)."""
        from sources.ourairports import mise_a_jour as aeroports_maj
        import configuration
        from test_aeroports_maj import Fichiers
        from http.server import ThreadingHTTPServer
        import threading
        http = ThreadingHTTPServer(("127.0.0.1", 0), Fichiers)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        anciens = (configuration.OURAIRPORTS, configuration.OURAIRPORTS_URL)
        tmp = tempfile.TemporaryDirectory()
        try:
            with self.onglet(1400, 900) as n:
                n.aller(*self.pages()["vols"])
                n.cliquer("#b-parametres")
                n.attendre(self.pages()["parametres"][1], 15)
                self.assertTrue(n.evaluer("location.pathname.endsWith('/parametres.html')"))
                self.assertIn("téléchargés le", n.evaluer("document.getElementById('faits-aeroports').textContent"))
                # la tâche part vers un serveur local qui retient sa réponse, puis échoue ; les vrais fichiers ne sont pas visés
                configuration.OURAIRPORTS, configuration.OURAIRPORTS_URL = Path(tmp.name), f"http://127.0.0.1:{http.server_address[1]}/{{}}.csv"
                Fichiers.retenue, Fichiers.echec = threading.Event(), True
                n.cliquer("#b-aeroports")
                n.attendre("document.getElementById('b-aeroports').disabled && document.getElementById('b-aeroports').classList.contains('en-cours')", 5)
                n.attendre("document.getElementById('etape-aeroports').textContent.startsWith('Téléchargement')", 5)
                self.assertGreater(n.evaluer("document.querySelector('#b-aeroports svg').getAnimations().length"), 0, "le picto tourne")
                Fichiers.retenue.set()
                n.attendre("document.querySelector('#message.erreur:popover-open')?.textContent.includes('en échec')", 15)
                n.attendre("!document.getElementById('b-aeroports').disabled", 5)
                self.assertFalse(aeroports_maj.etat()["tache"]["en_cours"])
                self.assertEqual(n.erreurs(), [])
        finally:
            configuration.OURAIRPORTS, configuration.OURAIRPORTS_URL = anciens
            Fichiers.retenue, Fichiers.echec = None, False
            http.shutdown()
            http.server_close()
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
