// Tableau de bord : carte « Comparaison des années », cumul jour par jour depuis le 1er janvier, une couleur fixe par année.
import { aujourdhui, carte, choix, memoriser } from './tableau-etat.js';
import { courbes, GAUCHE, L } from './tableau-graphiques.js';
import { rendre } from './tableau-rendu.js';
import { COMPARAISON_DEFAUT, cumulsParAnnee, JOURS_COMPARAISON_MIN, MOIS_COURTS } from '../donnees/evolution.js';
import { zoneGraphique } from '../gestes/zone-graphique.js';
import { el } from '../noyau/dom.js';
import { picto } from '../noyau/pictos.js';

// --- Comparaison des années : cumul jour par jour depuis le 1er janvier ----------------------------------------------
// Couleur fixe par année (année modulo 8), dans un ordre qui fait se suivre des teintes très contrastées (comme tracker).
const COULEURS_ANNEES = ['#0070C0', '#FFC000', '#00B050', '#FF0000', '#00B0F0', '#FFFF00', '#C00000', '#92D050'];

const TEINTES_CLAIRES = new Set(['#FFFF00']);

const couleurAnnee = (an) => COULEURS_ANNEES[an % COULEURS_ANNEES.length];

const LIBELLES_JOURS = Array.from({ length: 366 }, (_, k) => { const d = new Date(2024, 0, 1 + k); return `${d.getDate()} ${MOIS_COURTS[d.getMonth()]}`; });

export function carteComparaison(vols, metrique) {
  const c = choix.comparaison;
  const annees = cumulsParAnnee(vols, metrique.valeur, aujourdhui());
  const series = annees.filter((a) => !c.masquees.includes(a.annee)).map((a) => {
    const couleur = couleurAnnee(a.annee);
    return { nom: String(a.annee), valeurs: a.valeurs, actuelle: a.actuelle, dernier: a.dernier, couleur, claire: TEINTES_CLAIRES.has(couleur) };
  });
  const parDefaut = el('button', { type: 'button', class: 'bouton petit', title: 'Voir toute l’année',
    onclick: () => { choix.comparaison.vue = { ...COMPARAISON_DEFAUT }; redessiner(); memoriser(); } }, picto('retablir'), 'Par défaut');
  let graphique = null;
  const redessiner = () => {
    const { debut, jours } = choix.comparaison.vue;
    if (series.length) {
      const dessin = courbes(LIBELLES_JOURS, series, metrique, [debut, jours]);
      graphique.afficher(dessin.racine, dessin.survol);
    } else {
      graphique.afficher(el('p', { class: 'aide vide' }, 'Aucun vol pour ces choix.'), null);
    }
    parDefaut.disabled = debut === COMPARAISON_DEFAUT.debut && jours === COMPARAISON_DEFAUT.jours;
  };
  graphique = zoneGraphique({
    titre: 'Glisser pour se déplacer ; molette ou pincement pour zoomer',
    geometrie: () => ({ gauche: GAUCHE, largeur: L }),
    vue: () => [choix.comparaison.vue.debut, choix.comparaison.vue.jours],
    regler: (debut, etendue) => {
      const jours = Math.round(Math.min(COMPARAISON_DEFAUT.jours, Math.max(JOURS_COMPARAISON_MIN, etendue)));
      choix.comparaison.vue = { jours, debut: Math.round(Math.min(COMPARAISON_DEFAUT.jours - jours, Math.max(0, debut)) * 1000) / 1000 };
    },
    redessiner,
    memoriser,
  });
  redessiner();
  const legende = el('ul', { class: 'legende annees' }, annees.map(({ annee }) => {
    const masquee = c.masquees.includes(annee);
    return el('li', {}, el('button', { type: 'button', 'aria-pressed': String(!masquee), style: { '--couleur': couleurAnnee(annee) },
      onclick: () => { c.masquees = masquee ? c.masquees.filter((x) => x !== annee) : [...c.masquees, annee].sort((a, b) => a - b); rendre(); } }, String(annee)));
  }));
  return carte('comparaison', 'Comparaison des années', 'cumul jour par jour depuis le 1er janvier', el('div', {}, graphique.zone, legende), true, parDefaut);
}
