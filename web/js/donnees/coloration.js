// Coloration de la trace d'un vol selon une variable : dégradé continu (jet) ou paliers aux seuils et couleurs réglables.
// Module pur : testable sans navigateur. Même principe que la coloration d'une activité dans tracker.
import { jet } from './palette.js';
import { decimal, forceG, noeuds, pieds, tauxVertical } from '../noyau/format.js';

// Teintes proposées pour les paliers (les mêmes que tracker ; le serveur n'en accepte pas d'autres : serveur/reglages.py).
export const TEINTES_PALIERS = [
  ['#0070C0', 'bleu'], ['#00B0F0', 'bleu clair'], ['#00B050', 'vert'], ['#92D050', 'vert clair'],
  ['#FFFF00', 'jaune'], ['#FFC000', 'orange'], ['#FF0000', 'rouge'], ['#C00000', 'rouge foncé'],
];
export const COULEUR_UNIE = '#d4202c';      // trace sans coloration
export const COULEUR_ABSENTE = '#868e96';   // mesure manquante

// Variables qui peuvent colorer la trace, dans l'ordre des pictos. `echelle` écrit les seuils et bornes de la légende ;
// `paliersDefaut` : seuils propres à la grandeur (sinon calculés sur l'étendue des valeurs du vol).
export const COLORATIONS = [
  { cle: 'aucune', libelle: 'Couleur unie', picto: 'trace' },
  { cle: 'alt_mer', libelle: 'Altitude', unite: 'ft', couleur: '#1c7ed6', picto: 'montagne', echelle: pieds },
  { cle: 'alt_sol', libelle: 'Hauteur sol', unite: 'ft', couleur: '#37b24d', picto: 'hauteur', echelle: pieds, paliersDefaut: [50, 200, 500, 1000, 2000] },
  { cle: 'vs_sol', libelle: 'Vitesse sol', unite: 'kt', couleur: '#e8590c', picto: 'vitesse', echelle: noeuds },
  { cle: 'vz', libelle: 'Taux vertical', unite: 'ft/min', couleur: '#7048e8', picto: 'tauxv', echelle: tauxVertical,
    paliersDefaut: [-1000, -500, -200, 200, 500, 1000] },
  { cle: 'g', libelle: 'g', unite: 'g', couleur: '#c92a2a', picto: 'force', echelle: forceG, paliersDefaut: [0.9, 1.1, 1.25, 1.5, 2] },
];
export const definition = (cle) => COLORATIONS.find((c) => c.cle === cle && c.cle !== 'aucune') ?? null;
// repli quand une grandeur n'a pas d'écriture propre
export const ecrire = (def, v) => (def.echelle ?? decimal)(v);

// Valeur au quantile q (0 à 1) des mesures présentes ; null s'il n'y en a aucune.
export function quantile(valeurs, q) {
  const tries = valeurs.filter((v) => typeof v === 'number' && Number.isFinite(v)).sort((a, b) => a - b);
  return tries.length ? tries[Math.min(tries.length - 1, Math.floor(q * tries.length))] : null;
}

export const arrondi = (v, pas) => Math.round(v / pas) * pas;

// Pas « lisible » (1, 2, 2,5, 5 × 10^n) pour environ cinq paliers sur l'étendue.
export function pasLisible(etendue) {
  const brut = etendue / 5;
  const puissance = 10 ** Math.floor(Math.log10(brut || 1));
  return [1, 2, 2.5, 5, 10].map((k) => k * puissance).find((p) => p >= brut) ?? puissance * 10;
}

// Couleurs par défaut de `nombre` paliers : teintes réparties du bleu au rouge.
export function couleursParDefaut(nombre, inverse = false) {
  const derniere = TEINTES_PALIERS.length - 1;
  const couleurs = Array.from({ length: nombre }, (_, k) => TEINTES_PALIERS[nombre === 1 ? 0 : Math.round((k * derniere) / (nombre - 1))][0]);
  return inverse ? couleurs.reverse() : couleurs;
}

// Coloration d'une variable pour un vol : { mode, bas, haut } (continu) ou { mode, bas, seuils, couleurs } (paliers), et
// `couleur(v)` qui donne la couleur d'une mesure. Les bornes sont les quantiles 2 % et 98 % (une mesure aberrante
// n'écrase pas l'échelle). `seuilsEnregistres` / `couleursEnregistrees` : réglages de l'utilisateur ; les couleurs ne valent que
// pour le même nombre de paliers.
export function coloration(valeurs, def, mode, seuilsEnregistres, couleursEnregistrees) {
  const bas = quantile(valeurs, 0.02), haut = quantile(valeurs, 0.98);
  if (bas === null) return null;                                    // aucune mesure : rien à colorer
  if (mode === 'continu') {
    const etendue = haut - bas || 1;
    return { mode, bas, haut, couleur: (v) => jet((v - bas) / etendue) };
  }
  let seuils = seuilsEnregistres ?? def.paliersDefaut;
  if (!seuils) {
    const pas = pasLisible(haut - bas);
    seuils = [];
    for (let v = arrondi(bas, pas) + pas; v < haut; v += pas) seuils.push(Math.round(v * 100) / 100);
    if (!seuils.length) seuils = [arrondi((bas + haut) / 2, pas)];
  }
  const n = seuils.length;
  const couleurs = couleursEnregistrees?.length === n + 1 ? couleursEnregistrees : couleursParDefaut(n + 1, def.inverse);
  const classe = (v) => { let k = 0; while (k < n && v >= seuils[k]) k++; return k; };
  return { mode, bas, haut, seuils, couleurs, couleur: (v) => couleurs[classe(v)] };
}
