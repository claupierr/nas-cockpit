// Tests de web/js/echelle.js : graduations rondes, étendue, recherche d'indice, repères de temps.
import assert from 'node:assert/strict';
import { echelle, etendue, graduationsTemps, indiceProche } from '../../web/js/donnees/echelle.js';

Deno.test('echelle : bornes rondes englobant les données', () => {
  const e = echelle(0, 1234, 5);
  assert.equal(e.min, 0);
  assert.ok(e.max >= 1234);
  assert.equal(e.graduations[0], e.min);
  assert.equal(e.graduations.at(-1), e.max);
  for (let i = 1; i < e.graduations.length; i++) assert.ok(Math.abs(e.graduations[i] - e.graduations[i - 1] - e.pas) < 1e-9);
  assert.ok(e.graduations.length >= 3 && e.graduations.length <= 8);
});

Deno.test('echelle : pas décimaux sans bruit flottant (« 1.2000000000000002 »)', () => {
  for (const [min, max] of [[0, 1.2], [0, 0.5], [-0.3, 0.9], [0.02, 0.11]]) {
    for (const g of echelle(min, max, 6).graduations) assert.equal(String(g), String(Number(g.toFixed(4))), `${min}..${max} : ${g}`);
  }
});

Deno.test('echelle : cas limites', () => {
  const plat = echelle(5, 5);
  assert.ok(plat.min < 5 && plat.max > 5);                  // plage nulle : élargie
  const negatif = echelle(-500, -100);
  assert.ok(negatif.min <= -500 && negatif.max >= -100);
  const illisible = echelle(NaN, 3);
  assert.deepEqual(illisible.graduations, [0, 0.2, 0.4, 0.6, 0.8, 1]);
});

Deno.test('etendue : ignore null, NaN et non-nombres', () => {
  assert.deepEqual(etendue([3, null, -2, NaN, 'x', 8, undefined]), { min: -2, max: 8 });
  assert.equal(etendue([null, NaN]), null);
  assert.equal(etendue([]), null);
});

Deno.test('indiceProche : voisin le plus proche, bords et tableau vide', () => {
  const t = [0, 10, 20, 30];
  assert.equal(indiceProche(t, -5), 0);
  assert.equal(indiceProche(t, 4), 0);
  assert.equal(indiceProche(t, 6), 1);
  assert.equal(indiceProche(t, 29), 3);
  assert.equal(indiceProche(t, 99), 3);
  assert.equal(indiceProche([7], 100), 0);
  assert.equal(indiceProche([], 1), -1);
});

Deno.test('graduationsTemps : pas rond, repères alignés et en nombre raisonnable', () => {
  const { pas, marques } = graduationsTemps(0, 600_000, 6);
  assert.ok(marques.length >= 2 && marques.length <= 7);
  for (const m of marques) assert.equal(m % pas, 0);
  const long = graduationsTemps(0, 20 * 3600_000, 6);        // au-delà du plus grand pas : on s'en tient à 4 h
  assert.equal(long.pas, 4 * 3600_000);
  const decale = graduationsTemps(1_234, 61_234, 6);
  assert.ok(decale.marques.every((m) => m >= 1_234 && m <= 61_234));
});
