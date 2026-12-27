// Géométrie de la vue d'une carte (rotation comprise) : emprise englobante et quadrilatère réellement visible. Repris de tracker (geo.js).
export const coupe = (e, v) => e[0] <= v[2] && e[2] >= v[0] && e[1] <= v[3] && e[3] >= v[1];

// Vue : quadrilatère des quatre coins de l'écran en [lng, lat], et son emprise englobante.
// En globe, les coins de l'écran tombent souvent hors de la Terre : la vue est alors une emprise englobante (premier tri) et un essai point
// par point (`voit`).
export function vueCarte(carte) {
  if (carte.getProjection?.()?.type === 'globe') return vueGlobe(carte);
  const toile = carte.getCanvas();
  const l = toile.clientWidth, h = toile.clientHeight;
  const quad = [[0, 0], [l, 0], [l, h], [0, h]].map((p) => carte.unproject(p).toArray());
  const lngs = quad.map((p) => p[0]), lats = quad.map((p) => p[1]);
  return { quad, emprise: [Math.min(...lngs), Math.min(...lats), Math.max(...lngs), Math.max(...lats)] };
}

// Un point est vu sur le globe s'il tombe dans l'écran et sur la face visible : projeté puis relu, il revient sur lui-même (un point de la
// face cachée se relit sur la face visible, loin de lui). Tolérance : 0,01° (≈ 1 km).
// L'emprise englobante (premier tri, rapide) est calculée ici : celle de MapLibre (getBounds) ne couvre pas toujours toute la face visible
// en globe. Grille de 17 × 17 points de l'écran relus sur le globe (un point hors de la Terre se relit sur l'horizon), une maille de marge,
// toutes les longitudes quand un pôle est visible ou que la vue passe l'antiméridien.
const TOLERANCE_GLOBE = 0.01;
const MAILLES = 16;
function vueGlobe(carte) {
  const toile = carte.getCanvas();
  const l = toile.clientWidth, h = toile.clientHeight;
  const voit = (p) => {
    const q = carte.project(p);
    if (!(q.x >= 0 && q.x <= l && q.y >= 0 && q.y <= h)) return false;
    const r = carte.unproject(q);
    return Math.abs(((r.lng - p[0] + 540) % 360) - 180) < TOLERANCE_GLOBE && Math.abs(r.lat - p[1]) < TOLERANCE_GLOBE;
  };
  const lngs = [], lats = [];
  for (let i = 0; i <= MAILLES; i++) {
    for (let j = 0; j <= MAILLES; j++) {
      const r = carte.unproject([l * i / MAILLES, h * j / MAILLES]);
      lngs.push(r.lng);
      lats.push(r.lat);
    }
  }
  const marge = Math.max(0.5, (360 / (512 * 2 ** carte.getZoom())) * Math.max(l, h) / MAILLES);
  let o = Math.min(...lngs) - marge, e = Math.max(...lngs) + marge;
  let s = Math.max(-90, Math.min(...lats) - marge), n = Math.min(90, Math.max(...lats) + marge);
  if (voit([0, 89.9])) n = 90;
  if (voit([0, -89.9])) s = -90;
  if (n === 90 || s === -90 || o < -180 || e > 180 || e - o > 180) { o = -180; e = 180; }
  return { quad: null, emprise: [o, s, e, n], voit };
}

// Le point [lng, lat] est-il dans la vue ?
export const voit = (vue, p) => (vue.voit ? vue.voit(p) : pointDans(p, vue.quad));

const aire = (poly) => poly.reduce((s, p, i) => {
  const q = poly[(i + 1) % poly.length];
  return s + p[0] * q[1] - q[0] * p[1];
}, 0);

// Le segment touche-t-il le polygone convexe ? (découpage de Cyrus-Beck)
function segmentCoupe(x0, y0, x1, y1, poly) {
  const sens = aire(poly) > 0 ? 1 : -1;
  let t0 = 0, t1 = 1;
  const dx = x1 - x0, dy = y1 - y0;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i], b = poly[(i + 1) % poly.length];
    const nx = -(b[1] - a[1]) * sens, ny = (b[0] - a[0]) * sens; // normale intérieure
    const num = nx * (x0 - a[0]) + ny * (y0 - a[1]);
    const den = nx * dx + ny * dy;
    if (den === 0) {
      if (num < 0) return false;
    } else {
      const t = -num / den;
      if (den > 0) t0 = Math.max(t0, t); else t1 = Math.min(t1, t);
      if (t0 > t1) return false;
    }
  }
  return true;
}

export const pointDans = (p, poly) => segmentCoupe(p[0], p[1], p[0], p[1], poly);

// Une trace (morceaux de [lng, lat]) touche-t-elle la vue ?
export function traverse(morceaux, vue) {
  if (vue.voit) return morceaux.some((points) => points.some(vue.voit));     // globe : un point vu suffit (traces denses)
  for (const points of morceaux) {
    if (points.length === 1 && pointDans(points[0], vue.quad)) return true;
    for (let i = 1; i < points.length; i++) {
      if (segmentCoupe(points[i - 1][0], points[i - 1][1], points[i][0], points[i][1], vue.quad)) return true;
    }
  }
  return false;
}

export const contient = (vue, e) => [[e[0], e[1]], [e[2], e[1]], [e[2], e[3]], [e[0], e[3]]]
  .every((p) => voit(vue, p));

// Un vol est dans la vue si une partie de sa trace y passe. Sans emprise (pas de trace), il reste listé : rien ne permet de l'écarter.
export function volDansVue(emprise, morceaux, vue) {
  if (!emprise) return true;
  if (!coupe(emprise, vue.emprise)) return false;
  if (contient(vue, emprise)) return true;
  return morceaux ? traverse(morceaux, vue) : true;
}
