// Tableau de bord : commandes (filtre des types d'aéroplanes, métrique, période des cartes du bas) et indicateurs des 365 derniers jours.
import { aujourdhui, choix, etat, METRIQUES, PERIODES } from './tableau-etat.js';
import { rendre } from './tableau-rendu.js';
import { aeronefDe } from '../donnees/avions.js';
import { jour, JOUR_MS, jourDuVol } from '../donnees/evolution.js';
import { el } from '../noyau/dom.js';
import { heures, milles, nombre } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';

// --- Filtres : types d'aéroplanes (légende cliquable) et métrique -------------------------------------------------
export const retenus = () => { const masques = new Set(choix.types_masques); return etat.vols.filter((v) => !masques.has(aeronefDe(v).type)); };

export function filtreTypes() {
  const presents = new Map();
  for (const v of etat.vols) { const a = aeronefDe(v); if (!presents.has(a.type)) presents.set(a.type, a); }
  const types = [...presents.values()].sort((x, y) => (x.rang ?? 99) - (y.rang ?? 99));
  return el('ul', { class: 'legende types', 'aria-label': 'Types d’aéroplanes affichés' }, types.map((a) => {
    const masque = choix.types_masques.includes(a.type);
    return el('li', {}, el('button', { type: 'button', 'aria-pressed': String(!masque), style: { '--couleur': a.couleur }, title: masque ? `Afficher : ${a.type_nom}` : `Masquer : ${a.type_nom}`,
      onclick: () => { choix.types_masques = masque ? choix.types_masques.filter((x) => x !== a.type) : [...choix.types_masques, a.type]; rendre(); } }, a.type_nom));
  }));
}

export const choixMetrique = () => el('div', { class: 'segments petits', role: 'radiogroup', 'aria-label': 'Métrique' },
  Object.entries(METRIQUES).map(([valeur, m]) => el('label', { title: m.libelle },
    el('input', { type: 'radio', name: 'metrique', value: valeur, checked: choix.metrique === valeur, 'aria-label': m.libelle,
      onchange: () => { choix.metrique = valeur; rendre(); } }), el('span', {}, picto(m.picto)))));

export const choixPeriode = () => el('div', { class: 'segments', role: 'radiogroup', 'aria-label': 'Période des cartes du bas', id: 'periode' },
  PERIODES.map((p) => el('label', {},
    el('input', { type: 'radio', name: 'periode', value: p.id, checked: p.id === choix.periode, onchange: () => { choix.periode = p.id; rendre(); } }),
    el('span', {}, p.libelle))));

export function indicateurs(vols) {
  const debut = jour(new Date(aujourdhui() - 364 * JOUR_MS));
  const recents = vols.filter((v) => jourDuVol(v) >= debut);
  const somme = (f) => recents.reduce((s, v) => s + f(v), 0);
  const kpi = (valeur, libelle) => el('div', {}, el('dt', {}, libelle), el('dd', {}, valeur));
  const atterr = somme((v) => v.nbAtterrissages);
  document.getElementById('kpi-tableau').replaceChildren(el('p', { class: 'legende-kpi' }, '365 derniers jours'),
    el('dl', { class: 'kpi-tableau', 'aria-live': 'polite' },
      kpi(nombre(recents.length), recents.length > 1 ? 'vols' : 'vol'), kpi(heures(somme((v) => v.resume.duree_vol_s)), 'heures de vol'),
      kpi(milles(somme((v) => v.resume.distance_nm ?? 0)), 'distance'), kpi(nombre(atterr), atterr > 1 ? 'atterrissages' : 'atterrissage')));
}
