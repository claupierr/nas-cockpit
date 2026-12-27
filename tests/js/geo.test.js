// Vols dans la vue de la carte (geo.js) : emprise, trace qui traverse, vue tournée.
import assert from 'node:assert/strict';
const assertEquals = assert.equal;
import { contient, coupe, pointDans, traverse, volDansVue } from '../../web/js/donnees/geo.js';

// vue droite : le carré [0, 0] – [10, 10] ; vue tournée de 45° : losange centré sur (5, 5)
const droite = { quad: [[0, 10], [10, 10], [10, 0], [0, 0]], emprise: [0, 0, 10, 10] };
const losange = { quad: [[5, 10], [10, 5], [5, 0], [0, 5]], emprise: [0, 0, 10, 10] };

Deno.test('emprises qui se coupent ou non', () => {
  assert(coupe([2, 2, 3, 3], [0, 0, 10, 10]));
  assert(coupe([-5, -5, 1, 1], [0, 0, 10, 10]));
  assert(!coupe([11, 0, 12, 1], [0, 0, 10, 10]));
});

Deno.test('point dans la vue, quel que soit le sens des sommets', () => {
  assert(pointDans([5, 5], droite.quad));
  assert(pointDans([5, 5], [...droite.quad].reverse()));
  assert(!pointDans([11, 5], droite.quad));
  assert(!pointDans([1, 1], losange.quad), 'coin de l’emprise, hors du losange');
});

Deno.test('trace qui traverse la vue sans point dedans', () => {
  assert(traverse([[[-5, 5], [15, 5]]], droite));
  assert(!traverse([[[-5, 15], [15, 15]]], droite));
  assert(traverse([[[5, 5]]], droite), 'trace réduite à un point');
});

Deno.test('vue tournée : un vol dans l’emprise mais hors du losange n’est pas visible', () => {
  const emprise = [0.5, 0.5, 1.5, 1.5];
  assert(!contient(losange, emprise));
  assertEquals(volDansVue(emprise, [[[0.5, 0.5], [1.5, 1.5]]], losange), false);
  assertEquals(volDansVue(emprise, [[[0.5, 0.5], [1.5, 1.5]]], droite), true);
});

Deno.test('vol sans trace : toujours listé ; trace pas encore chargée : gardé', () => {
  assertEquals(volDansVue(null, null, droite), true);
  assertEquals(volDansVue([20, 20, 21, 21], null, droite), false);
  assertEquals(volDansVue([9, 9, 12, 12], null, droite), true);
});
