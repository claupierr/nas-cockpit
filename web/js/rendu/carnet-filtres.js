// Carnet : bloc Filtres posé sur la carte (période, distance, menu des avions), présenté comme celui de tracker.
import { el } from '../noyau/dom.js';
import { modifier, reglages } from '../noyau/reglages.js';
import { animerRepli, brancherDetails, marquerRepli } from '../gestes/repli.js';
import { arbre, basculer, classementDisponible, comptes, elaguer, etat as etatNoeud, toutMasquer } from '../donnees/avions.js';
import { CHOIX_GLISSANTS, MOIS, SEUILS_DISTANCE, libelleDistance, libellePeriode } from '../donnees/filtres.js';
import { liste, segments } from './controles.js';
import { etat } from './carnet-etat.js';
import { actualiser } from './carnet-carte.js';

// --- Filtres ------------------------------------------------------------------------------------------------
// Bloc Filtres : sur grand écran son repli est mémorisé sur le serveur ; sur téléphone la carte est trop petite pour qu'il reste
// ouvert (il recouvrirait les réglages du fond) : il démarre replié et son état reste local à la page, comme dans tracker.
const telephone = matchMedia('(max-width: 860px)');

let filtresRepliesTel = true;

const filtresReplies = () => (telephone.matches ? filtresRepliesTel : reglages.filtres_replie);

const memoriserFiltres = (replie) => { if (telephone.matches) filtresRepliesTel = replie; else modifier({ filtres_replie: replie }); };

// Menu déroulant des avions : types d'aéroplanes → familles → sous-types, avec cases à trois états (tout, rien, partiel). Un clic sur la case d'un
// niveau coche ou décoche tout ce qu'il contient. Le choix est mémorisé sur le serveur (`avions_masques`, clés « type/famille/sous-type »).
const menuAvionsEtat = { ouvert: false, deplies: new Set(), defilement: 0 };

function menuAvions(racine) {
  if (!classementDisponible(etat.vols)) {
    return el('p', { class: 'note' }, 'Classement des avions indisponible : le service n’a pas encore la dernière version (redémarrer cockpit-web). Aucun filtre n’est enregistré en attendant.');
  }
  const nb = comptes(racine, etat.masques);
  const garder = () => { const ancien = document.querySelector('.arbre-avions'); if (ancien) menuAvionsEtat.defilement = ancien.scrollTop; };
  const changer = (suivant) => { garder(); etat.masques = elaguer(racine, suivant); modifier({ avions_masques: [...etat.masques] }); actualiser(); };
  const caseDe = (noeud, couleur) => {
    const e = etatNoeud(noeud, etat.masques);
    const champ = el('input', { type: 'checkbox', checked: e === 'tous', 'aria-label': noeud.nom, onchange: () => changer(basculer(noeud, etat.masques)) });
    champ.indeterminate = e === 'partiel';
    return el('label', { class: `case-noeud${e === 'aucun' ? ' inactif' : ''}` }, champ, couleur ? el('i', { class: 'pt', style: { '--couleur': couleur } }) : null,
      el('span', { class: 'nom' }, noeud.nom), el('small', {}, String(noeud.n)));
  };
  // nœud dépliable (animé comme les autres replis) ; un nœud sans enfant n'est qu'une ligne
  const noeudDe = (noeud, enfants, couleur, niveau) => {
    if (!enfants) return el('li', { class: `feuille niveau-${niveau}` }, caseDe(noeud, couleur));
    const d = el('details', { class: `noeud niveau-${niveau}`, open: menuAvionsEtat.deplies.has(noeud.cle),
      ontoggle: (ev) => { if (ev.target.open) menuAvionsEtat.deplies.add(noeud.cle); else menuAvionsEtat.deplies.delete(noeud.cle); } },
    el('summary', {}, el('span', { class: 'chevron', 'aria-hidden': 'true' }), caseDe(noeud, couleur)), el('ul', {}, enfants));
    brancherDetails(d);
    return el('li', {}, d);
  };
  const lignes = racine.map((t) => noeudDe(t, t.familles.map((f) => (f.sousTypes.length === 1
    ? noeudDe(f.sousTypes[0], null, null, 2)                                  // une famille à un seul sous-type : une seule ligne
    : noeudDe(f, f.sousTypes.map((x) => noeudDe(x, null, null, 3)), null, 2))), t.couleur, 1));
  const menu = el('details', { class: 'menu-avions', open: menuAvionsEtat.ouvert, ontoggle: (ev) => { menuAvionsEtat.ouvert = ev.target.open; } },
    el('summary', {}, el('span', {}, 'Choisir les avions'), el('small', {}, nb.masques ? `${nb.total - nb.masques} sur ${nb.total} sous-types` : 'tous'), el('span', { class: 'chevron', 'aria-hidden': 'true' })),
    el('div', { class: 'arbre-avions' },
      el('div', { class: 'outils-arbre' },
        el('button', { type: 'button', class: 'bouton discret', onclick: () => changer(new Set()) }, 'Tout afficher'),
        el('button', { type: 'button', class: 'bouton discret', onclick: () => changer(toutMasquer(racine)) }, 'Tout masquer')),
      el('ul', { class: 'arbre', role: 'tree' }, lignes)));
  brancherDetails(menu);
  return menu;
}

