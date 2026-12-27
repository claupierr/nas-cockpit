// Page d'un vol : carte (trace colorée, repères de départ, d'arrivée et des contacts, point suivi, bulles de survol et figées) et plein écran
// de la carte avec le profil. En 3D (vol-3d.js), survol, clic, bulles et point suivi passent par la trace en altitude.
import { afficherColoration, calculerColoration, segmentsColores } from './vol-coloration.js';
import { ouvrirContact } from './vol-contact.js';
import { contenuBulle, e, MARGES_VOL, page } from './vol-etat.js';
import { brancherSynchro } from './vol-synchro.js';
import { el } from '../noyau/dom.js';
import { classeAtterrissage, heure, TYPES_ATTERRISSAGE } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';
import { ajuster } from './carte.js';
import { ancreBulle, indiceSous3D, placerCurseur3D, recolorer3D } from './vol-3d.js';

function marqueurContact(x, type, indice) {
  const decollage = type === 'decollage';
  const classe = decollage ? null : classeAtterrissage(x.vz_contact);
  const titre = `${decollage ? 'Décollage' : (TYPES_ATTERRISSAGE[x.type] ?? 'Atterrissage')} ${heure(x.t)}`;
  const bouton = el('button', { type: 'button', class: 'marqueur-contact', style: { '--couleur': decollage ? '#f08c00' : (classe?.couleur ?? '#e8590c') },
    title: titre, 'aria-label': titre, onclick: () => ouvrirContact(type, indice) }, picto(decollage ? 'decollage' : 'atterrissage'));
  // MapLibre place le repère par un `transform` sur son élément : le bouton, qui grossit au survol, est donc dans une enveloppe (un `scale` sur
  // l'élément lui-même multiplierait aussi son déplacement, et le repère s'échapperait de son point)
  return new maplibregl.Marker({ element: el('div', { class: 'repere-contact' }, bouton) }).setLngLat([x.lng, x.lat]);
}

