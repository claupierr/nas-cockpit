// Paramètres, onglet FsHub : clé du compte (envoyée au serveur, jamais relue) et import des vols, suivi par suivi-tache.js.
import { envoyer } from '../noyau/api.js';
import { $, el } from '../noyau/dom.js';
import { dateHeure, nombre } from '../noyau/format.js';
import { signaler } from '../noyau/message.js';
import { suiviTache } from './suivi-tache.js';

let remplacement = false;                        // formulaire rouvert pour changer une clé déjà enregistrée
let suivi = null;

function afficher({ compte, vols, tache }) {
  const faits = [
    ['Compte', compte ? `${compte.nom || 'pilote'} (n° ${compte.pilote}), clé enregistrée le ${dateHeure(compte.enregistree)}` : 'aucune clé enregistrée'],
    ['Vols importés', nombre(vols)],
  ];
  if (tache.dernier) faits.push(['Dernier import', `${dateHeure(tache.dernier.fin)} : ${tache.dernier.message}`]);
  $('faits-fshub').replaceChildren(...faits.map(([dt, dd]) => el('div', {}, el('dt', {}, dt), el('dd', {}, dd))));
  $('form-fshub').hidden = Boolean(compte) && !remplacement;
  $('actions-fshub').hidden = !compte || remplacement;
  $('b-annuler-fshub').hidden = !remplacement;
  for (const id of ['b-remplacer-fshub', 'b-oublier-fshub']) $(id).disabled = tache.en_cours;
}

async function enregistrerCle(evenement) {
  evenement.preventDefault();
  $('b-cle-fshub').disabled = true;
  try {
    const etat = await envoyer('PUT', '/api/fshub/cle', { cle: $('cle-fshub').value });
    $('cle-fshub').value = '';
    remplacement = false;
    suivi.montrer(etat);
    signaler(`Clé enregistrée : compte FsHub de ${etat.compte.nom || `n° ${etat.compte.pilote}`}.`);
  } catch (erreur) {
    signaler(`Clé non enregistrée : ${erreur.message}`, true);
  }
  $('b-cle-fshub').disabled = false;
}

async function oublierCle() {
  if (!confirm('Oublier la clé FsHub ? Les vols déjà importés restent dans le carnet.')) return;
  try {
    suivi.montrer(await envoyer('DELETE', '/api/fshub/cle'));
    signaler('Clé FsHub oubliée.');
  } catch (erreur) {
    signaler(`Clé non effacée : ${erreur.message}`, true);
  }
}

// L'état n'est lu que lorsque l'onglet est montré.
export function ouvrirFshub() { suivi.ouvrir().catch(suivi.echec); }

export function preparerFshub() {
  suivi = suiviTache({ etat: '/api/fshub', lancement: '/api/fshub/import', bouton: $('b-fshub'), etape: $('etape-fshub'),
    libelles: { repos: 'Importer mes vols', enCours: 'Import en cours…' }, afficher });
  const remplacer = (oui) => { remplacement = oui; $('cle-fshub').value = ''; ouvrirFshub(); };
  $('form-fshub').addEventListener('submit', enregistrerCle);
  $('b-remplacer-fshub').addEventListener('click', () => remplacer(true));
  $('b-annuler-fshub').addEventListener('click', () => remplacer(false));
  $('b-oublier-fshub').addEventListener('click', oublierCle);
}
