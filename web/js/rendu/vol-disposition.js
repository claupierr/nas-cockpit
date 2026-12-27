// Page d'un vol : disposition — panneau et profil rabattables, profil redimensionnable, téléphone sur un seul écran avec volet Stats.
import { modifierVol } from './vol-etat.js';
import { animerRepli, marquerRepli } from '../gestes/repli.js';
import { brancherPoignee } from '../gestes/poignee.js';
import { el } from '../noyau/dom.js';
import { picto } from '../noyau/pictos.js';
import { reglages } from '../noyau/reglages.js';

// --- Panneau de gauche et profil : rabattables (mouvement animé), le profil aussi redimensionnable ---------------------
const telephone = matchMedia('(max-width: 860px)');

// Téléphone (portrait, ou paysage au doigt) : un seul écran, carte et profil ; les statistiques dans un volet qui glisse sur le profil.
const unEcran = matchMedia('(max-width: 760px), (max-height: 540px) and (pointer: coarse)');

// Bouton « Stats » : dans la barre du profil, juste après son titre (hors de la rangée des commandes, qui défile au téléphone).
function installerStats() {
  const titre = document.getElementById('b-replier-profil');
  titre.after(el('button', { type: 'button', id: 'b-stats', class: 'bouton petit seulement-telephone', 'aria-expanded': 'false', 'aria-controls': 'panneau',
    onclick: () => basculerStats(!document.querySelector('.vol').classList.contains('stats-ouvert')) }, picto('stats'), 'Stats'));
}

export function basculerStats(ouvert) {
  document.querySelector('.vol').classList.toggle('stats-ouvert', ouvert);
  document.getElementById('b-stats')?.setAttribute('aria-expanded', String(ouvert));
  document.getElementById('b-stats')?.classList.toggle('actif', ouvert);
}

const zoneProfil = document.getElementById('zone-profil');

// État final du profil (DOM seulement) ; le repli lui-même est animé par repli.js. Sur téléphone, la hauteur est fixe.
function appliquerProfil(replie) {
  zoneProfil.classList.toggle('replie', replie);
  const fixe = telephone.matches && !unEcran.matches;               // fenêtre étroite mais pas téléphone : page qui défile, profil de hauteur fixe
  zoneProfil.style.height = replie || fixe ? '' : `${Math.round(reglages.vol.profil_hauteur * 1000) / 10}dvh`;
  document.getElementById('b-replier-profil').setAttribute('aria-expanded', String(!replie));
  marquerRepli(zoneProfil, replie);
}

function disposer() {
  const replie = reglages.vol.panneau_replie;
  document.querySelector('.vol').classList.toggle('panneau-replie', replie);
  const bouton = document.getElementById('b-panneau');
  bouton.setAttribute('aria-expanded', String(!replie));
  bouton.setAttribute('aria-label', replie ? 'Déplier le panneau du vol' : 'Replier le panneau du vol');
  bouton.firstElementChild.textContent = replie ? '›' : '‹';
  appliquerProfil(reglages.vol.profil_replie);
}

export function installerDisposition() {
  const barre = zoneProfil.querySelector('.barre-profil');
  disposer();
  telephone.addEventListener('change', disposer);
  unEcran.addEventListener('change', () => { basculerStats(false); disposer(); });
  installerStats();
  document.getElementById('b-panneau').addEventListener('click', () => { modifierVol({ panneau_replie: !reglages.vol.panneau_replie }); disposer(); });
  const basculer = () => animerRepli(zoneProfil, !reglages.vol.profil_replie, {
    appliquer: appliquerProfil,
    hauteurReplie: () => barre.offsetHeight + 1,
    apres: (replie) => modifierVol({ profil_replie: replie }),
  });
  document.getElementById('b-replier-profil').addEventListener('click', basculer);
  // un clic sur la barre du profil, hors boutons et choix, le rabat (comme la table de la page Vols)
  barre.addEventListener('click', (ev) => { if (!ev.target.closest('button, label, input, a')) basculer(); });
  const poignee = document.getElementById('poignee-profil');
  brancherPoignee(poignee, zoneProfil, { maximum: 0.8, classeRepli: 'replie', estReplie: () => reglages.vol.profil_replie,
    baseClavier: () => reglages.vol.profil_hauteur,
    memoriser: (hauteur) => modifierVol({ profil_hauteur: hauteur, profil_replie: false }), appliquer: () => appliquerProfil(false) });
}