export function rendreCarte() {
  const s = e.serie;
  page.colo = calculerColoration();
  const { segments, ligne } = segmentsColores(page.colo);
  e.segments = segments.features;
  e.carte.addSource('ligne', { type: 'geojson', data: ligne });
  e.carte.addSource('segments', { type: 'geojson', data: segments });
  e.carte.addLayer({ id: 'ligne-halo', type: 'line', source: 'ligne', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#fff', 'line-opacity': 0.9, 'line-width': 8 } });
  e.carte.addLayer({ id: 'segments', type: 'line', source: 'segments', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': ['get', 'c'], 'line-width': 4.5 } });
  // point suivi (curseur du profil ou du survol de la carte) : cercle blanc cerclé de sombre, comme tracker
  e.carte.addSource('curseur', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  e.carte.addLayer({ id: 'curseur', type: 'circle', source: 'curseur', paint: { 'circle-radius': 6, 'circle-color': '#ffffff', 'circle-stroke-color': '#1f2b25', 'circle-stroke-width': 2.5 } });
  brancherBullesCarte();
  // départ et arrivée de la trace, décollages et atterrissages
  const point = (i, couleur, titre) => new maplibregl.Marker({ element: el('div', { class: 'marqueur-point', style: { '--couleur': couleur }, title: titre }) }).setLngLat([s.lng[i], s.lat[i]]).addTo(e.carte);
  point(0, '#2f9e44', 'Début de l’enregistrement');
  point(s.t.length - 1, '#495057', 'Fin de l’enregistrement');
  e.analyse?.decollages?.forEach((x, i) => marqueurContact(x, 'decollage', i).addTo(e.carte));
  e.analyse?.atterrissages?.forEach((x, i) => marqueurContact(x, 'atterrissage', i).addTo(e.carte));
  const lats = s.lat.filter((v) => v !== null), lngs = s.lng.filter((v) => v !== null);
  const emprise = [Math.min(...lngs), Math.min(...lats), Math.max(...lngs), Math.max(...lats)];
  e.emprise = emprise;
  ajuster(e.carte, emprise, MARGES_VOL, false, 15, { programme: true });
  brancherSynchro();
  afficherColoration();
}

// Segments colorés de la trace (coloration changée) : en 2D et en 3D.
export function poserSegments(segments) {
  e.segments = segments.features;
  e.carte.getSource('segments').setData(segments);
  recolorer3D();
}

// Point suivi sur la carte (appelé par le profil, et par le survol de la carte) ; le survol du profil retire la bulle de survol de la carte.
export function surMarqueur(i, { depuisCarte = false } = {}) {
  const s = e.serie;
  e.curseurDeLaCarte = depuisCarte && i !== null;     // qui a posé le curseur : la sortie de la carte n'efface que le sien
  if (!depuisCarte) e.bulleSurvol?.remove();
  const point = i === null || s.lat[i] === null ? [] : [{ type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: [s.lng[i], s.lat[i]] } }];
  e.carte?.getSource('curseur')?.setData({ type: 'FeatureCollection', features: point });
  placerCurseur3D(point.length ? i : null);
}

// Bulles de la carte, comme tracker : au survol (souris), une bulle translucide sur le point de la trace le plus proche du pointeur, à 6 px près,
// au plus une fois par image ; au clic (ou à l'appui du doigt), une bulle figée avec sa croix, une seule à la fois. Le profil montre le même instant.
function indiceSous(point) {
  if (e.en3d) return indiceSous3D(point);
  const r = 6;
  const trouves = e.carte.queryRenderedFeatures([[point.x - r, point.y - r], [point.x + r, point.y + r]], { layers: ['segments'] });
  return trouves.length ? trouves[0].properties.i : null;
}

function brancherBullesCarte() {
  e.bulleSurvol = new maplibregl.Popup({ closeButton: false, closeOnClick: false, className: 'survol', offset: 12 });
  let attente = null, survol = false;
  // Firefox peut envoyer la sortie de la carte APRÈS le premier survol du profil : on n'efface le curseur que s'il vient encore de la carte.
  const effacer = () => {
    survol = false;
    e.bulleSurvol.remove();
    e.carte.getCanvas().style.cursor = '';
    if (e.curseurDeLaCarte) { e.graphique?.placerIndice(null, { notifier: false }); surMarqueur(null, { depuisCarte: true }); }
  };
  e.carte.on('mousemove', (ev) => {
    if (attente) return;
    attente = requestAnimationFrame(() => {
      attente = null;
      const i = indiceSous(ev.point);
      if (i === null) { if (survol) effacer(); return; }
      survol = true;
      e.carte.getCanvas().style.cursor = 'pointer';
      e.bulleSurvol.setLngLat(ancreBulle(i)).setDOMContent(contenuBulle(i)).addTo(e.carte);
      e.graphique?.placerIndice(i, { notifier: false, bulle: false });
      surMarqueur(i, { depuisCarte: true });
    });
  });
  e.carte.getCanvas().addEventListener('mouseleave', () => {
    cancelAnimationFrame(attente);                 // un survol encore en attente ne doit pas revenir après la sortie (il effacerait la bulle du profil)
    attente = null;
    if (survol) effacer();
  });
  e.carte.on('click', (ev) => {
    const i = indiceSous(ev.point);
    if (i === null) return;
    e.bulleSurvol.remove();
    e.bulleFigee?.remove();
    e.bulleFigee = new maplibregl.Popup({ maxWidth: '260px', focusAfterOpen: false }).setLngLat(ancreBulle(i)).setDOMContent(contenuBulle(i)).addTo(e.carte);
    e.graphique?.placerIndice(i, { notifier: false, bulle: false });
    surMarqueur(i, { depuisCarte: true });
  });
}

// --- Plein écran : carte et profil ensemble (comme tracker) ------------------------------------------------------
// API du navigateur quand elle existe ; sinon (iPhone) la zone occupe toute la page.
export class ControlePleinEcran {
  onAdd() {
    const zone = document.querySelector('.zone-vol');
    this.conteneur = el('div', { class: 'maplibregl-ctrl maplibregl-ctrl-group' });
    const bouton = el('button', { type: 'button', class: 'maplibregl-ctrl-fullscreen', title: 'Plein écran (carte et profil)', 'aria-label': 'Plein écran (carte et profil)',
      onclick: async () => {
        const actif = zone.classList.contains('plein-ecran');
        if (document.fullscreenEnabled) {
          try {
            if (actif) await document.exitFullscreen(); else await zone.requestFullscreen();
            return;
          } catch (erreur) {
            console.info('plein écran du navigateur refusé, mise en page à la place :', erreur.message);
          }
        }
        basculer(!actif);
      } }, el('span', { class: 'maplibregl-ctrl-icon', 'aria-hidden': 'true' }));
    const basculer = (actif) => {
      zone.classList.toggle('plein-ecran', actif);
      document.body.classList.toggle('plein-ecran-actif', actif);
      bouton.className = actif ? 'maplibregl-ctrl-shrink' : 'maplibregl-ctrl-fullscreen';
      bouton.title = actif ? 'Quitter le plein écran' : 'Plein écran (carte et profil)';
      requestAnimationFrame(() => { e.carte.resize(); e.graphique?.redessiner(); });
    };
    document.addEventListener('fullscreenchange', () => basculer(document.fullscreenElement === zone));
    this.conteneur.append(bouton);
    return this.conteneur;
  }

  onRemove() { this.conteneur.remove(); }
}
