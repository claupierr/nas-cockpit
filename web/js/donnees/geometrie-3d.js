// Géométrie de la vue 3D d'un vol : tampons de sommets pour la trace (ruban en largeur d'écran, une couleur par segment) et ses rideaux
// (couleur unie, dessinée par le shader). Module pur, testé par Deno ; dessin : rendu/couche-3d.js.
//
// Coordonnées Web Mercator de MapLibre ([0, 1] sur le monde) exprimées par rapport à une origine (centre du vol), en double précision
// ici : les tampons en 32 bits gardent ainsi le centimètre (un monde entier en 32 bits ne garderait que quelques mètres). L'altitude
// est en unités Mercator (mètres × échelle au point) ; l'exagération est appliquée par le shader.

const CIRCONFERENCE_TERRE = 2 * Math.PI * 6371008.8;      // m, celle de MapLibre (MercatorCoordinate)

export const mercatorX = (lng) => (lng + 180) / 360;
export const mercatorY = (lat) => (180 - (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))) / 360;
export const unitesParMetre = (lat) => 1 / (CIRCONFERENCE_TERRE * Math.cos((lat * Math.PI) / 180));

export const FLOTTANTS_LIGNE = 8;       // par sommet : position (3), autre bout (3), coin : côté ±1, bout −1 (début) / +1 (fin)
export const FLOTTANTS_RIDEAU = 3;      // par sommet : position (3)
export const SOMMETS_PAR_SEGMENT = 6;   // deux triangles

// « #rrggbb » → [r, g, b] dans [0, 1].
export function rvb(couleur) {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(couleur ?? '');
  if (!m) throw new Error(`Couleur illisible pour la vue 3D : ${couleur}`);
  return [m[1], m[2], m[3]].map((h) => parseInt(h, 16) / 255);
}

// Points du vol en Mercator relatif : Float64Array de n × 3 (x, y, z ; NaN pour un point sans position ou sans altitude affichée).
export function pointsMercator(lng, lat, haut, origine) {
  const points = new Float64Array(lng.length * 3).fill(NaN);
  for (let i = 0; i < lng.length; i++) {
    if (lng[i] === null || lat[i] === null || haut[i] === null || haut[i] === undefined) continue;
    points[3 * i] = mercatorX(lng[i]) - origine[0];
    points[3 * i + 1] = mercatorY(lat[i]) - origine[1];
    points[3 * i + 2] = haut[i] * unitesParMetre(lat[i]);
  }
  return points;
}

export const origineDe = (emprise) => [mercatorX((emprise[0] + emprise[2]) / 2), mercatorY((emprise[1] + emprise[3]) / 2)];

const valide = (points, i) => !Number.isNaN(points[3 * i]) && !Number.isNaN(points[3 * i + 2]);

// Segments retenus : ceux dont les deux bouts ont une position et une altitude affichée. segments : [{ a, b, couleur }] (indices de la série).
export const segmentsValides = (segments, points) => segments.filter((s) => valide(points, s.a) && valide(points, s.b));

// Ruban de la trace : six sommets par segment (deux triangles), élargis à l'écran par le shader.
export function tamponLigne(segments, points) {
  const t = new Float32Array(segments.length * SOMMETS_PAR_SEGMENT * FLOTTANTS_LIGNE);
  const coins = [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]];     // [côté, bout] : A0 A1 B1, A0 B1 B0
  let k = 0;
  for (const { a, b } of segments) {
    for (const [cote, bout] of coins) {
      const [ici, autre] = bout < 0 ? [a, b] : [b, a];
      t.set([points[3 * ici], points[3 * ici + 1], points[3 * ici + 2], points[3 * autre], points[3 * autre + 1], points[3 * autre + 2], cote, bout], k);
      k += FLOTTANTS_LIGNE;
    }
  }
  return t;
}

// Couleur de chaque sommet du ruban (trois flottants), dans l'ordre de tamponLigne : seul ce tampon change quand la coloration change.
export function tamponCouleurs(segments) {
  const t = new Float32Array(segments.length * SOMMETS_PAR_SEGMENT * 3);
  segments.forEach((s, j) => {
    const c = rvb(s.couleur);
    for (let n = 0; n < SOMMETS_PAR_SEGMENT; n++) t.set(c, (j * SOMMETS_PAR_SEGMENT + n) * 3);
  });
  return t;
}

// Rideaux : un quadrilatère vertical par segment, de la trace (haut) au bas (sous le relief). bas : mètres par point.
export function tamponRideau(segments, points, lat, bas) {
  const t = new Float32Array(segments.length * SOMMETS_PAR_SEGMENT * FLOTTANTS_RIDEAU);
  const pied = (i) => [points[3 * i], points[3 * i + 1], bas[i] * unitesParMetre(lat[i])];
  const tete = (i) => [points[3 * i], points[3 * i + 1], points[3 * i + 2]];
  let k = 0;
  for (const { a, b } of segments) {
    for (const sommet of [tete(a), tete(b), pied(b), tete(a), pied(b), pied(a)]) {
      t.set(sommet, k);
      k += FLOTTANTS_RIDEAU;
    }
  }
  return t;
}
