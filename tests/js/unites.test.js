// Conversions d'unités (unites.js) : pieds → mètres, valeurs absentes gardées.
import assert from 'node:assert/strict';
import { colonneEnMetres, M_PAR_PIED, piedsEnMetres } from '../../web/js/donnees/unites.js';

Deno.test('pied international', () => {
  assert.equal(M_PAR_PIED, 0.3048);
  assert.equal(piedsEnMetres(1000), 304.8);
  assert.equal(piedsEnMetres(0), 0);
  assert.equal(piedsEnMetres(-10), -3.048);
});

Deno.test('mesure absente : reste absente, sans décaler la colonne', () => {
  assert.equal(piedsEnMetres(null), null);
  assert.equal(piedsEnMetres(undefined), null);
  assert.deepEqual(colonneEnMetres([100, null, undefined, 10]), [30.48, null, null, 3.048]);
  assert.deepEqual(colonneEnMetres(undefined), []);
});
