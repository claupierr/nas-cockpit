// Page d'un vol : vue 3D. Bascule 2D ↔ 3D (relief, inclinaison, couches), exagération (bouton « x3D » du bloc des fonds), survol, clic et
// portion visible en 3D. La 2D reste celle de vol-carte.js, intacte : la 3D masque ses couches et pose la sienne (couche-3d.js).
// La page s'ouvre dans la dernière vue choisie (réglage du serveur `vol.en3d`), comme tracker ; l'exagération en est un aussi (`vol.exageration`).
import { altitudes3D } from '../donnees/altitudes-3d.js';
import { origineDe, pointsMercator, segmentsValides, tamponCouleurs, tamponLigne, tamponRideau } from '../donnees/geometrie-3d.js';
import { indiceProche, portionDansEcran } from '../donnees/projection-3d.js';
import { colonneEnMetres } from '../donnees/unites.js';
import { el } from '../noyau/dom.js';
import { signaler } from '../noyau/message.js';
import { reglages } from '../noyau/reglages.js';
import { CoucheTrace3D } from './couche-3d.js';
import { activerRelief, altitudesMnt, reglerRelief, retirerRelief, sourceMnt } from './relief.js';
import { e, modifierVol } from './vol-etat.js';

export const EXAGERATION = { min: 1, max: 5, pas: 0.5 };     // mêmes bornes que le serveur (serveur/reglages.py)
const INCLINAISON = 45;                // degrés, au passage en 3D
const INCLINAISON_MAX = 80;
const DUREE_MS = 800;
const COUCHES_2D = ['ligne-halo', 'segments', 'curseur'];
const ID_COUCHE = 'trace-3d';
const COULEUR_RIDEAU = [0.11, 0.49, 0.84, 0.22];          // bleu de l'altitude (#1c7ed6), translucide : une seule couleur
const RAYON_SURVOL = 6;                // px, comme la 2D

// État de la vue 3D, exposé à la console et aux tests (pageVol.vue3d).
const v = e.vue3d = { couche: null, source: null, valides: null, panneau: false, preparation: null, numero: 0 };

const exageration = () => reglages.vol.exageration;

// Une fois par page, au premier passage en 3D : source du relief, altitude du sol sous chaque point, géométrie de la trace et des rideaux.
async function preparer() {
  const s = e.serie;
  const points = s.lng.map((lng, i) => (lng === null || s.lat[i] === null ? null : [lng, s.lat[i]]));
  v.source = await sourceMnt([(e.emprise[0] + e.emprise[2]) / 2, (e.emprise[1] + e.emprise[3]) / 2]);
  const mnt = await altitudesMnt(v.source, points, colonneEnMetres(s.alt_sol));
  const { haut, bas, rideau } = altitudes3D(s.alt_mer, s.alt_sol, mnt);
  const origine = origineDe(e.emprise);
  const pts = pointsMercator(s.lng, s.lat, haut, origine);
  v.valides = segmentsValides(e.segments.map((f) => ({ a: f.properties.d, b: f.properties.i, couleur: f.properties.c })), pts);
  v.couche = new CoucheTrace3D(ID_COUCHE, COULEUR_RIDEAU);
  v.couche.definir({ origine, points: pts, ligne: tamponLigne(v.valides, pts), couleurs: tamponCouleurs(v.valides),
    rideau: rideau ? tamponRideau(v.valides, pts, s.lat, bas) : null });
  v.haut = haut;
  v.mnt = mnt;
}

// Inclinaison animée, attendue jusqu'à sa fin (ou son interruption par l'utilisateur) ; rien à attendre si la carte y est déjà.
// L'écouteur est posé AVANT le mouvement : sans animation (système qui le demande), il finit tout de suite.
function incliner(carte, inclinaison) {
  if (Math.abs(carte.getPitch() - inclinaison) < 0.01) return Promise.resolve();
  return new Promise((fin) => {
    carte.once('moveend', fin);
    carte.easeTo({ pitch: inclinaison, duration: DUREE_MS }, { programme: true });
  });
}

// Bascule demandée par le bouton : true si elle a eu lieu (le bouton change alors d'état, et la vue est retenue pour la prochaine visite).
export async function basculer3D(actif) {
  const faite = await basculer(actif);
  if (faite && reglages.vol.en3d !== actif) modifierVol({ en3d: actif });
  return faite;
}

// À l'ouverture de la page (carte chargée, trace posée) : passage en 3D si c'était la dernière vue. En cas d'échec (relief injoignable),
// la carte reste en 2D avec le message habituel, et le réglage n'est pas modifié.
export async function arriverEnVue(bouton) {
  if (reglages.vol.en3d && await basculer(true)) bouton.refleter(true);
}

