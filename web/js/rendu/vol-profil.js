// Page d'un vol : profil (courbes choisies, abscisse temps ou distance, commandes Sync et Stats).
import { surMarqueur } from './vol-carte.js';
import { actifs, contenuBulle, e, modifierVol, relatif, SERIES, seriesDisponibles } from './vol-etat.js';
import { surDomaine } from './vol-synchro.js';
import { echelle, indiceProche } from '../donnees/echelle.js';
import { el } from '../noyau/dom.js';
import { chrono, PHASES, tauxVertical } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';
import { reglages } from '../noyau/reglages.js';
import { GraphiqueTemps } from './graphique.js';

// --- Profil ----------------------------------------------------------------------------------------------------
function panneauxProfil() {
  const series = e.actives.map((cle) => SERIES.find((s) => s.cle === cle)).filter(Boolean);
  return [{ series }];
}

// Abscisse du profil : le temps, ou la distance parcourue (choix mémorisé ; un vol sans position reste en temps).
const distancePossible = () => Boolean(e.distanceNm && e.distanceNm.at(-1) > 0.05);

export const abscisseEffective = () => (reglages.vol.abscisse === 'distance' && distancePossible() ? 'distance' : 'temps');

const abscisses = () => (e.abscisse === 'distance' ? e.distanceNm : e.serie.t);

const versX = (t) => abscisses()[Math.max(0, indiceProche(e.serie.t, t))];          // instant de la série (ms) → abscisse du profil

const graduerDistance = (debut, fin, n) => ({ marques: echelle(debut, fin, n).graduations.filter((v) => v >= debut - 1e-9 && v <= fin + 1e-9) });

const formatDistance = (v) => `${v.toLocaleString('fr-FR', { maximumFractionDigits: v < 10 ? 1 : 0 })} NM`;

function commandesProfil() {
  const sync = el('button', { type: 'button', id: 'b-sync', class: 'bouton petit bouton-picto', 'aria-pressed': String(reglages.vol.synchro),
    title: 'Zoom synchronisé : la carte suit le profil et le profil suit la carte', 'aria-label': 'Zoom synchronisé carte et profil',
    onclick: (ev) => { modifierVol({ synchro: !reglages.vol.synchro }); ev.currentTarget.setAttribute('aria-pressed', String(reglages.vol.synchro)); } }, picto('sync'));
  const abscisse = distancePossible() ? el('div', { class: 'segments petits', role: 'radiogroup', 'aria-label': 'Abscisse du profil' },
    [['temps', 'Temps'], ['distance', 'Distance']].map(([valeur, libelle]) => el('label', { title: libelle },
      el('input', { type: 'radio', name: 'abscisse', value: valeur, checked: e.abscisse === valeur, 'aria-label': libelle,
        onchange: () => { modifierVol({ abscisse: valeur }); e.abscisse = abscisseEffective(); rendreProfil(); } }),
      el('span', {}, picto(valeur))))) : null;
  return [
    el('fieldset', { class: 'pastilles' }, seriesDisponibles().map((x) => el('label', {},
      el('input', { type: 'checkbox', checked: e.actives.includes(x.cle), onchange: (ev) => {
        // le choix mémorisé (commun à tous les vols) change d'une courbe ; il n'est pas réduit à ce que ce vol possède
        const base = reglages.vol.variables.filter((c) => c !== x.cle);
        modifierVol({ variables: ev.target.checked ? [...base, x.cle] : base });
        e.actives = actifs();
        e.graphique.definirPanneaux(panneauxProfil());
      } }), el('span', { style: { '--couleur': x.couleur } }, el('i', { class: 'pt' }), x.nom)))),
    abscisse, sync,
    el('span', { class: 'aide' }, 'Molette ou pincement : zoom · glisser : déplacer · double-clic : tout voir'),
  ].filter(Boolean);
}

// Profil (re)construit avec l'abscisse choisie : phases, pauses et marqueurs sont convertis dans cette unité ; la portion affichée est gardée.
export function rendreProfil() {
  const s = e.serie, a = e.analyse;
  document.getElementById('commandes-profil').replaceChildren(...commandesProfil());
  const marqueurs = [
    ...(a?.decollages ?? []).map((x) => ({ t: versX(relatif(x.t)), libelle: 'Décollage', couleur: '#f08c00' })),
    ...(a?.atterrissages ?? []).filter((x) => x.type !== 'rebond').map((x) => ({ t: versX(relatif(x.t)), libelle: `Atterrissage ${tauxVertical(x.vz_contact)}`, couleur: '#d4202c' })),
  ];
  const distance = e.abscisse === 'distance';
  e.graphique?.detruire();
  e.graphique = new GraphiqueTemps(document.getElementById('toile'), {
    colonnes: s, abscisse: abscisses(), panneaux: panneauxProfil(), zoom: true, lisser: true, marqueurs,
    formatTemps: distance ? formatDistance : chrono, graduer: distance ? graduerDistance : undefined, largeurMin: distance ? 0.05 : 5000,
    phases: (a?.phases ?? []).map((p) => ({ de: versX(relatif(p.debut)), a: versX(relatif(p.fin)), couleur: PHASES[p.phase]?.couleur ?? '#868e96', libelle: PHASES[p.phase]?.libelle })),
    pauses: (a?.pauses ?? []).map((p) => ({ de: versX(relatif(p.debut)), a: versX(relatif(p.fin)) })),
    onSurvol: (i) => surMarqueur(i), contenuInfo: contenuBulle, onDomaine: surDomaine,
  });
  if (e.portion) e.graphique.montrerIndices(...e.portion);
}
