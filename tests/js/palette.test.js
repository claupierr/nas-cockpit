// Tests de web/js/palette.js : dégradé de couleurs.
import assert from 'node:assert/strict';
import { couleurEchelle, jet } from '../../web/js/donnees/palette.js';

const HEX = /^#[0-9a-f]{6}$/;

Deno.test('jet : extrémités bleue et rouge, toujours une couleur valide', () => {
  assert.match(jet(0), HEX);
  const bas = jet(0), haut = jet(1);
  assert.ok(parseInt(bas.slice(5, 7), 16) > parseInt(bas.slice(1, 3), 16), 'bas : plus de bleu que de rouge');
  assert.ok(parseInt(haut.slice(1, 3), 16) > parseInt(haut.slice(5, 7), 16), 'haut : plus de rouge que de bleu');
  for (let t = -0.5; t <= 1.5; t += 0.05) assert.match(jet(t), HEX);
});

Deno.test('jet : hors plage = bornes, illisible = gris', () => {
  assert.equal(jet(-3), jet(0));
  assert.equal(jet(7), jet(1));
  for (const v of [NaN, null, undefined, 'x', Infinity]) assert.equal(jet(v), '#9aa3ad');
});

Deno.test('couleurEchelle', () => {
  assert.equal(couleurEchelle(0, 0, 100), jet(0));
  assert.equal(couleurEchelle(100, 0, 100), jet(1));
  assert.equal(couleurEchelle(50, 0, 100), jet(0.5));
  assert.equal(couleurEchelle(5, 3, 3), jet(0.5));           // plage dégénérée : milieu
  assert.equal(couleurEchelle(null, 0, 1), '#9aa3ad');
});
