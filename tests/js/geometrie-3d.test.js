// Géométrie de la vue 3D (geometrie-3d.js) : Mercator de MapLibre, ruban de la trace, couleurs, rideaux.
import assert from 'node:assert/strict';
import { FLOTTANTS_LIGNE, FLOTTANTS_RIDEAU, mercatorX, mercatorY, origineDe, pointsMercator, rvb, segmentsValides, SOMMETS_PAR_SEGMENT,
  tamponCouleurs, tamponLigne, tamponRideau, unitesParMetre } from '../../web/js/donnees/geometrie-3d.js';

const proche = (a, b, tolerance = 1e-12) => assert.ok(Math.abs(a - b) <= tolerance, `${a} ≠ ${b}`);

Deno.test('Mercator de MapLibre : bornes, équateur, échelle', () => {
  proche(mercatorX(-180), 0);
  proche(mercatorX(0), 0.5);
  proche(mercatorY(0), 0.5);
  assert.ok(mercatorY(45) < 0.5 && mercatorY(-45) > 0.5);
  proche(unitesParMetre(0), 1 / (2 * Math.PI * 6371008.8));
  proche(unitesParMetre(60), 2 * unitesParMetre(0), 1e-15);
});

const lng = [4.9, 4.91, null, 4.93], lat = [45.7, 45.71, 45.72, 45.73], haut = [200, 1000, 500, null];
const origine = origineDe([4.9, 45.7, 4.93, 45.73]);
const points = pointsMercator(lng, lat, haut, origine);

Deno.test('points relatifs à l\'origine, NaN si position ou altitude absente', () => {
  proche(points[0], mercatorX(4.9) - origine[0]);
  proche(points[4], mercatorY(45.71) - origine[1]);
  proche(points[5], 1000 * unitesParMetre(45.71));
  assert.ok(Number.isNaN(points[6]) && Number.isNaN(points[9]));
  assert.ok(Math.abs(points[0]) < 1e-4, 'proche de l\'origine : précision gardée en 32 bits');
});

const segments = [{ a: 0, b: 1, couleur: '#ff8000' }, { a: 1, b: 3, couleur: '#00ff00' }, { a: 1, b: 2, couleur: '#0000ff' }];

Deno.test('segments sans altitude ou sans position écartés', () => {
  assert.deepEqual(segmentsValides(segments, points).map((s) => s.a + '-' + s.b), ['0-1']);
});

Deno.test('ruban : six sommets par segment, chaque bout et l\'autre, coins ±1', () => {
  const t = tamponLigne(segmentsValides(segments, points), points);
  assert.equal(t.length, SOMMETS_PAR_SEGMENT * FLOTTANTS_LIGNE);
  const sommets = Array.from({ length: 6 }, (_, n) => Array.from(t.slice(n * FLOTTANTS_LIGNE, (n + 1) * FLOTTANTS_LIGNE)));
  assert.deepEqual(sommets.map((s) => [s[6], s[7]]), [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]);
  const debut = sommets[0], fin = sommets[2];
  proche(debut[0], Math.fround(points[0]));
  proche(debut[3], Math.fround(points[3]));          // autre bout du début = la fin
  proche(fin[0], Math.fround(points[3]));
  proche(fin[3], Math.fround(points[0]));
});

Deno.test('couleurs : une par sommet, dans l\'ordre du ruban ; couleur illisible refusée', () => {
  assert.deepEqual(rvb('#FF8000'), [1, 128 / 255, 0]);
  const c = tamponCouleurs([segments[0], segments[2]]);
  assert.equal(c.length, 2 * SOMMETS_PAR_SEGMENT * 3);
  assert.deepEqual(Array.from(c.slice(15, 18)), Array.from(Float32Array.from([1, 128 / 255, 0])));
  assert.deepEqual(Array.from(c.slice(18, 21)), [0, 0, 1]);
  assert.throws(() => rvb('rouge'), /illisible/);
});

Deno.test('rideau : du haut de la trace au bas, en unités Mercator', () => {
  const bas = [-20, 100, 0, 0];
  const t = tamponRideau(segmentsValides(segments, points), points, lat, bas);
  assert.equal(t.length, SOMMETS_PAR_SEGMENT * FLOTTANTS_RIDEAU);
  const z = [2, 5, 8, 11, 14, 17].map((k) => t[k]);
  proche(z[0], Math.fround(points[2]));                              // tête du début
  proche(z[2], Math.fround(100 * unitesParMetre(45.71)));             // pied de la fin
  proche(z[5], Math.fround(-20 * unitesParMetre(45.7)));              // pied du début
});
