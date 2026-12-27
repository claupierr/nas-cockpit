// Tableau de bord : périodes, métriques et cartes ; choix de l'utilisateur (mémorisés sur le serveur, réglage `tableau`) ; vols retenus ;
// diagrammes à redessiner à la largeur réelle ; carte repliable.
import { date, jour } from '../donnees/evolution.js';
import { animerRepli, marquerRepli } from '../gestes/repli.js';
import { el } from '../noyau/dom.js';
import { heures, milles, nombre } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';
import { modifier, reglages } from '../noyau/reglages.js';

export const PERIODES = [{ id: '6', libelle: '6 mois', mois: 6 }, { id: '12', libelle: '12 mois', mois: 12 }, { id: '24', libelle: '24 mois', mois: 24 }, { id: 'tout', libelle: 'Tout', mois: null }];

// Grandeur des graphiques Évolution et Comparaison, dans l'ordre des indicateurs (identifiants : reglages.py, METRIQUES_TABLEAU).
export const METRIQUES = {
  vols: { libelle: 'Vols', picto: 'avion', entier: true, valeur: () => 1, format: (n) => nombre(n) },
  heures: { libelle: 'Heures de vol', picto: 'temps', valeur: (v) => v.resume.duree_vol_s / 3600, format: (h) => heures(h * 3600) },
  distance: { libelle: 'Distance', picto: 'distance', valeur: (v) => v.resume.distance_nm ?? 0, format: (nm) => milles(nm) },
  atterrissages: { libelle: 'Atterrissages', picto: 'atterrissage', entier: true, valeur: (v) => v.nbAtterrissages, format: (n) => nombre(n) },
};

const CARTES = ['evolution', 'comparaison', 'avions', 'classes', 'aeroports', 'taux'];

// Choix de l'utilisateur : un seul objet, rempli par initialiserChoix() une fois les réglages lus (pages/tableau.js), dans l'ordre des réglages.
export const choix = {};
let memorise = '';
export function initialiserChoix() {
  const t = reglages.tableau;
  Object.assign(choix, {
    periode: t.periode, metrique: t.metrique, types_masques: [...t.types_masques], evolution: { ...t.evolution },
    comparaison: { masquees: [...t.comparaison.masquees], vue: { ...t.comparaison.vue } }, replies: t.replies.filter((c) => CARTES.includes(c)),
  });
  memorise = JSON.stringify(choix);
}

// Un seul envoi par changement réel (les gestes appellent memoriser à leur fin).
export function memoriser() {
  const texte = JSON.stringify(choix);
  if (texte !== memorise) { memorise = texte; modifier({ tableau: JSON.parse(texte) }); }
}

export const etat = { vols: [] };     // vols réels (qui ont volé), avec leur nombre d'atterrissages

export const dessins = [];   // [conteneur, fonction(largeur)] : refaits quand la fenêtre change de taille

export function diagramme(dessiner) {
  const conteneur = el('div', { class: 'conteneur-diagramme' });
  dessins.push([conteneur, dessiner]);
  return conteneur;
}

export function dessinerTout() {
  for (const [conteneur, dessiner] of dessins) if (conteneur.clientWidth > 0) dessiner(conteneur, Math.round(conteneur.clientWidth));
}

// Carte repliable : un clic sur l'en-tête (hors boutons) ou sur le chevron la replie d'un mouvement animé (repli.js) ; l'état est
// mémorisé sur le serveur (`tableau.replies`). Une carte repliée n'est pas dessinée (largeur nulle) : au dépliage, on dessine
// avant de mesurer la hauteur à atteindre. `actions` : boutons à droite de l'en-tête (« Par défaut »).
export function carte(id, titre, sous, contenu, large = false, actions = null) {
  const replie = choix.replies.includes(id);
  const section = el('section', { class: `carte-tableau${large ? ' ensemble' : ''}${replie ? ' replie' : ''}`, 'data-carte': id });
  marquerRepli(section, replie);
  const bouton = el('button', { type: 'button', class: 'replier', 'aria-expanded': String(!replie), 'aria-controls': `contenu-${id}` },
    picto('chevron'), titre);
  const basculer = () => animerRepli(section, !section.classList.contains('replie'), {
    appliquer: (ferme) => {
      section.classList.toggle('replie', ferme);
      bouton.setAttribute('aria-expanded', String(!ferme));
      if (!ferme) dessinerTout();
    },
    apres: (ferme) => {
      choix.replies = ferme ? [...choix.replies.filter((x) => x !== id), id] : choix.replies.filter((x) => x !== id);
      memoriser();
    },
  });
  section.append(
    el('header', { onclick: (e) => { if (!e.target.closest('.bouton')) basculer(); } }, el('h2', {}, bouton, sous ? (typeof sous === 'string' ? el('small', {}, sous) : sous) : null), actions),
    el('div', { class: 'repliable', id: `contenu-${id}` }, contenu));
  return section;
}

export const vide = (texte) => el('p', { class: 'vide-carte' }, texte);

// --- Indicateurs : 365 derniers jours, selon le filtre des types, quelle que soit la métrique ----------------------------
export const aujourdhui = () => date(jour(new Date())).getTime();
