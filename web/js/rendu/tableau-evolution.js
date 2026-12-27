// Tableau de bord : carte « Évolution », histogramme empilé par type sur une vue glissante (glisser, molette, pincement).
import { aujourdhui, carte, choix, memoriser } from './tableau-etat.js';
import { GAUCHE, histogramme, L } from './tableau-graphiques.js';
import { bornesEvolution, date, empiler, EVOLUTION_DEFAUT, granulariteDe, jour, JOUR_MS, maximumSerie, NOMS_GRANULARITE, reglerEvolution } from '../donnees/evolution.js';
import { zoneGraphique } from '../gestes/zone-graphique.js';
import { el } from '../noyau/dom.js';
import { dateCourte } from '../noyau/format.js';
import { picto } from '../noyau/pictos.js';

// --- Évolution : vue glissante -------------------------------------------------------------------------------------
export function carteEvolution(vols, metrique) {
  const titre = el('small', {});
  const legende = el('ul', { class: 'legende' });
  const parDefaut = el('button', { type: 'button', class: 'bouton petit', title: 'Revenir aux 12 derniers mois, par mois',
    onclick: () => { choix.evolution = { ...EVOLUTION_DEFAUT }; redessiner(); memoriser(); } }, picto('retablir'), 'Par défaut');
  const maximums = new Map();
  const maximum = (granularite) => {
    if (!maximums.has(granularite)) maximums.set(granularite, maximumSerie(vols, metrique.valeur, granularite));
    return maximums.get(granularite);
  };
  let graphique = null;
  const redessiner = () => {
    const [t0, t1] = bornesEvolution(choix.evolution, aujourdhui());
    const debut = jour(new Date(t0)), fin = jour(new Date(t1 - JOUR_MS));
    const granularite = granulariteDe(choix.evolution.jours);
    const { suite, series } = empiler(vols, metrique.valeur, debut, fin, granularite);
    titre.textContent = `${dateCourte(date(debut).getTime())} au ${dateCourte(date(fin).getTime())}, ${NOMS_GRANULARITE[granularite]}`;
    if (series.length) {
      const dessin = histogramme(suite, series, metrique, t0, t1, maximum(granularite));
      graphique.afficher(dessin.racine, dessin.survol);
    } else {
      graphique.afficher(el('p', { class: 'aide vide' }, 'Aucun vol sur cette période.'), null);
    }
    legende.replaceChildren(...series.map((s) => el('li', { style: { '--couleur': s.couleur } }, s.nom)));
    parDefaut.disabled = choix.evolution.jours === EVOLUTION_DEFAUT.jours && choix.evolution.fin === null;
  };
  graphique = zoneGraphique({
    titre: 'Glisser pour remonter le temps ; molette ou pincement pour changer d’échelle',
    geometrie: () => ({ gauche: GAUCHE, largeur: L }),
    vue: () => { const [t0, t1] = bornesEvolution(choix.evolution, aujourdhui()); return [t0, t1 - t0]; },
    regler: (debut, etendue) => { choix.evolution = reglerEvolution(etendue / JOUR_MS, debut + etendue - JOUR_MS, aujourdhui()); },
    redessiner,
    memoriser,
  });
  redessiner();
  return carte('evolution', 'Évolution', titre, el('div', {}, graphique.zone, legende), true, parDefaut);
}
