// Échelles et recherches pour les graphiques. Module pur : testable sans navigateur.

// Nombre « rond » proche de `x` (1, 2, 5 × 10^n) : par excès si `arrondi` est faux, au plus proche sinon.
function nombreRond(x, arrondi) {
  const exposant = Math.floor(Math.log10(x));
  const fraction = x / 10 ** exposant;
  let rond;
  if (arrondi) rond = fraction < 1.5 ? 1 : fraction < 3 ? 2 : fraction < 7 ? 5 : 10;
  else rond = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10;
  return rond * 10 ** exposant;
}

// Bornes et graduations « rondes » englobant [min, max] avec environ `cible` graduations.
export function echelle(min, max, cible = 5) {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return { min: 0, max: 1, pas: 0.2, graduations: [0, 0.2, 0.4, 0.6, 0.8, 1] };
  if (min === max) { min -= 1; max += 1; }
  const pas = nombreRond((max - min) / Math.max(1, cible - 1), true);
  // Les pas ronds (0,1 ; 0,05…) ne sont pas représentables exactement : on arrondit au nombre de décimales du pas, sans quoi
  // 1,2 s'affiche « 1.2000000000000002 ».
  const decimales = Math.max(0, -Math.floor(Math.log10(pas) + 1e-9));
  const net = (v) => Number(v.toFixed(decimales));
  const bas = net(Math.floor(min / pas + 1e-9) * pas), haut = net(Math.ceil(max / pas - 1e-9) * pas);
  const graduations = [];
  for (let i = 0; bas + i * pas <= haut + pas / 2; i++) graduations.push(net(bas + i * pas));
  return { min: bas, max: haut, pas, decimales, graduations };
}

// Minimum et maximum des valeurs numériques d'une colonne (les null sont ignorés) ; null si aucune.
export function etendue(colonne) {
  let min = Infinity, max = -Infinity;
  for (const v of colonne) {
    if (typeof v !== 'number' || !Number.isFinite(v)) continue;
    if (v < min) min = v;
    if (v > max) max = v;
  }
  return min === Infinity ? null : { min, max };
}

// Indice du élément de `croissants` (tableau trié) le plus proche de `valeur` ; -1 si le tableau est vide.
export function indiceProche(croissants, valeur) {
  const n = croissants.length;
  if (!n) return -1;
  let bas = 0, haut = n - 1;
  while (haut - bas > 1) {
    const milieu = (bas + haut) >> 1;
    if (croissants[milieu] < valeur) bas = milieu; else haut = milieu;
  }
  return Math.abs(croissants[bas] - valeur) <= Math.abs(croissants[haut] - valeur) ? bas : haut;
}

// Graduations de temps (ms) : un pas rond en secondes, minutes ou heures, au plus `cible` repères sur l'étendue.
export function graduationsTemps(debut, fin, cible = 6) {
  const pas = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400].map((s) => s * 1000)
    .find((p) => (fin - debut) / p <= cible) ?? 14400_000;
  const premiere = Math.ceil(debut / pas) * pas;
  const marques = [];
  for (let t = premiere; t <= fin; t += pas) marques.push(t);
  return { pas, marques };
}
