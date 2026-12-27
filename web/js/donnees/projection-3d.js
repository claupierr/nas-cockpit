// Projection à l'écran des points 3D d'un vol, par la même matrice que le shader (rendu/couche-3d.js) : survol, clic et portion visible en
// 3D (les couches personnalisées échappent à queryRenderedFeatures). Module pur, testé par Deno. Matrices 4 × 4 en colonnes (comme WebGL).
//
// points : Float64Array n × 3 (x, y, z Mercator relatifs à l'origine, NaN si absent, voir geometrie-3d.js) ; k : exagération.

// Matrice principale de MapLibre × translation de l'origine : celle que reçoit le shader.
export function matriceModele(principale, origine) {
  const m = Float64Array.from(principale);
  for (let r = 0; r < 4; r++) m[12 + r] = principale[r] * origine[0] + principale[4 + r] * origine[1] + principale[12 + r];
  return m;
}

// Point → [x, y] en pixels CSS (origine en haut à gauche), ou null s'il est derrière la caméra.
export function projeter(m, x, y, z, largeur, hauteur) {
  const w = m[3] * x + m[7] * y + m[11] * z + m[15];
  if (!(w > 0)) return null;
  const cx = (m[0] * x + m[4] * y + m[8] * z + m[12]) / w, cy = (m[1] * x + m[5] * y + m[9] * z + m[13]) / w;
  return [((cx + 1) / 2) * largeur, ((1 - cy) / 2) * hauteur];
}

export function projeterTous(points, m, k, largeur, hauteur) {
  const n = points.length / 3, ecran = new Array(n).fill(null);
  for (let i = 0; i < n; i++) {
    if (Number.isNaN(points[3 * i]) || Number.isNaN(points[3 * i + 2])) continue;
    ecran[i] = projeter(m, points[3 * i], points[3 * i + 1], points[3 * i + 2] * k, largeur, hauteur);
  }
  return ecran;
}

function distanceSegment(p, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy;
  const t = l2 ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2)) : 0;
  return [Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy)), t];
}

// Indice du point de la trace le plus proche de `cible` (pixels), à `rayon` près, mesuré sur les segments entre points consécutifs ; le bout
// le plus proche du segment retenu. null si rien n'est assez près.
export function indiceProche(ecran, cible, rayon) {
  let meilleur = null, distance = rayon;
  let precedent = null;
  for (let i = 0; i < ecran.length; i++) {
    if (!ecran[i]) continue;
    const [d, t] = precedent === null ? [Math.hypot(cible[0] - ecran[i][0], cible[1] - ecran[i][1]), 1] : distanceSegment(cible, ecran[precedent], ecran[i]);
    if (d <= distance) { distance = d; meilleur = t < 0.5 && precedent !== null ? precedent : i; }
    precedent = i;
  }
  return meilleur;
}

// Premier et dernier indice dont le point tombe dans l'écran ; null si aucun.
export function portionDansEcran(ecran, largeur, hauteur) {
  let a = -1, b = -1;
  ecran.forEach((p, i) => {
    if (!p || p[0] < 0 || p[0] > largeur || p[1] < 0 || p[1] > hauteur) return;
    if (a < 0) a = i;
    b = i;
  });
  return a < 0 ? null : [a, b];
}
