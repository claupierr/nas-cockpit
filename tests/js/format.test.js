// Tests de web/js/format.js : unités, durées, classes d'atterrissage. Lancés par tests/test_web.py (deno test).
import assert from 'node:assert/strict';
import { CLASSES, VIDE, chrono, classeAtterrissage, duree, forceG, heures, milles, nomAvion, nombre, noeuds, pieds, tauxVertical } from '../../web/js/noyau/format.js';

const espaces = (t) => t.replace(/[  ]/g, ' ');     // Intl met des espaces insécables fines : on les compare en espaces

Deno.test('valeurs absentes ou non finies : tiret', () => {
  for (const f of [nombre, pieds, noeuds, milles, tauxVertical, forceG, duree, heures, chrono]) {
    for (const v of [null, undefined, NaN, Infinity, 'abc']) assert.equal(f(v), VIDE, `${f.name}(${v})`);
  }
});

Deno.test('unités', () => {
  assert.equal(espaces(pieds(1234.4)), '1 234 ft');
  assert.equal(noeuds(95.6), '96 kt');
  assert.equal(milles(10.34), '10,3 NM');
  assert.equal(milles(250.4), '250 NM');
  assert.equal(forceG(1.185), '1,19 g');
  assert.equal(tauxVertical(-288), '−288 ft/min');   // vrai signe moins, comme dans un navigateur français
});

Deno.test('duree : minutes sous l\'heure, puis h et minutes', () => {
  assert.equal(duree(0), '0 min');
  assert.equal(duree(59 * 60), '59 min');
  assert.equal(duree(3600), '1 h 00');
  assert.equal(duree(3600 + 5 * 60), '1 h 05');
  assert.equal(duree(3599.6), '1 h 00');                   // l'arrondi à la minute passe l'heure, jamais « 60 min »
});

Deno.test('heures : minutes sous l\'heure (jamais « 0,1 h »), décimales au-delà', () => {
  assert.equal(heures(420), '7 min');
  assert.equal(espaces(heures(5400)), '1,5 h');
  assert.equal(espaces(heures(45000)), '12,5 h');
});

Deno.test('chrono', () => {
  assert.equal(chrono(0), '0:00');
  assert.equal(chrono(125_000), '2:05');
  assert.equal(chrono(3_725_000), '1:02:05');
  assert.equal(chrono(-5_000), '−0:05');
});

Deno.test('échelle de qualité des atterrissages : bornes de LRM (−51 douce, −171 parfaite, −288 ferme, −478 brutale)', () => {
  const ids = (vz) => classeAtterrissage(vz).id;
  assert.equal(ids(-35), 'douce');
  assert.equal(ids(-51), 'douce');
  assert.equal(ids(-100), 'douce');                         // bornes incluses
  assert.equal(ids(-101), 'parfaite');
  assert.equal(ids(-171), 'parfaite');
  assert.equal(ids(-200), 'parfaite');
  assert.equal(ids(-258), 'ferme');
  assert.equal(ids(-288), 'ferme');
  assert.equal(ids(-400), 'ferme');
  assert.equal(ids(-478), 'brutale');
  assert.equal(ids(-600), 'brutale');
  assert.equal(ids(-601), 'violente');
  assert.equal(ids(-5000), 'violente');
  // chaque seuil, des deux côtés (pour qu'un seuil déplacé soit vu)
  for (const [seuil, dessous, dessus] of [[100, 'douce', 'parfaite'], [200, 'parfaite', 'ferme'], [400, 'ferme', 'brutale'], [600, 'brutale', 'violente']]) {
    assert.equal(ids(-seuil), dessous, `−${seuil}`);
    assert.equal(ids(-(seuil + 0.5)), dessus, `−${seuil + 0.5}`);
  }
  assert.equal(ids(12), 'douce');                           // le sens est ignoré : seule l'intensité compte
  assert.equal(classeAtterrissage(null), null);
  assert.equal(classeAtterrissage(NaN), null);
});

Deno.test('CLASSES : seuils strictement croissants, dernière classe sans limite', () => {
  for (let i = 1; i < CLASSES.length; i++) assert.ok(CLASSES[i].max > CLASSES[i - 1].max);
  assert.equal(CLASSES.at(-1).max, Infinity);
  assert.equal(new Set(CLASSES.map((c) => c.id)).size, CLASSES.length);
});

Deno.test('nomAvion : titre, sinon modèle brut, sinon « inconnu »', () => {
  assert.equal(nomAvion({ titre: 'Cessna', modele_brut: 'C172' }), 'Cessna');
  assert.equal(nomAvion({ modele_brut: 'C172' }), 'C172');
  assert.equal(nomAvion(null), 'Avion inconnu');
  assert.equal(nomAvion({}), 'Avion inconnu');
});
