// Tableau de bord, sur le modèle de tracker : indicateurs des 365 derniers jours ; filtre par type d'aéroplane (légende cliquable) et métrique
// (vols, heures, distance, atterrissages) ; « Évolution » (histogramme empilé par type, vue glissante : glisser pour remonter le temps, molette
// ou pincement pour changer d'échelle, de la semaine à l'année) ; « Comparaison des années » (cumul jour par jour depuis le 1er janvier) ; puis
// avions, qualité des atterrissages, aéroports et taux dans le temps, sur la période choisie. Choix mémorisés sur le serveur (réglage `tableau`).
import { signaler } from '../noyau/erreurs.js';
import { lireVols } from '../noyau/api.js';
import { activerBalayage } from '../gestes/balayage.js';
import { activerOndulations } from '../noyau/dom.js';
import { chargerReglages } from '../noyau/reglages.js';
import { atterrissagesDe, volsReels } from '../donnees/agregats.js';
import { choix, dessinerTout, etat, initialiserChoix } from '../rendu/tableau-etat.js';
import { telephone } from '../rendu/tableau-graphiques.js';
import { rendre } from '../rendu/tableau-rendu.js';

await chargerReglages(signaler);
initialiserChoix();

activerOndulations();
activerBalayage();
telephone.addEventListener('change', () => { if (etat.vols.length) rendre(); });
etat.vols = volsReels((await lireVols()).vols).map((v) => ({ ...v, nbAtterrissages: atterrissagesDe([v]).length }));
globalThis.choixTableau = choix;          // pour la console du navigateur et les tests
rendre();
let attente = 0;
new ResizeObserver(() => { cancelAnimationFrame(attente); attente = requestAnimationFrame(dessinerTout); }).observe(document.getElementById('cartes'));
