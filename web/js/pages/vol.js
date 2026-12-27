// Page d'un vol : démarrage. Carte colorée (2D, ou 3D par le bouton à la planète), profil, indicateurs, décollages et atterrissages, détail
// d'un contact à pleine cadence. La vue (2D ou 3D) est celle de la dernière visite : le code est dans rendu/ (vol-etat, vol-panneau, vol-coloration, vol-carte, vol-3d, vol-profil, vol-synchro,
// vol-contact, vol-disposition).
import { signaler } from '../noyau/erreurs.js';
import { activerOndulations, el, suivreHauteurUtile } from '../noyau/dom.js';
import { chargerReglages, reglages } from '../noyau/reglages.js';
import { ControleBascule, ControleBoutons, creerCarte, quandPrete } from '../rendu/carte.js';
import { appliquerFond, FONDS, reglageFond } from '../rendu/fonds.js';
import { FOND_PENTE_CARTE, FOND_RELIEF_CARTE } from '../rendu/fond-relief.js';
import { BlocFonds } from '../rendu/blocs.js';
import { actifs, charger, colorationEffective, distancesCumulees, e } from '../rendu/vol-etat.js';
import { rendrePanneau } from '../rendu/vol-panneau.js';
import { ControlePleinEcran, rendreCarte } from '../rendu/vol-carte.js';
import { arriverEnVue, basculer3D, supplementRelief } from '../rendu/vol-3d.js';
import { abscisseEffective, rendreProfil } from '../rendu/vol-profil.js';
import { vueEntiere } from '../rendu/vol-synchro.js';
import { brancherFenetre, ouvrirContact } from '../rendu/vol-contact.js';
import { installerDisposition } from '../rendu/vol-disposition.js';

// --- Démarrage -------------------------------------------------------------------------------------------------
suivreHauteurUtile();
activerOndulations();
brancherFenetre();
await chargerReglages(signaler);
installerDisposition();
await charger();
e.actives = actifs();
e.coloration = colorationEffective();
if (e.serie) e.distanceNm = distancesCumulees(e.serie);
rendrePanneau();
if (e.serie) {
  e.carte = creerCarte(document.getElementById('carte'), undefined, { pleinEcran: false, boussoleInclinee: true });
  e.abscisse = abscisseEffective();
  const fonds = [...FONDS, FOND_RELIEF_CARTE, FOND_PENTE_CARTE];                // Relief et Pente n'existent que sur cette page
  const poserFond = () => appliquerFond(e.carte, reglageFond(reglages, 'fond_vol', fonds), 'ligne-halo', fonds);
  quandPrete(e.carte, () => {
    poserFond();
    rendreCarte();
    e.blocFonds = new BlocFonds('fond_vol', poserFond, { fonds, supplement: supplementRelief });
    e.carte.addControl(e.blocFonds, 'bottom-right');
    e.carte.addControl(new ControlePleinEcran(), 'top-right');
    e.carte.addControl(new ControleBoutons([{ titre: 'Rétablir la vue entière du vol', picto: 'retablir', action: vueEntiere }]), 'top-right');
    const bascule = new ControleBascule(false, { classe: 'relief', versActif: { titre: 'Vue 3D', picto: 'planete' },
      versInactif: { titre: 'Vue 2D', picto: 'carte' } }, basculer3D);
    e.carte.addControl(bascule, 'top-right');
    rendreProfil();
    arriverEnVue(bascule).catch(signaler);
    const ancre = location.hash.match(/^#(decollage|atterrissage)-(\d+)$/);
    if (ancre && e.donnees.fenetres.some((f) => f.type === ancre[1] && f.indice === Number(ancre[2]))) ouvrirContact(ancre[1], Number(ancre[2]));
  });
} else {
  document.getElementById('carte').append(el('p', { class: 'bloc-carte message-carte' }, e.detail.statut === 'ouvert' ? 'Pas encore de trace.' : 'Aucune trace à afficher pour ce vol.'));
}
