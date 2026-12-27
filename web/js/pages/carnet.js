// Page Carnet : démarrage. Les réglages sont lus sur le serveur avant de construire la page ; la liste des vols et l'aperçu des traces avant
// de créer la carte. Le reste est dans rendu/ : état (carnet-etat), filtres, table et carte du Carnet.
import { signaler as signalerErreur } from '../noyau/erreurs.js';
import { lireVols } from '../noyau/api.js';
import { activerBalayage } from '../gestes/balayage.js';
import { activerOndulations, suivreHauteurUtile } from '../noyau/dom.js';
import { chargerReglages, modifier, reglages } from '../noyau/reglages.js';
import { arbre, classementDisponible, elaguer } from '../donnees/avions.js';
import { LIMITE_VOLS, etat } from '../rendu/carnet-etat.js';
import { brancherFiltres } from '../rendu/carnet-filtres.js';
import { brancherTable, installerPanneauTable, rendreEntete } from '../rendu/carnet-table.js';
import { actualiser, carte, chargerTraces, creerLaCarte } from '../rendu/carnet-carte.js';

// Les réglages (période, avions masqués, fond de plan) sont lus sur le serveur avant de construire la page.
await chargerReglages(signalerErreur);
etat.masques = new Set(reglages.avions_masques);
brancherFiltres();

// --- Démarrage ------------------------------------------------------------------------------------------------
// Liste des vols reçue (au démarrage, puis toutes les 30 s si elle a changé).
function recevoir(vols) {
  etat.vols = vols;
  if (vols.length && vols.length < LIMITE_VOLS && classementDisponible(vols)) {      // clés masquées devenues sans objet : retirées de l'écran et du serveur
    // (jamais sur une liste vide ou tronquée par la limite : on retirerait des clés d'avions simplement absents de la page reçue)
    const utiles = elaguer(arbre(vols), etat.masques);
    if (utiles.size !== etat.masques.size) { etat.masques = utiles; modifier({ avions_masques: [...utiles] }); }
  }
}
const signature = (liste) => JSON.stringify(liste.map((v) => [v.uuid, v.statut, v.nb_echantillons, v.analyse]));
async function relire() {
  const { vols } = await lireVols();
  if (signature(vols) === signature(etat.vols)) return;
  etat.traces.clear();
  recevoir(vols);
  actualiser();
}

suivreHauteurUtile();
activerOndulations();
activerBalayage();
installerPanneauTable();
rendreEntete();
brancherTable();

// La carte naît avec la vue définitive : liste des vols et aperçu des traces lus d'abord.
async function demarrer() {
  const [{ vols }, apercu] = await Promise.all([lireVols(), chargerTraces(0)]);
  recevoir(vols);
  creerLaCarte(apercu);
}

demarrer().catch((erreur) => signalerErreur(new Error(`Chargement impossible : ${erreur.message}`)));
// Nouveaux vols : la liste est relue toutes les 30 s (étiquette de cache : sans changement, le serveur répond 304). Un échec réseau
// passager garde la liste affichée et se réessaie ; il est journalisé dans la console, pas affiché.
setInterval(() => { if (carte) relire().catch((erreur) => console.warn('actualisation de la liste :', erreur.message)); }, 30_000);
