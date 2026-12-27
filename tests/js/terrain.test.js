// Altitude du terrain (terrain.js) : altitude moins hauteur sol, valeur absente si une des deux manque.
import assert from 'node:assert/strict';
import { terrain } from '../../web/js/donnees/terrain.js';

Deno.test('altitude moins hauteur sol', () => {
  assert.deepEqual(terrain([2406, 615, 1000], [1791, 4, 0]), [615, 611, 1000]);
});

Deno.test('mesure absente : valeur absente, sans décaler les autres', () => {
  assert.deepEqual(terrain([100, null, 300, 400], [10, 20, undefined, 50]), [90, null, null, 350]);
});

Deno.test('hauteurs absentes (vol importé de FsHub) : tout absent', () => {
  assert.deepEqual(terrain([100, 200], undefined), [null, null]);
});
