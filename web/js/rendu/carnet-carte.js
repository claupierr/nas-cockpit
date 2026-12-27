// Carnet : carte des traces (finesse selon le zoom, survol à 7 px, bulle des vols sous le clic), vue gardée et vue de naissance, table et
// indicateurs qui suivent la vue ; création de la carte et de ses contrôles.
import { signaler } from '../noyau/message.js';
import { lire as lireApi } from '../noyau/api.js';
import { el } from '../noyau/dom.js';
import { modifier, reglages } from '../noyau/reglages.js';
import { ControleBoutons, ControleProjection, ajuster, appliquerEmprise, creerCarte, empriseVue, quandPrete, unionEmprises } from './carte.js';
import { vueCarte, volDansVue } from '../donnees/geo.js';
import { appliquerFond, reglageFond } from './fonds.js';
import { BlocFonds } from './blocs.js';
import { decoder } from '../donnees/polyline.js';
import { trajet } from '../donnees/lieux.js';
import { aeronefDe } from '../donnees/avions.js';
import { dateHeure, duree, milles, tauxVertical } from '../noyau/format.js';
import { etat, marge, teinteDe, visibles } from './carnet-etat.js';
import { corpsTable, majIndicateurs, rendreTable } from './carnet-table.js';
import { rendreFiltres } from './carnet-filtres.js';

export let carte;
let popup;

// --- Carte ----------------------------------------------------------------------------------------------------
// Finesse des traces selon le zoom ; chaque niveau est lu une fois, décodé, et gardé : uuid → { emprise, morceaux }.
const niveauPourZoom = (z) => (z < 7 ? 0 : z < 10 ? 1 : z < 12.5 ? 2 : 3);

const RAYON_CLIC = 7;                                         // tolérance autour du pointeur, en pixels (carré de 14 px)

const SURVOL = ['boolean', ['feature-state', 'survol'], false];

const EPAISSEUR = 2.5;

// Épaisseur selon le zoom et le survol, comme tracker : ×0,7 (survolée ×1,6) à z5, ×1,6 (×2,4) à z15 ; le halo déborde de 2 px.
const largeur = (halo) => ['interpolate', ['linear'], ['zoom'],
  5, ['+', ['*', EPAISSEUR, ['case', SURVOL, 1.6, 0.7]], halo],
  15, ['+', ['*', EPAISSEUR, ['case', SURVOL, 2.4, 1.6]], halo]];

export async function chargerTraces(niveau) {
  if (!etat.traces.has(niveau)) {
    const { traces } = await lireApi(`/api/traces?niveau=${niveau}`);
    etat.traces.set(niveau, new Map(traces.map((t) => [t.uuid, { emprise: t.emprise, morceaux: decoder(t.lignes) }])));
  }
  return etat.traces.get(niveau);
}

function donneesTraces(traces, liste) {
  const retenues = liste.filter((v) => traces.has(v.uuid)).map((v) => ({ vol: v, morceaux: traces.get(v.uuid).morceaux }));
  const proprietes = (e) => ({ uuid: e.vol.uuid, couleur: teinteDe(e.vol) });
  return {
    lignes: { type: 'FeatureCollection', features: retenues.map((e) => ({ type: 'Feature', properties: proprietes(e),
      geometry: { type: 'MultiLineString', coordinates: e.morceaux } })) },
    // un repère par vol : à l'échelle d'un pays, une trace de quelques milles n'est qu'un point
    departs: { type: 'FeatureCollection', features: retenues.filter((e) => e.morceaux[0]?.length).map((e) => ({ type: 'Feature',
      properties: proprietes(e), geometry: { type: 'Point', coordinates: e.morceaux[0][0] } })) },
  };
}

