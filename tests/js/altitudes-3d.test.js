// Altitudes affichées en 3D (altitudes-3d.js) : altitude réelle, plancher sur le relief, jamais sous le relief quelle que soit l'exagération.
import assert from 'node:assert/strict';
import { altitudes3D, MARGE_SOL_M, SOUS_SOL_RIDEAU_M } from '../../web/js/donnees/altitudes-3d.js';
import { piedsEnMetres } from '../../web/js/donnees/unites.js';

const proche = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} ≠ ${b}`);

Deno.test('relief plus bas que celui du simulateur : altitude réelle, rideau jusque sous le relief', () => {
  const { haut, bas, rideau } = altitudes3D([3000], [2000], [200]);
  assert.equal(rideau, true);
  proche(haut[0], piedsEnMetres(3000));
  proche(bas[0], 200 - SOUS_SOL_RIDEAU_M);
});

Deno.test('relief plus haut que celui du simulateur : altitude inchangée en vol, relevée seulement si elle passe sous le relief', () => {
  // croisière à 17 000 ft, sol du simulateur à 10 000 ft, MNT de 100 à 300 m plus haut : la trace reste droite (défaut du 19/12/2026)
  const sol = piedsEnMetres(10000);
  const { haut } = altitudes3D([17000, 17000, 17000], [7000, 7000, 7000], [sol + 100, sol + 300, sol + 200]);
  haut.forEach((h) => proche(h, piedsEnMetres(17000)));
  const { haut: auSol } = altitudes3D([1000], [2], [400]);      // piste plus haute dans le MNT : posée dessus, avec la marge
  proche(auSol[0], 400 + MARGE_SOL_M);
});

Deno.test('relief inconnu : altitude réelle, bas sur le relief du simulateur ou la mer', () => {
  const { haut, bas } = altitudes3D([1000, 1000], [400, null], [null, null]);
  proche(haut[0], piedsEnMetres(1000));
  proche(bas[0], piedsEnMetres(600) - SOUS_SOL_RIDEAU_M);
  proche(bas[1], -SOUS_SOL_RIDEAU_M);
});

Deno.test('jamais sous le relief, pour une exagération de 1 à 5', () => {
  const n = 500, altitudes = [], hauteurs = [], mnt = [];
  for (let i = 0; i < n; i++) {
    altitudes.push(i % 7 === 0 ? null : 500 + 3000 * Math.sin(i / 30));
    hauteurs.push(i % 11 === 0 ? null : Math.abs(800 * Math.cos(i / 17)));
    mnt.push(i % 13 === 0 ? null : 600 + 500 * Math.sin(i / 9));
  }
  const { haut, bas } = altitudes3D(altitudes, hauteurs, mnt);
  for (let k = 1; k <= 5; k += 0.5) {
    for (let i = 0; i < n; i++) {
      if (mnt[i] === null || haut[i] === null) continue;
      assert.ok(k * haut[i] >= k * mnt[i] + k * MARGE_SOL_M - 1e-9, `point ${i}, k = ${k}`);
      if (altitudes[i] !== null) assert.ok(bas[i] < mnt[i]);
    }
  }
});

Deno.test('vol sans altitude (FsHub) : posé sur le relief, sans rideau', () => {
  const { haut, bas, rideau } = altitudes3D(undefined, undefined, [120, null]);
  assert.equal(rideau, false);
  proche(haut[0], 120 + MARGE_SOL_M);
  assert.equal(haut[1], null);
  assert.equal(bas[0], 120);
});