// Période : glissante (pastilles 1m 3m 6m 1a 2a), une année, un mois d'une année, ou tout. Le premier choix d'un mode prend l'année
// (et le mois) du vol le plus récent.
function filtrePeriode() {
  const periode = reglages.periode;
  const changer = (nouvelle) => { modifier({ periode: nouvelle }); actualiser(); };
  const plusRecent = new Date(Math.max(...etat.vols.map((v) => v.debut_utc), Date.now() - 1));
  const annees = [...new Set([...etat.vols.map((v) => new Date(v.debut_utc).getFullYear()), new Date().getFullYear()])]
    .sort((a, b) => b - a).map((a) => ({ valeur: a, libelle: String(a) }));
  const parDefaut = {
    glissante: { mode: 'glissante', valeur: '1a' },
    annee: { mode: 'annee', annee: plusRecent.getFullYear() },
    mois: { mode: 'mois', annee: plusRecent.getFullYear(), mois: plusRecent.getMonth() + 1 },
    tout: { mode: 'tout' },
  };
  let detail = null;
  if (periode.mode === 'glissante') {
    detail = segments('Durée', CHOIX_GLISSANTS.map((c) => ({ valeur: c.valeur, libelle: c.court, titre: c.libelle })),
      periode.valeur, (valeur) => changer({ mode: 'glissante', valeur }), 'pastilles');
  } else if (periode.mode === 'annee') {
    detail = liste('Année', annees, periode.annee, (annee) => changer({ mode: 'annee', annee }));
  } else if (periode.mode === 'mois') {
    detail = el('div', { class: 'ligne' },
      liste('Mois', MOIS.map((m, i) => ({ valeur: i + 1, libelle: m })), periode.mois, (mois) => changer({ ...periode, mois })),
      liste('Année', annees, periode.annee, (annee) => changer({ ...periode, annee })));
  }
  return el('section', { class: 'filtre-periode' },
    segments('Type de période', [{ valeur: 'glissante', libelle: 'Glissante' }, { valeur: 'annee', libelle: 'Année' },
      { valeur: 'mois', libelle: 'Mois' }, { valeur: 'tout', libelle: 'Tout' }], periode.mode ?? 'tout', (mode) => changer(parDefaut[mode])),
    detail);
}

// Distance, sur une seule ligne : Tout, < ou > (moins de, plus de) puis le seuil : 10, 50, 100 ou 200 NM.
function filtreDistance() {
  const { mode, seuil } = reglages.distance;
  const changer = (changement) => { modifier({ distance: { ...reglages.distance, ...changement } }); actualiser(); };
  return el('section', { class: 'filtre-distance' },
    segments('Distance', [{ valeur: 'toutes', libelle: 'Tout', titre: 'Toutes les distances' },
      { valeur: 'moins', libelle: '<', titre: 'Moins de' }, { valeur: 'plus', libelle: '>', titre: 'Plus de' }],
    mode, (valeur) => changer({ mode: valeur })),
    mode === 'toutes' ? null : liste('Seuil', SEUILS_DISTANCE.map((nm) => ({ valeur: nm, libelle: `${nm} NM` })), seuil, (valeur) => changer({ seuil: valeur })));
}

export function rendreFiltres() {
  const conteneur = document.getElementById('filtres');
  const racine = arbre(etat.vols);
  // le bloc se replie d'un mouvement animé (repli.js) : le clic sur le titre remplace le comportement natif de <details>
  const nb = comptes(racine, etat.masques);
  const resume = [libellePeriode(reglages.periode), libelleDistance(reglages.distance), nb.masques ? 'avions filtrés' : null].filter(Boolean).join(', ');
  const replier = (e) => {
    e.preventDefault();
    animerRepli(conteneur, !filtresReplies(), {
      appliquer: (replie) => { conteneur.querySelector('details').open = !replie; },
      apres: memoriserFiltres,
    });
  };
  marquerRepli(conteneur, filtresReplies());
  conteneur.replaceChildren(el('details', { open: !filtresReplies() },
    el('summary', { onclick: replier }, el('span', {}, 'Filtres'), el('small', {}, resume)),
    filtrePeriode(), filtreDistance(),
    racine.length ? el('section', {}, el('h2', {}, 'Avions'), menuAvions(racine)) : null));
  const arbreAffiche = conteneur.querySelector('.arbre-avions');
  if (arbreAffiche) arbreAffiche.scrollTop = menuAvionsEtat.defilement;
}

// Écran qui passe de téléphone à ordinateur (ou l'inverse) : le bloc est refait. Branché par la page, une fois les réglages lus.
export function brancherFiltres() {
  telephone.addEventListener('change', () => rendreFiltres());
}
