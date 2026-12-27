// Carnet : table des vols (tri, lignes par tranches, survol partagé avec la carte), indicateurs de la bannière, panneau de la table
// (rabattable et redimensionnable).
import { el } from '../noyau/dom.js';
import { picto } from '../noyau/pictos.js';
import { modifier, reglages } from '../noyau/reglages.js';
import { animerRepli, marquerRepli } from '../gestes/repli.js';
import { brancherPoignee } from '../gestes/poignee.js';
import { nomAeroport, trajet } from '../donnees/lieux.js';
import { aeronefDe } from '../donnees/avions.js';
import { estReel } from '../donnees/agregats.js';
import { STATUTS, classeAtterrissage, dateHeure, duree, forceG, heures, immatriculation, milles, nombre, nomAvion, pieds, tauxVertical } from '../noyau/format.js';
import { etat, teinteDe } from './carnet-etat.js';
import { survoler } from './carnet-carte.js';

const COLONNES = [
  { cle: 'debut', titre: 'Date', valeur: (v) => v.debut_utc },
  { cle: 'avion', titre: 'Avion', sens: 1, valeur: (v) => aeronefDe(v).nom.toLowerCase() },
  { cle: 'trajet', titre: 'Trajet', sens: 1, valeur: (v) => trajet(v.resume) },
  { cle: 'duree', titre: 'En vol', num: true, valeur: (v) => v.resume?.duree_vol_s ?? -1 },
  { cle: 'distance', titre: 'Distance', num: true, valeur: (v) => v.resume?.distance_nm ?? -1 },
  { cle: 'altitude', titre: 'Alt. max', num: true, valeur: (v) => v.resume?.alt_mer_max_ft ?? -1 },
  { cle: 'atterrissage', titre: 'Atterrissage', num: true, valeur: (v) => Math.abs(v.dernier_atterrissage?.vz_contact ?? -1) },
  { cle: 'g', titre: 'g', num: true, valeur: (v) => v.dernier_atterrissage?.g ?? -1 },
  { cle: 'etat', titre: 'État', sens: 1, valeur: (v) => v.statut },
];

// --- Indicateurs ----------------------------------------------------------------------------------------------
export function majIndicateurs(liste) {
  const somme = (f) => liste.reduce((s, v) => s + (f(v) ?? 0), 0);
  // « vols » compte les vols qui ont réellement volé ; la table, elle, liste aussi les enregistrements sans heure de vol
  const reels = liste.filter(estReel).length;
  document.getElementById('kpi-vols').textContent = nombre(reels);
  document.getElementById('kpi-vols-libelle').textContent = reels > 1 ? 'vols' : 'vol';
  document.getElementById('kpi-heures').textContent = heures(somme((v) => v.resume?.duree_vol_s));
  document.getElementById('kpi-distance').textContent = milles(somme((v) => v.resume?.distance_nm));
  document.getElementById('kpi-atterrissages').textContent = nombre(somme((v) => v.resume?.nb_atterrissages));
  document.getElementById('nombre-table').textContent = nombre(liste.length);
}

// --- Table ----------------------------------------------------------------------------------------------------
// Comme tracker : lignes ajoutées par tranches de 200 au fil du défilement, tri départagé par la date (plus récent d'abord), retour en haut
// à chaque nouveau rendu ; survol d'une ligne = trace surlignée sur la carte, et inversement.
const PAR_TRANCHE = 200;

const table = { lignes: [], affichees: 0, sentinelle: el('tr', { class: 'sentinelle', 'aria-hidden': 'true' }) };

export const corpsTable = () => document.querySelector('#table tbody');

export function rendreEntete() {
  const ligne = document.querySelector('#table thead tr');
  ligne.replaceChildren(...COLONNES.map((c) => el('th', { class: c.num ? 'num' : '', scope: 'col', 'aria-sort': etat.tri.cle === c.cle ? (etat.tri.sens > 0 ? 'ascending' : 'descending') : 'none' },
    el('button', { type: 'button', onclick: () => {
      // même colonne : on inverse ; nouvelle colonne : son sens naturel (texte croissant, mesure ou date décroissante)
      etat.tri = { cle: c.cle, sens: etat.tri.cle === c.cle ? -etat.tri.sens : (c.sens ?? -1) };
      rendreEntete(); rendreTable(table.lignes, table.vide);
    } }, c.titre))), el('th', { scope: 'col' }, el('span', { class: 'invisible' }, 'Ouvrir')));
}

function celluleAtterrissage(vol) {
  const a = vol.dernier_atterrissage;
  if (!a) return el('td', { class: 'num' }, vol.analyse === 'ok' ? '—' : '');
  const classe = classeAtterrissage(a.vz_contact);
  const plus = (vol.resume?.nb_atterrissages ?? 0) > 1 ? el('small', {}, `+${vol.resume.nb_atterrissages - 1}`) : null;
  return el('td', { class: 'num' }, tauxVertical(a.vz_contact), ' ',
    classe ? el('span', { class: 'puce', style: { '--couleur': classe.couleur } }, classe.libelle) : null, plus);
}

