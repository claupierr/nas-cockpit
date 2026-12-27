// Tests de web/js/polyline.js : décodage du format Google (1e-5 degré), morceaux séparés par une espace.
import assert from 'node:assert/strict';
import { decoder } from '../../web/js/donnees/polyline.js';

Deno.test('exemple de référence du format (documentation Google)', () => {
  const [trace] = decoder('_p~iF~ps|U_ulLnnqC_mqNvxq`@');
  assert.deepEqual(trace, [[-120.2, 38.5], [-120.95, 40.7], [-126.453, 43.252]]);   // [longitude, latitude]
});

Deno.test('plusieurs morceaux séparés par une espace', () => {
  const morceaux = decoder('_p~iF~ps|U _p~iF~ps|U_ulLnnqC');
  assert.equal(morceaux.length, 2);
  assert.equal(morceaux[0].length, 1);
  assert.equal(morceaux[1].length, 2);
});

Deno.test('chaîne vide : un morceau vide', () => {
  assert.deepEqual(decoder(''), [[]]);
});