function poserCouches() {
  for (const source of ['traces', 'departs']) carte.addSource(source, { type: 'geojson', data: { type: 'FeatureCollection', features: [] }, promoteId: 'uuid' });
  carte.addLayer({ id: 'traces-halo', type: 'line', source: 'traces', layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': '#fff', 'line-opacity': 0.55, 'line-width': largeur(2) } });
  carte.addLayer({ id: 'traces', type: 'line', source: 'traces', layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': ['get', 'couleur'], 'line-opacity': 0.85, 'line-width': largeur(0) } });
  carte.addLayer({ id: 'departs', type: 'circle', source: 'departs', maxzoom: 10,
    paint: { 'circle-radius': ['case', SURVOL, 8, 5.5], 'circle-color': ['get', 'couleur'], 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } });
  // survol : au plus une recherche par image ; le pointeur qui quitte la carte efface le surlignage
  let attente = null;
  carte.on('mousemove', (e) => {
    if (attente) return;
    attente = requestAnimationFrame(() => {
      attente = null;
      const uuid = idsSous(e.point)[0] ?? null;
      carte.getCanvas().style.cursor = uuid === null ? '' : 'pointer';
      survoler(uuid);
    });
  });
  carte.getCanvas().addEventListener('mouseleave', () => {
    cancelAnimationFrame(attente);
    attente = null;
    survoler(null);
  });
  // clic : bulle des vols sous le pointeur ; clic dans le vide : la bulle se ferme
  carte.on('click', (e) => {
    const ids = idsSous(e.point);
    if (ids.length) ouvrirBulle(ids, e.lngLat); else popup?.remove();
  });
  etat.cartePrete = true;
}

function idsSous(point) {
  const r = RAYON_CLIC;
  const entites = carte.queryRenderedFeatures([[point.x - r, point.y - r], [point.x + r, point.y + r]], { layers: ['traces', 'departs'] });
  return [...new Set(entites.map((f) => f.properties.uuid))];
}

// Survol partagé : la trace (et son repère) s'épaississent, la ligne de la table s'éclaire.
export function survoler(uuid) {
  if (uuid === etat.survol) return;
  if (etat.cartePrete) {
    for (const source of ['traces', 'departs']) {
      if (etat.survol) carte.setFeatureState({ source, id: etat.survol }, { survol: false });
      if (uuid) carte.setFeatureState({ source, id: uuid }, { survol: true });
    }
  }
  etat.survol = uuid;
  for (const ligne of corpsTable().querySelectorAll('tr.survol')) ligne.classList.remove('survol');
  if (uuid) corpsTable().querySelector(`tr[data-uuid="${uuid}"]`)?.classList.add('survol');
}

// Bulle figée au clic (comme tracker) : jusqu'à six vols sous le pointeur, chacun avec son filet de couleur et un lien vers sa page.
function ouvrirBulle(ids, position) {
  const parUuid = new Map(etat.vols.map((v) => [v.uuid, v]));
  const vols = ids.map((id) => parUuid.get(id)).filter(Boolean);
  const premiers = vols.slice(0, 6);
  const reste = vols.length - premiers.length;
  const contenu = el('div', { class: 'bulle' },
    el('ul', {}, premiers.map((v) => {
      const a = v.dernier_atterrissage;
      return el('li', { style: { '--couleur': teinteDe(v) } },
        el('a', { href: `vol.html?id=${v.uuid}` }, aeronefDe(v).nom),
        el('span', {}, [dateHeure(v.debut_utc), trajet(v.resume) !== '—' ? trajet(v.resume) : null].filter(Boolean).join(' · ')),
        el('span', {}, [duree(v.resume?.duree_vol_s), v.resume ? milles(v.resume.distance_nm) : null, a ? tauxVertical(a.vz_contact) : null].filter(Boolean).join(' · ')));
    })),
    reste > 0 ? el('p', {}, `et ${reste} autre${reste > 1 ? 's' : ''} ici`) : null);
  popup?.remove();
  popup = new maplibregl.Popup({ closeButton: true, offset: 8, maxWidth: '320px', focusAfterOpen: false }).setLngLat(position).setDOMContent(contenu).addTo(carte);
}

// Vue de la carte gardée pour cet onglet du navigateur (comme tracker) : revenir d'une page de vol retrouve la carte telle qu'on l'a quittée.
// Un changement de filtre ne recadre jamais ; seul « Revenir au cadrage par défaut » le fait.
const CLE_VUE = 'cockpit-vue';

function vueQuittee() {
  try {
    const vue = JSON.parse(sessionStorage.getItem(CLE_VUE) ?? 'null');
    return vue && Array.isArray(vue.centre) && Number.isFinite(vue.zoom) ? vue : null;
  } catch {
    return null;                       // stockage refusé ou valeur illisible : on cadre comme à la première visite
  }
}

function retenirVue() {
  try {
    sessionStorage.setItem(CLE_VUE, JSON.stringify({ centre: carte.getCenter().toArray(), zoom: carte.getZoom(), cap: carte.getBearing() }));
  } catch { /* stockage refusé (navigation privée stricte) : la vue ne sera simplement pas retrouvée */ }
}

// Vue de naissance de la carte : celle qu'on a quittée, sinon le cadrage retenu, sinon toutes les traces des vols filtrés.
function vueInitiale(apercu) {
  const quittee = vueQuittee();
  if (quittee) return { center: quittee.centre, zoom: quittee.zoom, bearing: quittee.cap ?? 0 };
  if (reglages.cadrage) return { bounds: reglages.cadrage, fitBoundsOptions: { padding: 0 } };
  const emprise = unionEmprises(visibles().map((v) => apercu.get(v.uuid)?.emprise));
  return emprise ? { bounds: emprise, fitBoundsOptions: { padding: marge(), maxZoom: 13 } } : { center: [2.5, 46.5], zoom: 5 };
}

function cadrerSurTout() {
  const apercu = etat.traces.get(0);
  const emprise = apercu && unionEmprises(visibles().map((v) => apercu.get(v.uuid)?.emprise));
  if (emprise) ajuster(carte, emprise, marge(), true, 13);
}

// Traces de la finesse du zoom pour les vols filtrés ; la réponse d'une demande dépassée par une plus récente est ignorée.
let sequence = 0;

async function majCarte() {
  if (!etat.cartePrete) return;
  const numero = ++sequence;
  const niveau = niveauPourZoom(carte.getZoom());
  const liste = visibles();
  const traces = await chargerTraces(niveau);
  if (numero !== sequence) return;
  etat.niveau = niveau;
  const donnees = donneesTraces(traces, liste);
  carte.getSource('traces').setData(donnees.lignes);
  carte.getSource('departs').setData(donnees.departs);
  if (etat.survol) for (const source of ['traces', 'departs']) carte.setFeatureState({ source, id: etat.survol }, { survol: true });
  const message = document.getElementById('message-carte');
  message.hidden = donnees.lignes.features.length > 0;
  if (etat.vols.length) message.textContent = 'Aucune trace à afficher pour ces filtres.';
  else {
    message.replaceChildren('Aucun vol pour l’instant. ', el('a', { href: 'parametres.html#enregistreur' }, 'Installer l’enregistreur sur le PC de jeu'),
      ', puis voler : chaque vol apparaît ici une fois terminé.');
  }
  majSelection();
}

// La table et les indicateurs suivent la carte, comme tracker : vols filtrés dont une partie de la trace est dans la vue (rotation comprise).
function majSelection() {
  const liste = visibles();
  let dansVue = liste;
  if (etat.cartePrete) {
    const vue = vueCarte(carte);
    const traces = etat.traces.get(etat.niveau) ?? etat.traces.get(0) ?? new Map();
    dansVue = liste.filter((v) => { const t = traces.get(v.uuid); return volDansVue(t?.emprise ?? null, t?.morceaux, vue); });
  }
  majIndicateurs(dansVue);
  let vide = 'Aucun vol dans cette partie de la carte.';
  if (!etat.vols.length) vide = 'Aucun vol enregistré pour l’instant.';
  else if (!liste.length) vide = 'Aucun vol pour ces filtres : les élargir (bloc Filtres de la carte).';
  rendreTable(dansVue, vide);
}

export function actualiser() {
  rendreFiltres();
  majCarte();
}

const poserFond = () => appliquerFond(carte, reglageFond(reglages, 'fond'), 'traces-halo');

// La carte naît avec la vue définitive (la page a lu d'abord la liste des vols et l'aperçu des traces) ; puis traces, table et indicateurs
// suivent la vue.
export function creerLaCarte(apercu) {
  carte = creerCarte(document.getElementById('carte'), vueInitiale(apercu), { projection: reglages.projection });
  globalThis.carteCarnet = carte;          // pour la console du navigateur et les tests (état de survol des traces)
  carte.on('moveend', () => {
    retenirVue();
    if (niveauPourZoom(carte.getZoom()) !== etat.niveau) majCarte(); else majSelection();
  });
  quandPrete(carte, brancherCarte);
}

function brancherCarte() {
  poserCouches();
  poserFond();
  carte.addControl(new BlocFonds('fond', poserFond), 'bottom-right');
  carte.addControl(new ControleBoutons([
    { titre: 'Revenir au cadrage par défaut', picto: 'revenir', action: () => (reglages.cadrage ? appliquerEmprise(carte, reglages.cadrage, true) : cadrerSurTout()) },
    { titre: 'Retenir cette vue comme cadrage par défaut', picto: 'retenir', action: (bouton) => {
      modifier({ cadrage: empriseVue(carte) });
      bouton.classList.add('retenu');
      setTimeout(() => bouton.classList.remove('retenu'), 900);
      signaler('Cadrage retenu : la carte s’ouvrira sur cette vue, sur tous les appareils.');
    } },
  ]), 'top-right');
  // vue à plat ou globe : la partie visible change sans mouvement de la carte, la table et les indicateurs la suivent
  carte.addControl(new ControleProjection(reglages.projection, (projection) => {
    modifier({ projection });
    carte.once('idle', majSelection);
  }), 'top-right');
  actualiser();
}
