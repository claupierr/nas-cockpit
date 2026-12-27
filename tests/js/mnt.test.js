// MNT en tuiles terrarium (mnt.js) : décodage, position dans une tuile, interpolation, plan d'échantillonnage borné.
import assert from 'node:assert/strict';
import { altitudeDansTuile, coinTuile, decoderTerrarium, echantillonner, encoderTerrarium, MAX_TUILES, planEchantillonnage, positionTuile,
  reliefEssai, ZOOM_MIN, zoomSelonHauteur } from '../../web/js/donnees/mnt.js';

const proche = (a, b, tolerance = 1e-6) => assert.ok(Math.abs(a - b) <= tolerance, `${a} ≠ ${b}`);

// Tuile uniforme ou décrite par une fonction des pixels.
function tuile(taille, altitude) {
  const donnees = new Uint8ClampedArray(taille * taille * 4);
  for (let y = 0; y < taille; y++) for (let x = 0; x < taille; x++) {
    donnees.set([...encoderTerrarium(typeof altitude === 'function' ? altitude(x, y) : altitude), 255], (y * taille + x) * 4);
  }
  return { largeur: taille, hauteur: taille, donnees };
}

Deno.test('terrarium : décodage et encodage réciproques (au 1/256 m)', () => {
  assert.equal(decoderTerrarium(128, 0, 0), 0);
  assert.equal(decoderTerrarium(0, 0, 0), -32768);
  for (const h of [-420.5, 0, 0.25, 152.4, 4808.73, 8848]) proche(decoderTerrarium(...encoderTerrarium(h)), h, 1 / 256);
});

Deno.test('position dans une tuile : Lyon au zoom 12, coin d\'une tuile', () => {
  const t = positionTuile(4.94, 45.73, 12);
  assert.deepEqual([t.z, t.x, t.y], [12, 2104, 1461]);
  assert.ok(t.u >= 0 && t.u < 1 && t.v >= 0 && t.v < 1);
  const [lng, lat] = coinTuile(12, t.x, t.y);
  const c = positionTuile(lng + 1e-9, lat - 1e-9, 12);
  assert.deepEqual([c.x, c.y], [t.x, t.y]);
  proche(c.u, 0, 1e-6);
  proche(c.v, 0, 1e-6);
  assert.deepEqual([positionTuile(0, 0, 0).x, positionTuile(179.9999, -85, 1).x], [0, 1]);
});

Deno.test('interpolation bilinéaire entre les centres des pixels', () => {
  const pente = tuile(4, (x) => x * 100);          // 0, 100, 200, 300 m de gauche à droite
  proche(altitudeDansTuile(pente, 0.125, 0.5), 0);   // centre du premier pixel
  proche(altitudeDansTuile(pente, 0.25, 0.5), 50);   // entre les deux premiers
  proche(altitudeDansTuile(pente, 0, 0.5), 0);       // bord : pas d'extrapolation
  proche(altitudeDansTuile(pente, 0.999, 0.5), 300);
});

Deno.test('zoom selon la hauteur au-dessus du sol', () => {
  assert.deepEqual([0, 299, 300, 1499, 1500, 12000, null].map(zoomSelonHauteur), [12, 12, 10, 10, 8, 8, 12]);
});

Deno.test('plan d\'échantillonnage : zoom borné par la source, nombre de tuiles borné', () => {
  const points = [[4.94, 45.73], null, [4.95, 45.74]];
  const plan = planEchantillonnage(points, [10, null, 5000], 9);
  assert.equal(plan.positions[1], null);
  assert.deepEqual(plan.positions.filter(Boolean).map((t) => t.z), [9, 8]);
  // 1 000 points sur 20° de longitude, hauteur inconnue (vol FsHub) : le zoom baisse jusqu'à tenir dans MAX_TUILES
  const long = Array.from({ length: 1000 }, (_, i) => [-10 + i * 0.02, 45]);
  const grand = planEchantillonnage(long, null, 12);
  assert.ok(grand.tuiles.length <= MAX_TUILES, `${grand.tuiles.length} tuiles`);
  assert.ok(grand.positions[0].z >= ZOOM_MIN && grand.positions[0].z < 12);
});

Deno.test('échantillonnage : une lecture par tuile, tuile absente = valeur absente', async () => {
  const lues = [];
  const lire = (z, x, y) => { lues.push(`${z}/${x}/${y}`); return x % 2 ? null : tuile(8, 250); };
  const points = [[4.94, 45.73], [4.9401, 45.7301], [5.2, 45.6], null];
  const mnt = await echantillonner(points, [0, 0, 0, null], 12, lire);
  assert.equal(new Set(lues).size, lues.length);
  assert.equal(mnt[3], null);
  for (const [i, v] of mnt.entries()) if (i < 3) assert.ok(v === null || Math.abs(v - 250) < 1e-6);
  assert.ok(mnt.slice(0, 3).some((v) => v === 250));
});

Deno.test('relief d\'essai : positif, borné', () => {
  for (let i = 0; i < 200; i++) {
    const h = reliefEssai(-180 + i * 1.8, -80 + i * 0.8);
    assert.ok(h >= 0 && h <= 800);
  }
});
