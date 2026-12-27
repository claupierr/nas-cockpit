// Page Paramètres : onglets Aéroports, Enregistreur Windows (guide, téléchargement, réglages), FsHub et Application. Une adresse terminée par
// « #enregistreur » ouvre directement le guide.
import '../noyau/erreurs.js';
import { CHAMPS_APPLICATION } from '../config/application.js';
import { brancherOnglets } from '../gestes/onglets.js';
import { $, activerOndulations } from '../noyau/dom.js';
import { signaler } from '../noyau/message.js';
import { chargerReglages } from '../noyau/reglages.js';
import { formulaireReglages } from '../rendu/formulaire-reglages.js';
import { ouvrirAeroports } from '../rendu/parametres-aeroports.js';
import { preparerEnregistreur, suivreEnregistreur } from '../rendu/parametres-enregistreur.js';
import { ouvrirFshub, preparerFshub } from '../rendu/parametres-fshub.js';

activerOndulations();
ouvrirAeroports().catch((erreur) => signaler(`Chargement impossible : ${erreur.message}`, true));
await chargerReglages((erreur) => signaler(erreur.message, true));
preparerEnregistreur();
preparerFshub();
$('reglages-application').replaceChildren(formulaireReglages('application', CHAMPS_APPLICATION));
brancherOnglets($('parametres'), (id) => {
  suivreEnregistreur(id === 'enregistreur');
  if (id === 'fshub') ouvrirFshub();
});
