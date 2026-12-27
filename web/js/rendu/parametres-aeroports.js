// Paramètres, onglet Aéroports : mise à jour des aéroports et des pistes (OurAirports), suivie par suivi-tache.js.
import { $, el } from '../noyau/dom.js';
import { dateHeure, nombre } from '../noyau/format.js';
import { suiviTache } from './suivi-tache.js';

const PERIODE_MS = 2000;
const mo = (octets) => `${(octets / 1e6).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} Mo`;

function afficher(etat) {
  const { fichiers, tache } = etat;
  const date = Math.min(...Object.values(fichiers).filter(Boolean).map((f) => f.date));
  const faits = [
    ['Fichiers', Object.values(fichiers).every(Boolean)
      ? `téléchargés le ${dateHeure(date)} (${mo(Object.values(fichiers).reduce((s, f) => s + f.taille, 0))})` : 'absents : aucun aéroport n’est reconnu'],
    ['Aéroports', etat.chargee ? nombre(etat.aeroports) : 'en cours de chargement…'],
    ['Pistes', etat.chargee ? nombre(etat.pistes) : '…'],
  ];
  if (tache.dernier) faits.push(['Dernière mise à jour', `${dateHeure(tache.dernier.fin)} : ${tache.dernier.statut === 'ok' ? 'réussie' : 'en échec'}`]);
  $('faits-aeroports').replaceChildren(...faits.map(([dt, dd]) => el('div', {}, el('dt', {}, dt), el('dd', {}, dd))));
}

const suivi = suiviTache({ etat: '/api/aeroports', lancement: '/api/aeroports/mise-a-jour', bouton: $('b-aeroports'), etape: $('etape-aeroports'),
  libelles: { repos: 'Mettre à jour', enCours: 'Mise à jour en cours…' }, afficher });

// Si le service vient de démarrer, la base se charge encore (≈ 3 s) : on relit jusqu'à ce qu'elle soit prête.
export async function ouvrirAeroports() {
  const etat = await suivi.ouvrir();
  if (!etat.tache.en_cours && !etat.chargee) setTimeout(() => ouvrirAeroports().catch(suivi.echec), PERIODE_MS);
}
