// Page d'un vol : panneau de gauche (en-tête, indicateurs, phases, fiches de décollage et d'atterrissage, pauses, sauts).
import { ouvrirContact } from './vol-contact.js';
import { basculerStats } from './vol-disposition.js';
import { e, importe } from './vol-etat.js';
import { aeronefDe } from '../donnees/avions.js';
import { aeroportCourt, nomAeroport, positionSurPiste, trajet } from '../donnees/lieux.js';
import { el } from '../noyau/dom.js';
import { CAUSES_FIN, classeAtterrissage, dateLongue, duree, forceG, heure, immatriculation, milles, noeuds, nomAvion, nombre, PHASES, pieds, STATUTS, tauxVertical, TYPES_ATTERRISSAGE, VIDE } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';

// --- Panneau de gauche ----------------------------------------------------------------------------------------
function ficheContact(x, type, indice) {
  const decollage = type === 'decollage';
  const classe = decollage ? null : classeAtterrissage(x.vz_contact);
  const tete = el('div', { class: 'tete' },
    el('span', { class: 'heure' }, heure(x.t)),
    el('span', { class: 'puce neutre' }, decollage ? 'Décollage' : (TYPES_ATTERRISSAGE[x.type] ?? x.type)),
    x.crash ? el('span', { class: 'puce', style: { '--couleur': '#d4202c' } }, 'Crash') : (x.violent ? el('span', { class: 'puce', style: { '--couleur': '#d4202c' } }, 'Violent') : null),
    classe ? el('span', { class: 'puce', style: { '--couleur': classe.couleur } }, classe.libelle) : null);
  const principal = decollage ? null : el('div', { class: 'principal' }, el('span', { class: 'valeur' }, tauxVertical(x.vz_contact)));
  const valeurs = decollage
    ? [['Vitesse sol', noeuds(x.vs_sol)], ['Course dès', heure(x.t_debut_course)]]
    : [['g', forceG(x.g)], ['Vitesse sol', noeuds(x.vs_sol)], ['Rebonds', nombre(x.rebonds)], ['Au sol', duree(x.duree_sol_s)]];
  // un vol importé de FsHub n'a pas g, rebonds, durée au sol… : on ne montre que ce qui existe
  const lignes = importe() ? valeurs.filter(([, v]) => v.replace(/[—\s]/g, '') !== '') : valeurs;
  const lieu = x.lieu ? el('p', { class: 'lieu' }, el('strong', {}, nomAeroport(x.lieu.aeroport)), positionSurPiste(x.lieu, decollage).length ? ` — ${positionSurPiste(x.lieu, decollage).join(' · ')}` : '') : null;
  return el('div', { class: 'fiche' }, tete, lieu, principal,
    el('dl', { class: 'valeurs' }, lignes.map(([k, v]) => el('div', {}, el('dt', {}, k), el('dd', {}, v)))),
    e.donnees?.fenetres?.some((f) => f.type === type && f.indice === indice)
      ? el('button', { class: 'bouton', type: 'button', onclick: () => ouvrirContact(type, indice) }, 'Détail à pleine cadence') : null);
}

function barrePhases(phases) {
  if (!phases.length) return null;
  const debut = phases[0].debut, fin = phases.at(-1).fin, total = Math.max(1, fin - debut);
  const vues = new Map();
  for (const p of phases) vues.set(p.phase, PHASES[p.phase]);
  return el('div', {}, el('div', { class: 'barre-phases', role: 'img', 'aria-label': 'Phases du vol' }, phases.map((p) => el('i', {
    title: `${PHASES[p.phase]?.libelle ?? p.phase} · ${duree((p.fin - p.debut) / 1000)}`,
    style: { '--couleur': PHASES[p.phase]?.couleur ?? '#868e96', flex: `${Math.max(1, p.fin - p.debut)} 1 0` } }))),
    el('ul', { class: 'legende-phases' }, [...vues].map(([cle, p]) => el('li', { style: { '--couleur': p?.couleur ?? '#868e96' } }, p?.libelle ?? cle))));
}

