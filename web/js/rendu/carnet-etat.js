// Carnet : état partagé par la carte, la table et les filtres (vols reçus, tri, survol, avions masqués, traces chargées) et vols retenus
// par les filtres.
import { reglages } from '../noyau/reglages.js';
import { aeronefDe, visible } from '../donnees/avions.js';
import { creerFiltre } from '../donnees/filtres.js';

export const LIMITE_VOLS = 5000;     // la page demande au plus ce nombre de vols (api.js)

// Marge de l'ajustement : à gauche, la place du bloc de filtres, pour que la trace ne passe pas dessous (sauf sur un écran étroit).
export const marge = () => (innerWidth > 820 ? { top: 50, bottom: 70, left: 360, right: 70 } : 60);

// Les avions masqués sont lus dans les réglages par la page, une fois ceux-ci chargés (pages/carnet.js).
export const etat = { vols: [], tri: { cle: 'debut', sens: -1 }, survol: null, masques: new Set(),
  niveau: null, traces: new Map(), cartePrete: false };

// Couleur d'une trace et de son repère : celle du type d'aéroplane (avion léger, turbopropulseur, ligne…).
export const teinteDe = (vol) => aeronefDe(vol).couleur;

// Vols retenus par les filtres : période et distance (filtres.js, comme tracker), avions masqués.
export function visibles() {
  const filtre = creerFiltre(reglages);
  return etat.vols.filter((v) => filtre(v) && visible(v, etat.masques));
}
