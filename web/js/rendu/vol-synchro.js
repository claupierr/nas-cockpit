// Page d'un vol : zoom synchronisé carte ↔ profil et indicateurs de la portion affichée (comme tracker).
import { e, MARGES_VOL } from './vol-etat.js';
import { vueCarte, voit } from '../donnees/geo.js';
import { el } from '../noyau/dom.js';
import { chrono, duree, milles, noeuds, pieds } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';
import { reglages } from '../noyau/reglages.js';
import { ajuster } from './carte.js';
import { portionVisible3D } from './vol-3d.js';

// --- Zoom synchronisé et portion affichée (comme tracker) -----------------------------------------------------
// Le profil zoomé ou déplacé recadre la carte sur la même portion ; la carte déplacée par l'utilisateur montre dans le profil la portion qui va du
// premier au dernier point visible. Le bouton Sync coupe ce lien (mémorisé). Les indicateurs « Portion affichée » suivent dans tous les cas.
const entiere = ([a, b]) => a <= 0 && b >= e.serie.t.length - 1;

let synchroEnAttente = null;

export function surDomaine(a, b) {
  e.portion = entiere([a, b]) ? null : [a, b];
  majPortion();
  if (!e.carte || !reglages.vol.synchro) return;
  cancelAnimationFrame(synchroEnAttente);
  synchroEnAttente = requestAnimationFrame(() => cadrerSur(a, b));
}

function cadrerSur(a, b) {
  const s = e.serie;
  let o = Infinity, su = Infinity, es = -Infinity, n = -Infinity;
  for (let i = a; i <= b; i++) {
    if (s.lat[i] === null || s.lng[i] === null) continue;
    o = Math.min(o, s.lng[i]); es = Math.max(es, s.lng[i]); su = Math.min(su, s.lat[i]); n = Math.max(n, s.lat[i]);
  }
  if (o > es) return;
  e.carte.fitBounds([[o, su], [es, n]], { padding: MARGES_VOL, maxZoom: 16, bearing: e.carte.getBearing(), duration: 0 }, { programme: true });
}

// En 3D, les points sont pris à leur altitude, tels qu'à l'écran.
function portionVisible() {
  if (e.en3d) return portionVisible3D();
  const s = e.serie, vue = vueCarte(e.carte);
  let a = -1, b = -1;
  for (let i = 0; i < s.t.length; i++) {
    if (s.lat[i] === null || s.lng[i] === null || !voit(vue, [s.lng[i], s.lat[i]])) continue;
    if (a < 0) a = i;
    b = i;
  }
  return a < 0 ? null : [a, b];
}

export function brancherSynchro() {
  e.carte.on('moveend', (ev) => {
    if (ev.programme || !reglages.vol.synchro || !e.graphique) return;      // cadrages de la page : rien à renvoyer
    const portion = portionVisible();
    if (!portion) return;
    e.portion = entiere(portion) ? null : portion;
    e.graphique.montrerIndices(...portion);
    majPortion();
  });
}

export function vueEntiere() {
  e.portion = null;
  e.graphique?.toutVoir();
  if (e.carte) ajuster(e.carte, e.emprise, MARGES_VOL, true, 15, { programme: true });
  majPortion();
}

// Indicateurs de la portion affichée (au-dessus de ceux du vol entier), masqués quand tout le vol est affiché.
function majPortion() {
  const zone = document.getElementById('portion');
  if (!zone) return;
  zone.hidden = !e.portion;
  if (!e.portion) { zone.replaceChildren(); return; }
  const s = e.serie, [a, b] = e.portion;
  const maximum = (cle) => {
    let m = null;
    for (let i = a; i <= b; i++) { const v = s[cle]?.[i]; if (v !== null && v !== undefined && (m === null || v > m)) m = v; }
    return m;
  };
  const secondes = (s.t[b] - s.t[a]) / 1000;
  const distance = e.distanceNm ? e.distanceNm[b] - e.distanceNm[a] : null;
  const lignes = [['Durée', secondes < 60 ? `${Math.round(secondes)} s` : duree(secondes)], ['Distance', milles(distance)], ['Altitude max', pieds(maximum('alt_mer'))],
    ['Vitesse sol max', noeuds(maximum('vs_sol'))], ['Vitesse moyenne', secondes > 0 && distance !== null ? noeuds(distance / (secondes / 3600)) : '—']]
    .filter(([, v]) => v.replace(/[—\s]/g, '') !== '');
  zone.replaceChildren(
    el('h2', {}, 'Portion affichée'),
    el('p', { class: 'aide' }, [`${chrono(s.t[a])} → ${chrono(s.t[b])}`, distance !== null ? `${milles(distance)} sur ${milles(e.distanceNm.at(-1))}` : null].filter(Boolean).join(' · ')),
    el('dl', { class: 'grille-kpi' }, lignes.map(([k, v]) => el('div', {}, el('dt', {}, k), el('dd', {}, v)))),
    el('button', { type: 'button', class: 'bouton petit', onclick: vueEntiere }, picto('retablir'), 'Vue entière'));
}