export function rendrePanneau() {
  const d = e.detail, a = e.analyse, r = a?.resume;
  const avion = d.avion, aeronef = aeronefDe(d), trajetVol = trajet(r, aeroportCourt);
  const etatPuces = [
    el('span', { class: 'puce', style: { '--couleur': d.statut === 'ouvert' ? '#2f9e44' : d.statut === 'interrompu' ? '#f08c00' : '#5f6670' } }, STATUTS[d.statut] ?? d.statut),
    d.cause_fin ? el('span', { class: 'puce neutre' }, CAUSES_FIN[d.cause_fin] ?? d.cause_fin) : null,
    e.donnees?.provisoire ? el('span', { class: 'puce', style: { '--couleur': '#f08c00' } }, 'Analyse provisoire') : null,
    a?.source?.troncons > 1 ? el('span', { class: 'puce neutre', title: 'FsHub avait collé plusieurs vols (ou une téléportation) dans un seul : ils sont séparés ici' }, `Tronçon ${a.source.troncon}/${a.source.troncons}`) : null,
    a?.source?.fragment ? el('span', { class: 'puce neutre', title: 'Moins de deux minutes' }, 'Fragment') : null,
  ];
  const entete = el('header', { class: 'entete-vol' },
    el('h1', {}, aeronef.nom),
    el('div', { class: 'sous-titre' }, [dateLongue(d.debut_utc), immatriculation(avion), avion?.numero_vol].filter(Boolean).join(' · ')),
    // le nom simplifié a regroupé les écritures du simulateur : on garde le titre d'origine, avec la place de l'avion dans la hiérarchie
    el('div', { class: 'sous-titre' }, trajetVol === VIDE ? null : trajetVol),
    el('div', { class: 'sous-titre' }, nomAvion(avion) !== aeronef.nom ? `Titre du simulateur : ${nomAvion(avion)}` : null),
    el('div', { class: 'etat' }, el('span', { class: 'puce', style: { '--couleur': aeronef.couleur } }, aeronef.type_nom),
      aeronef.famille !== aeronef.nom ? el('span', { class: 'puce neutre', title: 'Famille' }, aeronef.famille) : null),
    el('div', { class: 'etat' }, etatPuces));
  document.title = `${aeronef.nom} ${dateLongue(d.debut_utc)} – Cockpit`;
  // téléphone : le panneau est un volet qui glisse sur le profil ; sa croix le referme
  const fermerVolet = el('button', { type: 'button', class: 'icone petite fermer-volet seulement-telephone', title: 'Fermer les statistiques',
    'aria-label': 'Fermer les statistiques', onclick: () => basculerStats(false) }, picto('fermer'));
  const sections = [fermerVolet, entete];
  if (!r || a?.vide) {
    sections.push(el('p', { class: 'aide' }, d.statut === 'ouvert' ? 'Vol en cours : il sera analysé à sa clôture.'
      : a?.vide ? 'Ce vol ne contient pas assez de mesures exploitables (par exemple, enregistreur lancé dans un simulateur en pause).' : 'Ce vol n’est pas encore analysé.'));
    document.getElementById('panneau').replaceChildren(...sections);
    return;
  }
  const indicateurs = [['En vol', duree(r.duree_vol_s)], ['Durée totale', duree(r.duree_totale_s)], ['Distance', milles(r.distance_nm)], ['Altitude max', pieds(r.alt_mer_max_ft)],
    ['Vitesse sol max', noeuds(r.vitesse_sol_max_kt)]];
  const montres = importe()
    ? [...indicateurs.slice(0, 3), ...(r.duree_vol_s > 0 ? [['Vitesse moyenne', noeuds(r.distance_nm / (r.duree_vol_s / 3600))]] : []), indicateurs[4]]
    : indicateurs;
  sections.push(el('section', { id: 'portion', class: 'portion', hidden: true, 'aria-live': 'polite' }));
  sections.push(el('section', {}, el('h2', {}, 'Vol'), el('dl', { class: 'grille-kpi' }, montres.map(([k, v]) => el('div', {}, el('dt', {}, k), el('dd', {}, v))))));
  if (importe()) {
    sections.push(el('p', { class: 'aide' }, 'Vol importé de FsHub : sa trace ne donne ni altitude, ni heure par point, ni g. Les heures sont estimées (un point toutes les 19 s environ) et la vitesse est déduite de l’écart entre points, à quelques nœuds près. ',
      el('a', { href: `https://fshub.io/flight/${a.source.fshub_id}/report`, target: '_blank', rel: 'noopener' }, 'Rapport FsHub')));
  }
  if (a.phases.length) sections.push(el('section', {}, el('h2', {}, 'Phases'), barrePhases(a.phases)));
  if (a.decollages.length) sections.push(el('section', {}, el('h2', {}, 'Décollages'), a.decollages.map((x, i) => ficheContact(x, 'decollage', i))));
  if (a.atterrissages.length) sections.push(el('section', {}, el('h2', {}, 'Atterrissages'), a.atterrissages.map((x, i) => ficheContact(x, 'atterrissage', i))));
  if (a.pauses.length) {
    sections.push(el('section', {}, el('h2', {}, 'Pauses'), el('p', { class: 'aide' },
      `${a.pauses.length} pause${a.pauses.length > 1 ? 's' : ''}, ${duree(r.duree_pause_s)} au total (zones grisées du profil).`)));
  }
  if (a.sauts.length) {
    sections.push(el('section', {}, el('h2', {}, 'Sauts de position'), el('p', { class: 'aide' },
      `${a.sauts.length} saut${a.sauts.length > 1 ? 's' : ''} (replacement ou téléportation) : la trace y est coupée et la distance ne les compte pas.`)));
  }
  document.getElementById('panneau').replaceChildren(...sections);
}
