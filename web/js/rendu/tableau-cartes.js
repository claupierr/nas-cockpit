// Tableau de bord : cartes de la période choisie (avions, qualité des atterrissages, aéroports, taux dans le temps).
import { carte, diagramme, vide } from './tableau-etat.js';
import { atterrissagesDe, parAvion, repartitionClasses } from '../donnees/agregats.js';
import { nomAeroport, parAeroport } from '../donnees/lieux.js';
import { el } from '../noyau/dom.js';
import { CLASSES, dateCourte, dateHeure, forceG, heure, heures, nombre, tauxVertical } from '../noyau/format.js';
import { barresHorizontales, nuage } from './diagrammes.js';

// --- Cartes de la période -------------------------------------------------------------------------------------------
export function carteAvions(vols) {
  const liste = parAvion(vols);
  if (!liste.length) return carte('avions', 'Avions', '', vide('Aucun vol sur cette période.'));
  const max = Math.max(...liste.map((a) => a.secondes));
  const table = el('table', { class: 'liste-avions' }, el('thead', {}, el('tr', {}, ['Avion', 'Heures', 'Vols', 'Atterr.', 'Taux moyen'].map((x) => el('th', {}, x)))),
    el('tbody', {}, liste.map((a) => el('tr', {},
      el('td', {}, a.cle, a.immatriculations.length ? el('small', { style: { color: 'var(--sourdine)', 'margin-left': '6px' } }, a.immatriculations.join(', ')) : null,
        el('i', { class: 'barre-heures', style: { '--couleur': a.couleur, width: `${Math.max(2, (100 * a.secondes) / max)}%` } })),
      el('td', {}, heures(a.secondes)), el('td', {}, nombre(a.vols)), el('td', {}, nombre(a.atterrissages)),
      el('td', {}, a.tauxMoyen === null ? '—' : tauxVertical(-a.tauxMoyen))))));
  return carte('avions', 'Avions', '', el('div', { class: 'defile-x' }, table));
}

export function carteAeroports(vols) {
  const liste = parAeroport(vols);
  if (!liste.length) return carte('aeroports', 'Aéroports', '', vide('Aucun aéroport reconnu sur cette période.'));
  const table = el('table', { class: 'liste-avions' }, el('thead', {}, el('tr', {}, ['Aéroport', 'Départs', 'Arrivées'].map((x) => el('th', {}, x)))),
    el('tbody', {}, liste.slice(0, 12).map((a) => el('tr', {},
      el('td', { title: nomAeroport(a) }, el('strong', {}, a.ident), el('small', { style: { color: 'var(--sourdine)', 'margin-left': '6px' } }, [a.ville, a.pays].filter(Boolean).join(', '))),
      el('td', {}, nombre(a.departs)), el('td', {}, nombre(a.arrivees))))));
  return carte('aeroports', 'Aéroports', `${nombre(liste.length)} visités${liste.length > 12 ? ' · les 12 premiers' : ''}`, el('div', { class: 'defile-x' }, table));
}

export function carteClasses(vols) {
  const repartition = repartitionClasses(vols);
  const total = repartition.reduce((s, c) => s + c.n, 0);
  if (!total) return carte('classes', 'Qualité des atterrissages', '', vide('Aucun atterrissage sur cette période.'));
  const limites = (c, i) => (i === 0 ? `moins de ${c.max} ft/min` : c.max === Infinity ? `plus de ${CLASSES[i - 1].max} ft/min` : `${CLASSES[i - 1].max} à ${c.max} ft/min`);
  return carte('classes', 'Qualité des atterrissages', `${nombre(total)} au total`, diagramme((conteneur, largeur) => barresHorizontales(conteneur, {
    largeur, donnees: repartition.map((c, i) => ({ libelle: c.libelle, valeur: c.n, couleur: c.couleur,
      titre: c.libelle, lignes: [['Taux', limites(c, i)], ['Atterrissages', nombre(c.n)]] })), formatValeur: (v) => nombre(v) })));
}

export function carteTaux(vols) {
  const atterr = atterrissagesDe(vols);
  if (!atterr.length) return carte('taux', 'Taux d’atterrissage dans le temps', '', vide('Aucun atterrissage sur cette période.'), true);
  return carte('taux', 'Taux d’atterrissage dans le temps', 'ft/min · les atterrissages doux sont en haut', diagramme((conteneur, largeur) => nuage(conteneur, {
    largeur, points: atterr.map((a) => ({ t: a.t, valeur: Math.abs(a.vz_contact), couleur: a.classe.couleur, titre: `${dateHeure(a.t)} · ${a.avion}`,
      lignes: [['Taux', tauxVertical(a.vz_contact)], ['g', forceG(a.g)], ['Qualité', a.classe.libelle]], ouvrir: () => { location.href = `vol.html?id=${a.uuid}`; } })),
    bandes: CLASSES.map((c, i) => ({ de: i ? CLASSES[i - 1].max : 0, a: c.max, couleur: c.couleur, libelle: c.libelle })),
    formatX: (x, etendue) => (etendue < 2 * 86_400_000 ? heure(x).slice(0, 5) : dateCourte(x)), formatY: (v) => `${v}`,
  })), true);
}