function ligneDe(v) {
  const classeEtat = v.statut === 'ouvert' ? '#2f9e44' : v.statut === 'interrompu' ? '#f08c00' : null;
  return el('tr', { 'data-uuid': v.uuid, class: v.uuid === etat.survol ? 'survol' : null },
    el('td', { class: 'tabulaire' }, dateHeure(v.debut_utc)),
    el('td', { title: nomAvion(v.avion) }, el('i', { class: 'pt', style: { '--couleur': teinteDe(v) } }), aeronefDe(v).nom, el('small', {}, immatriculation(v.avion)),
      v.avion?.troncons > 1 ? el('small', {}, `tronçon ${v.avion.troncon}/${v.avion.troncons}`) : null),
    el('td', { class: 'tabulaire', title: [nomAeroport(v.resume?.depart), nomAeroport(v.resume?.arrivee)].filter(Boolean).join(' → ') }, trajet(v.resume)),
    el('td', { class: 'num' }, duree(v.resume?.duree_vol_s)),
    el('td', { class: 'num' }, v.resume ? milles(v.resume.distance_nm) : '—'),
    el('td', { class: 'num' }, v.resume ? pieds(v.resume.alt_mer_max_ft) : '—'),
    celluleAtterrissage(v),
    el('td', { class: 'num' }, v.dernier_atterrissage ? forceG(v.dernier_atterrissage.g) : '—'),
    el('td', {}, classeEtat ? el('span', { class: 'puce', style: { '--couleur': classeEtat } }, STATUTS[v.statut]) : (v.cause_fin === 'import_fshub' ? 'FsHub' : STATUTS[v.statut])),
    el('td', {}, el('a', { class: 'ouvrir', href: `vol.html?id=${v.uuid}`, title: 'Ouvrir le vol', 'aria-label': 'Ouvrir le vol' }, picto('externe'))));
}

export function rendreTable(liste, vide) {
  const colonne = COLONNES.find((c) => c.cle === etat.tri.cle) ?? COLONNES[0];
  table.lignes = [...liste].sort((a, b) => {
    const x = colonne.valeur(a), y = colonne.valeur(b);
    return (x < y ? -1 : x > y ? 1 : 0) * etat.tri.sens || b.debut_utc - a.debut_utc;
  });
  table.vide = vide;
  table.affichees = 0;
  const corps = corpsTable();
  corps.replaceChildren();
  if (!table.lignes.length) {
    corps.append(el('tr', {}, el('td', { colspan: COLONNES.length + 1, class: 'vide-table' }, vide)));
  } else {
    ajouterTranche();
  }
  document.getElementById('defilement').scrollTop = 0;
}

function ajouterTranche() {
  if (table.affichees >= table.lignes.length) return;
  const suite = table.lignes.slice(table.affichees, table.affichees + PAR_TRANCHE);
  table.affichees += suite.length;
  table.sentinelle.remove();
  corpsTable().append(...suite.map(ligneDe));
  if (table.affichees < table.lignes.length) corpsTable().append(table.sentinelle);
}

export function brancherTable() {
  new IntersectionObserver((entrees) => { if (entrees.some((e) => e.isIntersecting)) ajouterTranche(); },
    { root: document.getElementById('defilement'), rootMargin: '400px' }).observe(table.sentinelle);
  const corps = corpsTable();
  corps.addEventListener('click', (ev) => { const ligne = ev.target.closest('tr[data-uuid]'); if (ligne) ouvrirVol(ev, ligne.dataset.uuid); });
  corps.addEventListener('mouseover', (ev) => { const ligne = ev.target.closest('tr[data-uuid]'); if (ligne) survoler(ligne.dataset.uuid); });
  corps.addEventListener('mouseleave', () => survoler(null));
}

// Un clic sur une ligne ouvre la page du vol (comme tracker) ; Ctrl ou ⌘ : dans un nouvel onglet. Pas sur un lien ni pendant une sélection de texte.
function ouvrirVol(ev, uuid) {
  if (ev.target.closest('a') || getSelection().toString()) return;
  const adresse = `vol.html?id=${uuid}`;
  if (ev.ctrlKey || ev.metaKey) open(adresse, '_blank'); else location.href = adresse;
}

// --- Panneau de la table : rabattable (mouvement animé) et redimensionnable (poignée ou flèches) ---------------------
// Branché par la page au démarrage, après la lecture des réglages (hauteur et repli de la table).
export function installerPanneauTable() {
  const panneau = document.getElementById('panneau-table');
  const poignee = document.getElementById('poignee');
  // État final du panneau (DOM seulement) ; le repli lui-même est animé par repli.js.
  function appliquerTable(repliee) {
    panneau.classList.toggle('repliee', repliee);
    panneau.style.height = repliee ? '' : `${Math.round(reglages.table.hauteur * 1000) / 10}dvh`;
    document.getElementById('b-replier').setAttribute('aria-expanded', String(!repliee));
    marquerRepli(panneau, repliee);
  }
  appliquerTable(reglages.table.repliee);
  document.getElementById('b-replier').addEventListener('click', () => animerRepli(panneau, !reglages.table.repliee, {
    appliquer: appliquerTable,
    hauteurReplie: () => document.getElementById('b-replier').offsetHeight,
    apres: (repliee) => modifier({ table: { ...reglages.table, repliee } }),
  }));
  brancherPoignee(poignee, panneau, { maximum: 0.9, classeRepli: 'repliee', estReplie: () => reglages.table.repliee,
    baseClavier: () => (reglages.table.repliee ? 0.1 : reglages.table.hauteur),
    memoriser: (hauteur) => modifier({ table: { hauteur, repliee: false } }), appliquer: () => appliquerTable(false) });
}