async function basculer(actif) {
  const carte = e.carte, numero = ++v.numero;
  if (actif) {
    try {
      v.preparation ??= preparer();
      await v.preparation;
    } catch (erreur) {
      v.preparation = null;
      signaler(`Vue 3D indisponible : ${erreur.message}`, true);
      return false;
    }
    if (numero !== v.numero) return false;          // revenu en 2D pendant la préparation
    e.en3d = true;
    activerRelief(carte, v.source, exageration());
    v.couche.regler(exageration());
    if (!carte.getLayer(ID_COUCHE)) carte.addLayer(v.couche);
    COUCHES_2D.forEach((id) => carte.setLayoutProperty(id, 'visibility', 'none'));
    carte.setMaxPitch(INCLINAISON_MAX);
    quitterBulles();
    e.blocFonds.rendre();
    // Relief chargé AVANT d'incliner : MapLibre ignore les tuiles de relief arrivées pendant une animation (défaut mesuré dans tracker).
    await carte.once('idle');
    if (numero !== v.numero) return false;          // revenu en 2D pendant le chargement
    await incliner(carte, INCLINAISON);
    return true;
  }
  e.en3d = false;
  v.panneau = false;
  quitterBulles();
  e.blocFonds.rendre();
  await incliner(carte, 0);
  if (numero !== v.numero) return true;              // repassé en 3D pendant l'animation
  if (carte.getLayer(ID_COUCHE)) carte.removeLayer(ID_COUCHE);
  retirerRelief(carte);
  COUCHES_2D.forEach((id) => carte.setLayoutProperty(id, 'visibility', 'visible'));
  carte.setMaxPitch(0);
  return true;
}

function quitterBulles() {
  e.bulleSurvol?.remove();
  e.bulleFigee?.remove();
}

function regler(k) {
  modifierVol({ exageration: k });
  reglerRelief(e.carte, k);
  v.couche.regler(k);
}

// Couleurs de la trace 3D quand la coloration change (même ordre que les segments 2D).
export function recolorer3D() {
  if (!v.couche) return;
  const couleurs = new Map(e.segments.map((f) => [f.properties.i, f.properties.c]));
  v.valides = v.valides.map((s) => ({ ...s, couleur: couleurs.get(s.b) }));
  v.couche.colorer(tamponCouleurs(v.valides));
}

export function placerCurseur3D(indice) {
  v.couche?.placerCurseur(indice);
}

// Indice du point de la trace sous le pointeur (pixels de la carte), à 6 px près ; null si rien.
export function indiceSous3D(point) {
  const ecran = v.couche?.ecran();
  return ecran ? indiceProche(ecran, [point.x, point.y], RAYON_SURVOL) : null;
}

// Ancre d'une bulle : en 3D, le point du sol vu derrière le point de la trace (la bulle s'affiche sur lui) ; sinon sa position.
export function ancreBulle(i) {
  const s = e.serie;
  const p = e.en3d ? v.couche?.ecran()?.[i] : null;
  return p ? e.carte.unproject(p) : [s.lng[i], s.lat[i]];
}

// Premier et dernier point de la trace à l'écran, en 3D (la synchro carte → profil).
export function portionVisible3D() {
  const ecran = v.couche?.ecran(), toile = e.carte.getCanvas();
  return ecran ? portionDansEcran(ecran, toile.clientWidth, toile.clientHeight) : null;
}

// Supplément du bloc des fonds (rendu/blocs.js) : bouton « x3D » et son curseur, en 3D seulement.
const virgule = (k) => `×${String(k).replace('.', ',')}`;

export const supplementRelief = {
  bouton: (rendre) => (e.en3d ? el('button', { type: 'button', class: 'x3d', title: 'Exagération du relief', 'aria-label': 'Exagération du relief',
    'aria-expanded': String(v.panneau), onclick: () => { v.panneau = !v.panneau; rendre(); } }, 'x3D') : null),
  panneau: () => {
    if (!e.en3d || !v.panneau) return null;
    const sortie = el('output', {}, virgule(exageration()));
    const champ = el('input', { type: 'range', min: EXAGERATION.min, max: EXAGERATION.max, step: EXAGERATION.pas, value: exageration(),
      'aria-label': 'Exagération du relief', oninput: (ev) => {
        const k = Number(ev.target.value);
        sortie.textContent = virgule(k);
        regler(k);
      } });
    return el('div', { class: 'reglages-fond reglages-relief' },
      el('p', {}, 'Exagération du relief', el('small', {}, 'Relief, trace et rideaux ensemble')),
      el('label', { class: 'curseur' }, el('span', {}, 'Facteur'), champ, sortie));
  },
};
