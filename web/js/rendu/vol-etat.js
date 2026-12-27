// Page d'un vol : état partagé (vol chargé, série, analyse, carte, profil, portion), séries du profil, chargement des données, contenu commun
// des info-bulles de la carte et du profil.

import { lire } from '../noyau/api.js';
import { el } from '../noyau/dom.js';
import { chrono, forceG, milles, noeuds, pieds, tauxVertical } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';
import { modifier, reglages } from '../noyau/reglages.js';
import { terrain } from '../donnees/terrain.js';

export const id = new URLSearchParams(location.search).get('id');
if (!id) throw new Error('Aucun vol demandé : adresse sans « ?id=… »');

// Altitude et terrain partagent une échelle (l'écart entre les deux est la hauteur au-dessus du sol) ; le terrain est un aplat gris, comme
// l'altitude du profil de tracker. La hauteur sol n'est plus une courbe du profil (`profil: false`) : elle reste pour colorer la trace et
// dans les info-bulles quand elle la colore.
const ALTITUDES = ['alt_mer', 'terrain'];
export const SERIES = [
  // picto : repère de la grandeur dans les info-bulles, dans sa couleur, comme tracker
  { cle: 'alt_mer', nom: 'Altitude', unite: 'ft', couleur: '#1c7ed6', format: pieds, echelleAvec: ALTITUDES, picto: 'avion' },
  { cle: 'terrain', nom: 'Terrain', unite: 'ft', couleur: '#495057', format: pieds, echelleAvec: ALTITUDES, aplat: true, picto: 'montagne' },
  { cle: 'alt_sol', nom: 'Hauteur sol', unite: 'ft', couleur: '#37b24d', format: pieds, picto: 'hauteur', profil: false },
  { cle: 'vs_sol', nom: 'Vitesse sol', unite: 'kt', couleur: '#e8590c', format: noeuds, picto: 'vitesse' },
  { cle: 'vz', nom: 'Taux vertical', unite: 'ft/min', couleur: '#7048e8', format: tauxVertical, zero: true, picto: 'tauxv' },
  { cle: 'g', nom: 'g', unite: 'g', couleur: '#c92a2a', format: forceG, picto: 'force' },
];

export const MARGES_VOL = { top: 60, bottom: 50, left: 60, right: 60 };       // marge de la trace dans la carte

export const e = { detail: null, analyse: null, donnees: null, serie: null, carte: null, graphique: null, distanceNm: null, bulleSurvol: null, bulleFigee: null,
  actives: [], coloration: 'aucune', abscisse: 'temps', portion: null,      // portion : [a, b], indices des mesures affichées (null : vol entier)
  segments: null, blocFonds: null, en3d: false };   // segments colorés de la trace (vol-carte.js), bloc des fonds, vue 3D active (vol-3d.js)

globalThis.pageVol = e;          // pour la console du navigateur et les tests (carte, profil, portion)

// --- Données --------------------------------------------------------------------------------------------------
export async function charger() {
  const [detail, donnees] = await Promise.all([
    lire(`/api/vols/${id}`),
    lire(`/api/vols/${id}/serie`).catch((erreur) => { if (erreur.statut === 404) return null; throw erreur; }),
  ]);
  e.detail = detail;
  e.donnees = donnees;
  e.serie = donnees?.serie?.t?.length ? donnees.serie : null;
  if (e.serie?.alt_mer) e.serie.terrain = terrain(e.serie.alt_mer, e.serie.alt_sol);
  e.analyse = detail.analyse?.resultat ?? donnees?.analyse ?? null;
}

// Vol importé de FsHub : pas d'altitude, d'heure par point ni de g ; les pages ne proposent que ce qui existe.
export const importe = () => e.analyse?.source?.nom === 'fshub';

export const disponible = (cle) => Boolean(e.serie?.[cle]?.some((v) => v !== null && v !== undefined));

export const seriesDisponibles = () => SERIES.filter((x) => x.profil !== false && disponible(x.cle));

const auProfil = (cle) => SERIES.some((x) => x.cle === cle && x.profil !== false);

// Courbes affichées : le choix mémorisé de l'utilisateur, limité à ce que ce vol possède (au moins une, la première disponible sinon).
export const actifs = () => {
  const voulues = reglages.vol.variables.filter((cle) => auProfil(cle) && disponible(cle));
  return voulues.length ? voulues : seriesDisponibles().slice(0, 1).map((x) => x.cle);
};

// Variable de coloration : celle mémorisée, ou la vitesse (sinon couleur unie) quand ce vol n'a pas la grandeur demandée.
export const colorationEffective = () => {
  const demande = reglages.vol.couleur;
  return demande === 'aucune' || disponible(demande) ? demande : (disponible('vs_sol') ? 'vs_sol' : 'aucune');
};

// Distance parcourue depuis le début de la série, en milles (pour le titre des info-bulles : « 12:05 · 19,9 NM »).
export function distancesCumulees(s) {
  const r = 3440.065, rad = Math.PI / 180;
  const cumul = [0];
  let precedent = null;
  for (let i = 0; i < s.t.length; i++) {
    if (i > 0) cumul.push(cumul[i - 1]);
    if (s.lat[i] === null || s.lng[i] === null) continue;
    if (precedent !== null) {
      const [la1, lo1] = [s.lat[precedent] * rad, s.lng[precedent] * rad], [la2, lo2] = [s.lat[i] * rad, s.lng[i] * rad];
      const h = Math.sin((la2 - la1) / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin((lo2 - lo1) / 2) ** 2;
      cumul[i] += 2 * r * Math.asin(Math.min(1, Math.sqrt(h)));
    }
    precedent = i;
  }
  return cumul;
}

// Contenu commun des info-bulles de la carte et du profil (comme tracker) : titre « temps · distance », puis une ligne par grandeur affichée
// dans le profil, plus celle qui colore la carte, dans l'ordre des séries ; un picto dans la couleur de la grandeur.
export function contenuBulle(i) {
  const s = e.serie;
  const cles = new Set(e.actives);
  if (e.coloration !== 'aucune') cles.add(e.coloration);
  const lignes = SERIES.filter((x) => cles.has(x.cle) && s[x.cle]?.[i] !== null && s[x.cle]?.[i] !== undefined).map((x) => el('div', { style: { '--couleur': x.couleur } },
    el('dt', { title: x.nom }, picto(x.picto), el('span', { class: 'invisible' }, x.nom)),
    el('dd', {}, x.format(s[x.cle][i]))));
  return el('div', { class: 'contenu-bulle' }, el('p', { class: 'titre' }, [chrono(s.t[i]), e.distanceNm ? milles(e.distanceNm[i]) : null].filter(Boolean).join(' · ')),
    el('dl', { class: 'valeurs-bulle' }, lignes));
}

export const absolu = (t) => e.serie.debut + t;        // décalage de la série (ms) → heure UTC (ms)

export const relatif = (t) => t - e.serie.debut;       // heure UTC (ms) → décalage de la série

// --- Carte -----------------------------------------------------------------------------------------------------
// Coloration de la trace : la variable choisie, en dégradé continu ou en paliers (seuils et couleurs réglables), calculée sur les
// mesures du vol (coloration.js). Les choix sont mémorisés sur le serveur (réglages `vol`).
export const page = { colo: null, avancee: false, paletteOuverte: null, legendeVue: false, erreurSeuils: null };

export const modifierVol = (changement) => modifier({ vol: { ...reglages.vol, ...changement } });
