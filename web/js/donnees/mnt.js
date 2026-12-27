// Modèle numérique de terrain (MNT) en tuiles « terrarium » : position → tuile, décodage, interpolation, plan d'échantillonnage d'un vol.
// Module pur, testé par Deno : la lecture des tuiles est fournie par l'appelant (rendu/relief.js).

// Zoom des tuiles lues sous un point, selon sa hauteur au-dessus du sol (m) : précis près du sol, grossier en altitude (borne le nombre de
// tuiles d'un long vol). Hauteur inconnue (vol importé de FsHub) : le plus précis, quitte à réduire ensuite (planEchantillonnage).
export const ZOOMS_SELON_HAUTEUR = [[300, 12], [1500, 10], [Infinity, 8]];
export const MAX_TUILES = 80;
export const ZOOM_MIN = 5;

export function zoomSelonHauteur(hauteur) {
  if (hauteur === null || hauteur === undefined) return ZOOMS_SELON_HAUTEUR[0][1];
  return ZOOMS_SELON_HAUTEUR.find(([limite]) => hauteur < limite)[1];
}

// Terrarium : altitude (m) = R × 256 + G + B / 256 − 32 768.
export const decoderTerrarium = (r, g, b) => r * 256 + g + b / 256 - 32768;

export function encoderTerrarium(altitude) {
  const v = Math.max(0, Math.min(65535.996, altitude + 32768));
  const r = Math.floor(v / 256), g = Math.floor(v) % 256, b = Math.floor((v - Math.floor(v)) * 256);
  return [r, g, b];
}

// Position (degrés) → tuile Web Mercator au zoom z : numéro entier (x, y) et position fractionnaire dans la tuile (u, v dans [0, 1[).
export function positionTuile(lng, lat, z) {
  const n = 2 ** z;
  const fx = ((lng + 180) / 360) * n;
  const phi = (Math.max(-85.0511, Math.min(85.0511, lat)) * Math.PI) / 180;
  const fy = ((1 - Math.log(Math.tan(phi) + 1 / Math.cos(phi)) / Math.PI) / 2) * n;
  const x = Math.min(n - 1, Math.max(0, Math.floor(fx))), y = Math.min(n - 1, Math.max(0, Math.floor(fy)));
  return { z, x, y, u: fx - x, v: fy - y };
}

// Coin nord-ouest d'une tuile (degrés) : sert à générer une tuile (relief d'essai).
export function coinTuile(z, x, y) {
  const n = 2 ** z;
  return [(x / n) * 360 - 180, (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) * 180) / Math.PI];
}

// Altitude dans une tuile décodée { largeur, hauteur, donnees (RGBA) } en (u, v), interpolation bilinéaire entre les centres des pixels.
export function altitudeDansTuile(tuile, u, v) {
  const { largeur, hauteur, donnees } = tuile;
  const px = Math.min(largeur - 1, Math.max(0, u * largeur - 0.5)), py = Math.min(hauteur - 1, Math.max(0, v * hauteur - 0.5));
  const x0 = Math.floor(px), y0 = Math.floor(py), x1 = Math.min(largeur - 1, x0 + 1), y1 = Math.min(hauteur - 1, y0 + 1);
  const a = (x, y) => { const k = (y * largeur + x) * 4; return decoderTerrarium(donnees[k], donnees[k + 1], donnees[k + 2]); };
  const dx = px - x0, dy = py - y0;
  return (a(x0, y0) * (1 - dx) + a(x1, y0) * dx) * (1 - dy) + (a(x0, y1) * (1 - dx) + a(x1, y1) * dx) * dy;
}

const cleTuile = (t) => `${t.z}/${t.x}/${t.y}`;

// Plan d'échantillonnage : pour chaque point [lng, lat] (ou null), la tuile à lire, au zoom voulu par sa hauteur et au plus `zoomMax` (celui
// de la source). Si le vol demande plus de `MAX_TUILES` tuiles, tous les zooms baissent d'un cran jusqu'à tenir (jamais sous ZOOM_MIN).
export function planEchantillonnage(points, hauteurs, zoomMax, maxTuiles = MAX_TUILES) {
  const voulus = points.map((p, i) => (p ? Math.min(zoomMax, zoomSelonHauteur(hauteurs?.[i] ?? null)) : null));
  for (let baisse = 0; ; baisse++) {
    const positions = points.map((p, i) => (p ? positionTuile(p[0], p[1], Math.max(ZOOM_MIN, voulus[i] - baisse)) : null));
    const tuiles = new Map();
    positions.forEach((t) => { if (t) tuiles.set(cleTuile(t), { z: t.z, x: t.x, y: t.y }); });
    if (tuiles.size <= maxTuiles || positions.every((t) => !t || t.z === ZOOM_MIN)) return { positions, tuiles: [...tuiles.values()] };
  }
}

// Altitude du MNT (m) sous chaque point ; `lireTuile(z, x, y)` → tuile décodée ou null (absente) : valeur absente pour ses points.
export async function echantillonner(points, hauteurs, zoomMax, lireTuile) {
  const { positions, tuiles } = planEchantillonnage(points, hauteurs, zoomMax);
  const lues = new Map(await Promise.all(tuiles.map(async (t) => [cleTuile(t), await lireTuile(t.z, t.x, t.y)])));
  return positions.map((t) => {
    const tuile = t ? lues.get(cleTuile(t)) : null;
    return tuile ? altitudeDansTuile(tuile, t.u, t.v) : null;
  });
}

// Relief d'essai (tests sans Internet, `?mnt=essai`) : collines de 0 à ≈ 800 m partout, assez hautes pour passer au-dessus du relief du
// simulateur près des aéroports, donc pour éprouver la règle « jamais sous le relief ».
export const reliefEssai = (lng, lat) => Math.max(0, 300 + 250 * (Math.sin(lng * 60) + Math.cos(lat * 60)));

// Tuile décodée du relief d'essai : chaque pixel prend l'altitude de son centre.
export function tuileEssai(z, x, y, taille = 256) {
  const donnees = new Uint8ClampedArray(taille * taille * 4);
  for (let py = 0; py < taille; py++) {
    for (let px = 0; px < taille; px++) {
      const [lng, lat] = coinTuile(z, x + (px + 0.5) / taille, y + (py + 0.5) / taille);
      donnees.set([...encoderTerrarium(reliefEssai(lng, lat)), 255], (py * taille + px) * 4);
    }
  }
  return { largeur: taille, hauteur: taille, donnees };
}
