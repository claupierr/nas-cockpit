// Tests de web/js/coloration.js : quantiles, paliers lisibles, couleurs par défaut, coloration d'un vol.
import assert from 'node:assert/strict';
import { COLORATIONS, TEINTES_PALIERS, arrondi, coloration, couleursParDefaut, definition, pasLisible, quantile } from '../../web/js/donnees/coloration.js';
import { jet } from '../../web/js/donnees/palette.js';

const DEF = { cle: 'x' };
const suite = (n) => Array.from({ length: n }, (_, i) => i);      // 0 … n−1

Deno.test('quantile : ignore null et NaN, bornes du tableau', () => {
  assert.equal(quantile([5, null, 1, NaN, 3], 0), 1);
  assert.equal(quantile([5, null, 1, NaN, 3], 1), 5);
  assert.equal(quantile(suite(100), 0.02), 2);
  assert.equal(quantile(suite(100), 0.98), 98);
  assert.equal(quantile([], 0.5), null);
  assert.equal(quantile([null, null], 0.5), null);
});

Deno.test('pasLisible : 1, 2, 2,5, 5 × 10^n', () => {
  assert.equal(pasLisible(100), 20);
  assert.equal(pasLisible(1000), 200);
  assert.equal(pasLisible(40), 10);
  assert.equal(pasLisible(2), 0.5);
  assert.equal(pasLisible(0), 1);                       // étendue nulle : pas de division par zéro
  assert.equal(arrondi(47, 25), 50);
});

Deno.test('couleursParDefaut : du bleu au rouge, sens inversé possible', () => {
  const huit = couleursParDefaut(8);
  assert.deepEqual(huit, TEINTES_PALIERS.map(([c]) => c));
  assert.equal(couleursParDefaut(1).length, 1);
  assert.equal(couleursParDefaut(2)[0], '#0070C0');
  assert.equal(couleursParDefaut(2)[1], '#C00000');
  assert.deepEqual(couleursParDefaut(3, true), [...couleursParDefaut(3)].reverse());
  for (const n of [2, 5, 13]) assert.equal(couleursParDefaut(n).length, n);
});

Deno.test('coloration continue : bornes aux quantiles 2 % et 98 %, couleur par jet', () => {
  const valeurs = [...suite(100), 100000];              // une mesure aberrante n'écrase pas l'échelle
  const c = coloration(valeurs, DEF, 'continu');
  assert.equal(c.mode, 'continu');
  assert.ok(c.haut < 1000, `haut = ${c.haut}`);
  assert.equal(c.couleur(c.bas), jet(0));
  assert.equal(c.couleur(c.haut), jet(1));
  assert.equal(c.couleur(1e9), jet(1));                 // au-delà : borné
  assert.equal(c.couleur(-1e9), jet(0));
});

Deno.test('coloration continue : valeurs toutes égales, ou aucune', () => {
  const c = coloration([7, 7, 7], DEF, 'continu');
  assert.match(c.couleur(7), /^#[0-9a-f]{6}$/);
  assert.equal(coloration([null, null], DEF, 'continu'), null);
  assert.equal(coloration([], DEF, 'paliers'), null);
});

Deno.test('coloration par paliers : seuils enregistrés, classement, bornes incluses en bas', () => {
  const c = coloration(suite(100), DEF, 'paliers', [10, 50], ['#111111', '#222222', '#333333']);
  assert.deepEqual(c.seuils, [10, 50]);
  assert.equal(c.couleur(9.99), '#111111');
  assert.equal(c.couleur(10), '#222222');               // le seuil appartient au palier du dessus
  assert.equal(c.couleur(49), '#222222');
  assert.equal(c.couleur(50), '#333333');
  assert.equal(c.couleur(1e6), '#333333');
});

Deno.test('coloration par paliers : les couleurs enregistrées ne valent que pour le même nombre de paliers', () => {
  const trois = ['#111111', '#222222', '#333333'];
  assert.deepEqual(coloration(suite(100), DEF, 'paliers', [10, 50], trois).couleurs, trois);
  const autres = coloration(suite(100), DEF, 'paliers', [10, 50, 80], trois).couleurs;      // 4 paliers : on oublie les trois couleurs
  assert.equal(autres.length, 4);
  assert.deepEqual(autres, couleursParDefaut(4));
});

Deno.test('coloration par paliers : seuils par défaut propres à la grandeur, sinon calculés sur l\'étendue', () => {
  const g = coloration([0.98, 1, 1.02, 1.3], definition('g'), 'paliers');
  assert.deepEqual(g.seuils, definition('g').paliersDefaut);
  const auto = coloration(suite(1000), DEF, 'paliers');
  assert.ok(auto.seuils.length >= 3 && auto.seuils.length <= 8, auto.seuils.join());
  assert.ok(auto.seuils.every((v, i) => i === 0 || v > auto.seuils[i - 1]));
  assert.equal(auto.couleurs.length, auto.seuils.length + 1);
  const plat = coloration([5, 5, 5], DEF, 'paliers');
  assert.equal(plat.seuils.length, 1);                  // étendue nulle : un seul seuil, au milieu
});

Deno.test('COLORATIONS : « aucune » en tête, clés uniques, chaque variable a un picto, un libellé et une écriture', () => {
  assert.equal(COLORATIONS[0].cle, 'aucune');
  assert.equal(new Set(COLORATIONS.map((c) => c.cle)).size, COLORATIONS.length);
  for (const c of COLORATIONS.slice(1)) {
    assert.ok(c.picto && c.libelle && c.unite && c.couleur, c.cle);
    assert.equal(typeof c.echelle(1), 'string');
    assert.ok(c.echelle(1).includes(c.unite), `${c.cle} : ${c.echelle(1)}`);
    for (const k of c.paliersDefaut ?? []) assert.equal(typeof k, 'number');
    if (c.paliersDefaut) assert.deepEqual([...c.paliersDefaut].sort((a, b) => a - b), c.paliersDefaut);
  }
  assert.equal(definition('aucune'), null);
  assert.equal(definition('inconnue'), null);
});
