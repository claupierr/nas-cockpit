// Aéroports et pistes : phrases et agrégats d'affichage. Module pur : testable sans navigateur. Les données viennent du serveur
// (serveur/ourairports.py) : `resume.depart` et `resume.arrivee` (aéroports) et `lieu` de chaque décollage et atterrissage.
import { VIDE, pieds } from '../noyau/format.js';

// « LFBH · La Rochelle Île de Ré Airport » ; seulement le code quand FsHub n'a donné que lui.
export const nomAeroport = (aeroport) => (aeroport ? [aeroport.ident, aeroport.nom].filter(Boolean).join(' · ') : '');

// « LFBO Toulouse » : code et ville, pour un sous-titre ; le code seul si la ville est inconnue.
export const aeroportCourt = (aeroport) => (aeroport ? [aeroport.ident, aeroport.ville].filter(Boolean).join(' ') : '');

// « LFBO → LFBH » ; « En vol → LFBH », « LFBO → En vol » ou « En vol » quand le vol a commencé ou fini en l'air (courant dans MSFS) ; tiret
// pour une extrémité au sol sans aéroport connu ; tiret seul si rien n'est connu. ecrire : écriture d'un aéroport (son code sinon).
export function trajet(resume, ecrire = (aeroport) => aeroport?.ident) {
  const depart = ecrire(resume?.depart) || (resume?.debut_en_vol ? 'En vol' : VIDE);
  const arrivee = ecrire(resume?.arrivee) || (resume?.fin_en_vol ? 'En vol' : VIDE);
  return depart === arrivee && !resume?.depart ? depart : `${depart} → ${arrivee}`;
}

// « 9 ft à gauche de l'axe » (écart négatif = à gauche, comme dans OurAirports et FsHub), « sur l'axe » sous 1 ft.
export function ecartAxe(ft) {
  if (typeof ft !== 'number' || !Number.isFinite(ft)) return null;
  return Math.abs(ft) < 1 ? 'sur l’axe' : `${pieds(Math.abs(ft))} à ${ft < 0 ? 'gauche' : 'droite'} de l’axe`;
}

// Phrases décrivant la position d'un contact sur sa piste. Décollage : distance depuis le bout de piste ; atterrissage : distance au seuil
// (décalé quand la piste en a un : négative avant), puis piste restante. Sans coordonnées de piste, la piste seule est donnée, sans mesure inventée.
export function positionSurPiste(lieu, decollage) {
  if (!lieu?.piste) return [];
  const phrases = [`Piste ${lieu.piste}`];
  if (!lieu.fiable) return [...phrases, 'distances indisponibles (coordonnées de la piste absentes d’OurAirports)'];
  if (decollage) {
    phrases.push(`envol à ${pieds(lieu.depuis_bout_ft)} du bout de piste`);
  } else if (lieu.distance_seuil_ft >= 0) {
    phrases.push(`${pieds(lieu.distance_seuil_ft)} après le seuil`);
  } else if (lieu.depuis_bout_ft >= 0 && lieu.seuil_decale_ft > 0) {
    phrases.push(`${pieds(Math.abs(lieu.distance_seuil_ft))} avant le seuil décalé (${pieds(lieu.depuis_bout_ft)} du bout de piste)`);
  } else {
    phrases.push(`${pieds(Math.abs(lieu.distance_seuil_ft))} avant le seuil`);
  }
  phrases.push(ecartAxe(lieu.ecart_axe_ft));
  if (!decollage && lieu.restant_ft >= 0) phrases.push(`${pieds(lieu.restant_ft)} de piste restants`);
  return phrases.filter(Boolean);
}

// Aéroports d'une liste de vols : départs et arrivées par aéroport, le plus fréquenté d'abord ; les extrémités sans aéroport sont ignorées.
export function parAeroport(vols) {
  const groupes = new Map();
  const noter = (aeroport, genre) => {
    if (!aeroport?.ident) return;
    if (!groupes.has(aeroport.ident)) groupes.set(aeroport.ident, { ident: aeroport.ident, nom: aeroport.nom, ville: aeroport.ville, pays: aeroport.pays, departs: 0, arrivees: 0 });
    const g = groupes.get(aeroport.ident);
    g[genre] += 1;
    g.nom ??= aeroport.nom;                        // un code connu d'abord sans nom puis avec : on garde le nom
  };
  for (const v of vols) {
    noter(v.resume?.depart, 'departs');
    noter(v.resume?.arrivee, 'arrivees');
  }
  return [...groupes.values()].sort((a, b) => (b.departs + b.arrivees) - (a.departs + a.arrivees) || a.ident.localeCompare(b.ident));
}
