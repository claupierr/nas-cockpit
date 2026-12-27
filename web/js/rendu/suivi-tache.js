// Tâche longue du serveur (tache_de_fond.py) suivie par une page : un bouton la lance, l'état est relu toutes les 2 s tant qu'elle dure, puis
// son bilan s'affiche en message passager (rouge en cas d'échec). `afficher(etat)` met la page à jour à chaque lecture.
import { envoyer, lire } from '../noyau/api.js';
import { signaler } from '../noyau/message.js';

const PERIODE_MS = 2000;

export function suiviTache({ etat: adresse, lancement, bouton, libelles, etape, afficher }) {
  let minuteur = null;

  function montrer(etat) {
    const { tache } = etat;
    bouton.disabled = tache.en_cours;
    bouton.classList.toggle('en-cours', tache.en_cours);
    bouton.querySelector('span').textContent = tache.en_cours ? libelles.enCours : libelles.repos;
    const avancement = tache.avancement ? ` : ${tache.avancement.fait} sur ${tache.avancement.total}` : '';
    etape.textContent = tache.en_cours ? `${tache.libelle ?? ''}${avancement}…` : '';
    afficher(etat);
  }
  function echec(erreur) {
    clearTimeout(minuteur);
    signaler(`${libelles.enCours.replace('…', '')} : ${erreur.message}`, true);
    bouton.disabled = false;
    bouton.classList.remove('en-cours');
    bouton.querySelector('span').textContent = libelles.repos;
    etape.textContent = '';
  }
  function relirePlusTard() {
    clearTimeout(minuteur);
    minuteur = setTimeout(() => suivre().catch(echec), PERIODE_MS);
  }
  async function suivre() {
    const etat = await lire(adresse);
    montrer(etat);
    if (etat.tache.en_cours) relirePlusTard();
    else if (etat.tache.dernier) signaler(etat.tache.dernier.message, etat.tache.dernier.statut !== 'ok');
  }

  bouton.addEventListener('click', async () => {
    bouton.disabled = true;
    try {
      montrer(await envoyer('POST', lancement));
    } catch (erreur) {
      if (erreur.statut !== 409) { echec(erreur); return; }   // 409 : elle tourne déjà (autre onglet) : on la suit
    }
    relirePlusTard();
  });

  // À l'ouverture : l'état, et le suivi si la tâche tourne déjà (lancée d'un autre appareil, ou page rechargée).
  return { montrer, echec, async ouvrir() {
    const etat = await lire(adresse);
    montrer(etat);
    if (etat.tache.en_cours) relirePlusTard();
    return etat;
  } };
}
