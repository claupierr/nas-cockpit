// Projection à l'écran des points 3D (projection-3d.js) : matrice avec origine, point derrière la caméra, plus proche, portion visible.
import assert from 'node:assert/strict';
import { indiceProche, matriceModele, portionDansEcran, projeter, projeterTous } from '../../web/js/donnees/projection-3d.js';

// Matrice d'échelle simple (colonnes) : x, y du monde → clip ; w = 1 + z (z < −1 : derrière la caméra).
const M = [2, 0, 0, 0, 0, -2, 0, 0, 0, 0, 0, 1, -1, 1, 0, 1];

Deno.test('projection : centre, coins, point derrière la caméra', () => {
  assert.deepEqual(projeter(M, 0.5, 0.5, 0, 800, 600), [400, 300]);
  assert.deepEqual(projeter(M, 0, 0, 0, 800, 600), [0, 0]);
  assert.deepEqual(projeter(M, 1, 1, 0, 800, 600), [800, 600]);
  assert.equal(projeter(M, 0.5, 0.5, -2, 800, 600), null);
});

Deno.test('matrice avec origine = matrice × translation', () => {
  const m = matriceModele(M, [0.25, 0.5]);
  assert.deepEqual(projeter(m, 0.25, 0, 0, 800, 600), projeter(M, 0.5, 0.5, 0, 800, 600));
});

Deno.test('exagération appliquée à l\'altitude', () => {
  const points = Float64Array.from([0.5, 0.5, 1, NaN, NaN, NaN]);
  const [p, absent] = projeterTous(points, M, 3, 800, 600);
  assert.deepEqual(p, projeter(M, 0.5, 0.5, 3, 800, 600));
  assert.equal(absent, null);
});

Deno.test('point le plus proche : par les segments, à r près, bout le plus proche', () => {
  const ecran = [[0, 0], [100, 0], null, [100, 100]];
  assert.equal(indiceProche(ecran, [20, 3], 6), 0);
  assert.equal(indiceProche(ecran, [80, 3], 6), 1);
  assert.equal(indiceProche(ecran, [103, 70], 6), 3);       // segment 1 → 3 (le point absent est sauté)
  assert.equal(indiceProche(ecran, [50, 20], 6), null);
});

Deno.test('portion dans l\'écran', () => {
  assert.deepEqual(portionDansEcran([[-5, 0], [10, 10], null, [50, 50], [900, 10]], 800, 600), [1, 3]);
  assert.equal(portionDansEcran([null, [-1, -1]], 800, 600), null);
});
