// Réglages de fonctionnement de la page Paramètres (constantes seulement) : mêmes clés, bornes et défauts que serveur/reglages_application.py
// (égalité testée). `cle`, `nom`, `unite`, `min`, `max`, `pas`, `aide`.
export const CHAMPS_APPLICATION = [
  { cle: 'inactif_min', nom: 'Clore un vol interrompu après', unite: 'minutes', min: 1, max: 1440, pas: 1,
    aide: 'Simulateur planté ou PC éteint : sans nouvelles de l’enregistreur pendant ce délai, le vol est clos et analysé.' },
  { cle: 'corps_max_mo', nom: 'Taille maximale d’un envoi', unite: 'Mo', min: 1, max: 64, pas: 1,
    aide: 'Protection du serveur. Un envoi normal pèse environ 0,25 Mo : à ne changer que si des vols sont refusés (erreur 413).' },
];

export const CHAMPS_ENREGISTREUR = [
  { cle: 'seuil_altitude_ft', nom: 'Mesures rapides en dessous de', unite: 'ft au-dessus du sol', min: 10, max: 2000, pas: 1,
    aide: 'Près du sol, l’enregistreur lit le simulateur environ 37 fois par seconde au lieu d’une : le toucher est mesuré finement.' },
  { cle: 'seuil_vitesse_entree_kt', nom: 'Mesures rapides au sol au-delà de', unite: 'kt', min: 5, max: 200, pas: 1,
    aide: 'Vitesse à partir de laquelle une course au décollage commence.' },
  { cle: 'seuil_vitesse_sortie_kt', nom: 'Retour aux mesures lentes sous', unite: 'kt', min: 1, max: 200, pas: 1,
    aide: 'Un peu plus bas que la précédente, pour ne pas hésiter entre les deux rythmes.' },
  { cle: 'calme_s', nom: 'Garder les mesures rapides encore', unite: 's', min: 0, max: 120, pas: 1,
    aide: 'Durée gardée après la fin du décollage ou de l’atterrissage.' },
  { cle: 'pause_max_s', nom: 'Terminer le vol après une pause de', unite: 's', min: 10, max: 86400, pas: 1,
    aide: 'Le menu principal de MSFS compte comme une pause : au-delà, le vol est considéré comme fini.' },
];

export const CHAMPS_ENREGISTREUR_TECHNIQUES = [
  { cle: 'lot_duree_s', nom: 'Durée d’un envoi', unite: 's', min: 1, max: 300, pas: 1, aide: 'Au plus cette durée de vol est perdue si le PC s’arrête net.' },
  { cle: 'lot_max_echantillons', nom: 'Mesures par envoi', unite: 'au plus', min: 10, max: 600, pas: 1, aide: 'L’envoi part dès que l’une des deux limites est atteinte.' },
  { cle: 'envoi_intervalle_s', nom: 'Intervalle entre deux envois', unite: 's', min: 0.5, max: 60, pas: 0.5, aide: 'Allongé tout seul, jusqu’à une minute, quand Cockpit est injoignable.' },
  { cle: 'envoi_delai_s', nom: 'Attente d’une réponse', unite: 's', min: 1, max: 120, pas: 1, aide: 'À augmenter si la liaison est très lente.' },
  { cle: 'reconnexion_s', nom: 'Chercher MSFS toutes les', unite: 's', min: 1, max: 300, pas: 1, aide: 'Tant que le simulateur n’est pas lancé.' },
  { cle: 'tampon_max_mo', nom: 'Alerte si les vols en attente dépassent', unite: 'Mo', min: 10, max: 100000, pas: 1, aide: 'Simple avertissement dans la fenêtre : rien n’est jamais effacé.' },
];
