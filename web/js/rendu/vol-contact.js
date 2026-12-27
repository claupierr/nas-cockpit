// Page d'un vol : fenêtre du détail d'un contact (décollage ou atterrissage) à pleine cadence, ouverte aussi par lien direct.
import { e } from './vol-etat.js';
import { el } from '../noyau/dom.js';
import { classeAtterrissage, forceG, heure, noeuds, nombre, pieds, tauxVertical, TYPES_ATTERRISSAGE } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';
import { GraphiqueTemps } from './graphique.js';

// --- Détail d'un contact ---------------------------------------------------------------------------------------
export function ouvrirContact(type, indice) {
  const fenetre = e.donnees.fenetres.find((f) => f.type === type && f.indice === indice);
  const x = (type === 'decollage' ? e.analyse.decollages : e.analyse.atterrissages)[indice];
  const p = e.analyse.parametres;
  const decollage = type === 'decollage';
  const dialogue = document.getElementById('fenetre-contact');
  const classe = decollage ? null : classeAtterrissage(x.vz_contact);
  document.getElementById('titre-contact').textContent = `${decollage ? 'Décollage' : (TYPES_ATTERRISSAGE[x.type] ?? 'Atterrissage')} de ${heure(x.t)}`;
  document.getElementById('puces-contact').replaceChildren(classe ? el('span', { class: 'puce', style: { '--couleur': classe.couleur } }, classe.libelle) : '');
  const lectures = decollage
    ? [['Vitesse sol', noeuds(x.vs_sol)], ['Course dès', heure(x.t_debut_course)]]
    : [['Taux', tauxVertical(x.vz_contact)], ['g', forceG(x.g)], ['Vitesse sol', noeuds(x.vs_sol)], ['Rebonds', nombre(x.rebonds)], ['g maximum (1 s)', forceG(x.g_max_1s)]];
  document.getElementById('valeurs-contact').replaceChildren(...lectures.flatMap(([k, v]) => [el('div', {}, el('dt', {}, k), el('dd', {}, v))]));
  const serie = (cle, nom, unite, couleur, format, plus = {}) => ({ cle, nom, unite, couleur, format, ...plus });
  const panneaux = [
    { titre: 'Taux vertical (ft/min)', poids: 1.3, series: [serie('vz', 'Taux vertical', 'ft/min', '#7048e8', tauxVertical, { zero: true })] },
    { titre: decollage ? 'Facteur de charge (g)' : `Facteur de charge (g) — moyenne sur −${p.g_fenetre_avant_ms} à +${p.g_fenetre_apres_ms} ms`, series: [serie('g', 'g', 'g', '#c92a2a', forceG)],
      zones: decollage ? [] : [{ de: -p.g_fenetre_avant_ms, a: p.g_fenetre_apres_ms }] },
    { titre: 'Hauteur sol (ft) et contact avec le sol', series: [serie('alt_sol', 'Hauteur sol', 'ft', '#37b24d', pieds, { min: 0 }),
      serie('sol', 'Au sol', '', '#868e96', (v) => (v ? 'oui' : 'non'), { palier: true, min: 0, max: 1.2, axe: false })] },
  ];
  const marqueurs = [{ t: 0, libelle: decollage ? 'décollage' : '1er contact', couleur: '#d4202c', niveau: 0 }];
  if (decollage && x.t_debut_course > x.t - 4000) marqueurs.push({ t: x.t_debut_course - x.t, libelle: 'début de course', couleur: '#868e96', niveau: 1 });
  document.getElementById('pied-contact').textContent = decollage
    ? 'Trait rouge : premier échantillon en l’air. Courbes à pleine cadence (≈ 37 mesures par seconde).'
    : 'Trait rouge : premier échantillon au sol, dont la vitesse verticale donne le taux d’atterrissage (comme FsHub et LRM, D10). '
      + 'Le g est la moyenne de la zone bleue. Courbes à pleine cadence (≈ 37 mesures par seconde).';
  dialogue.showModal();
  if (e.contact) e.contact.detruire();
  e.contact = new GraphiqueTemps(document.getElementById('toile-contact'), {
    colonnes: fenetre.colonnes, debut: -4000, fin: 4000, panneaux, marqueurs, formatTemps: (t) => `${t > 0 ? '+' : t < 0 ? '−' : ''}${(Math.abs(t) / 1000).toFixed(Math.abs(t) % 1000 ? 1 : 0)} s`,
  });
  history.replaceState(null, '', `#${type}-${indice}`);
}

export function brancherFenetre() {
  const dialogue = document.getElementById('fenetre-contact');
  const b = document.getElementById('b-fermer');
  b.append(picto('fermer'));
  const fermer = () => { dialogue.close(); history.replaceState(null, '', location.pathname + location.search); };
  b.addEventListener('click', fermer);
  dialogue.addEventListener('click', (ev) => { if (ev.target === dialogue) fermer(); });
  dialogue.addEventListener('cancel', () => history.replaceState(null, '', location.pathname + location.search));
}
