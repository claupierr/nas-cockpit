// Réglages de l'utilisateur, enregistrés sur le serveur (communs à tous les appareils) : appliqués aussitôt, envoyés peu
// après (regroupés), et au plus tard quand la page se ferme. Repris de tracker.
import { envoyer, lire } from './api.js';

export const reglages = {};
let aEnregistrer = {};
let minuterie = null;
let signalerErreur = () => {};

// Valeurs de secours, si le serveur ne répond pas : les mêmes que celles du serveur (serveur/reglages.py, REGLAGES_DEFAUT).
export const DEFAUTS = {
  periode: { mode: 'tout' }, distance: { mode: 'toutes', seuil: 50 }, avions_masques: [], filtres_replie: false, fond: 'plan-ign', fond_vol: 'plan-ign',
  projection: 'mercator', fonds_reglages: {},
  table: { hauteur: 0.33, repliee: false }, cadrage: null,
  vol: { variables: ['alt_mer', 'terrain', 'vs_sol'], couleur: 'vs_sol', mode: 'continu', paliers: {}, couleurs_paliers: {}, legende_masquee: false,
    panneau_replie: false, profil_replie: false, profil_hauteur: 0.34, synchro: true, abscisse: 'temps', exageration: 1, en3d: false },
  tableau: { periode: '12', replies: [], metrique: 'heures', types_masques: [], evolution: { jours: 365, fin: null },
    comparaison: { masquees: [], vue: { debut: 0, jours: 365 } } },
  application: { inactif_min: 30, corps_max_mo: 2 },
  enregistreur: { seuil_altitude_ft: 100, seuil_vitesse_entree_kt: 30, seuil_vitesse_sortie_kt: 25, calme_s: 5, pause_max_s: 600, lot_duree_s: 30,
    lot_max_echantillons: 500, reconnexion_s: 5, envoi_intervalle_s: 2, envoi_delai_s: 10, tampon_max_mo: 500 },
};

// Lit les réglages avant de construire la page (la carte naît sur le bon fond). Si le serveur ne répond pas, la page marche
// avec les valeurs de secours et l'erreur est signalée : jamais en silence.
export async function chargerReglages(signaler) {
  signalerErreur = signaler;
  try {
    Object.assign(reglages, await lire('/api/reglages'));
  } catch (erreur) {
    Object.assign(reglages, structuredClone(DEFAUTS));
    signaler(erreur);
  }
  return reglages;
}

async function enregistrer(options = {}) {
  const corps = aEnregistrer;
  aEnregistrer = {};
  if (!Object.keys(corps).length) return;
  try {
    await envoyer('PATCH', '/api/reglages', corps, options);
  } catch (erreur) {
    signalerErreur(new Error(`Réglages non enregistrés : ${erreur.message}`));
  }
}

export function modifier(changement) {
  Object.assign(reglages, changement);
  Object.assign(aEnregistrer, changement);
  clearTimeout(minuterie);
  minuterie = setTimeout(enregistrer, 500);
}

addEventListener('pagehide', () => {
  clearTimeout(minuterie);
  enregistrer({ keepalive: true });
});
