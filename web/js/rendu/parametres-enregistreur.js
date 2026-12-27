// Paramètres, onglet Enregistreur Windows : téléchargement du programme déjà réglé sur l'adresse du site, témoin de liaison et réglages.
// Le guide lui-même est écrit dans parametres.html.
import { CHAMPS_ENREGISTREUR, CHAMPS_ENREGISTREUR_TECHNIQUES } from '../config/application.js';
import { lire } from '../noyau/api.js';
import { $ } from '../noyau/dom.js';
import { dateHeure } from '../noyau/format.js';
import { signaler } from '../noyau/message.js';
import { formulaireReglages } from './formulaire-reglages.js';

const PERIODE_MS = 5000;
const LOCALES = ['localhost', '127.0.0.1', '[::1]'];
let suivi = null;
let dateVue;                                     // dernier lancement connu à l'ouverture de la page ; undefined : pas encore lu

function adresse() {
  const url = URL.parse($('adresse-site').value.trim());
  return url && ['http:', 'https:'].includes(url.protocol) ? url.href.replace(/\/$/, '') : null;
}

function majLien() {
  const choisie = adresse();
  const lien = $('lien-enregistreur');
  if (choisie) lien.href = `/api/enregistreur/cockpit-enregistreur.zip?adresse=${encodeURIComponent(choisie)}`;
  else lien.removeAttribute('href');
  $('note-adresse').hidden = !(choisie && LOCALES.includes(new URL(choisie).hostname));
}

function afficherLiaison({ version, vu }) {
  const temoin = $('temoin-enregistreur');
  const nouveau = dateVue !== undefined && vu && vu.date !== dateVue;
  if (dateVue === undefined) dateVue = vu?.date ?? null;
  if (nouveau) {
    dateVue = vu.date;
    signaler('Enregistreur relié : tout est prêt, bon vol !');
  }
  temoin.classList.toggle('relie', Boolean(vu));
  temoin.textContent = vu ? `Relié : dernier lancement le ${dateHeure(vu.date)} (version ${vu.version})`
    : 'Pas encore relié : cette ligne change toute seule au premier lancement de l’enregistreur';
  $('note-version').hidden = !vu || vu.version === version;
  $('version-site').textContent = version;
}

async function suivre() {
  clearTimeout(suivi);
  suivi = setTimeout(() => suivre().catch(echec), PERIODE_MS);
  if (!document.hidden) afficherLiaison(await lire('/api/enregistreur'));
}

function echec(erreur) {
  clearTimeout(suivi);
  signaler(`État de l’enregistreur inconnu : ${erreur.message}`, true);
}

// Le témoin n'est relu que lorsque l'onglet est montré.
export function suivreEnregistreur(montre) {
  clearTimeout(suivi);
  if (montre) suivre().catch(echec);
}

export function preparerEnregistreur() {
  $('adresse-site').value = location.origin;
  $('adresse-site').addEventListener('input', majLien);
  $('lien-enregistreur').addEventListener('click', (e) => {
    if (adresse()) return;
    e.preventDefault();
    signaler('Adresse attendue sous la forme http://192.168.1.20:8102', true);
  });
  majLien();
  $('reglages-enregistreur').replaceChildren(formulaireReglages('enregistreur', CHAMPS_ENREGISTREUR));
  $('reglages-techniques').replaceChildren(formulaireReglages('enregistreur', CHAMPS_ENREGISTREUR_TECHNIQUES));
}
