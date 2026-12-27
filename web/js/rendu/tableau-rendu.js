// Tableau de bord : rendu de la page entière (commandes, indicateurs, toutes les cartes), refait à chaque changement de choix.
import { carteAeroports, carteAvions, carteClasses, carteTaux } from './tableau-cartes.js';
import { choixMetrique, choixPeriode, filtreTypes, indicateurs, retenus } from './tableau-commandes.js';
import { carteComparaison } from './tableau-comparaison.js';
import { choix, dessinerTout, dessins, memoriser, METRIQUES, PERIODES } from './tableau-etat.js';
import { carteEvolution } from './tableau-evolution.js';
import { dimensionner } from './tableau-graphiques.js';
import { depuis } from '../donnees/agregats.js';
import { fermerInfobulle } from '../gestes/zone-graphique.js';
import { el } from '../noyau/dom.js';

// --- Rendu ----------------------------------------------------------------------------------------------------------------
export function rendre() {
  dimensionner();
  fermerInfobulle();
  const metrique = METRIQUES[choix.metrique] ?? METRIQUES.heures;
  const vols = retenus();
  const periode = PERIODES.find((p) => p.id === choix.periode) ?? PERIODES[1];
  const surPeriode = depuis(vols, periode.mois);
  indicateurs(vols);
  document.getElementById('commandes').replaceChildren(
    el('div', { class: 'ligne' }, filtreTypes(), choixMetrique()),
    el('div', { class: 'ligne periode-cartes' }, el('span', { class: 'aide' }, 'Avions, atterrissages et aéroports :'), choixPeriode()));
  dessins.length = 0;
  document.getElementById('cartes').replaceChildren(carteEvolution(vols, metrique), carteComparaison(vols, metrique),
    carteAvions(surPeriode), carteClasses(surPeriode), carteAeroports(surPeriode), carteTaux(surPeriode));
  dessinerTout();
  memoriser();
}
