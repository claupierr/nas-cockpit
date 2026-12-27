// Tests de web/js/avions.js : arbre type → famille → sous-type, états cochés, bascule, repli sur « Autre ».
import assert from 'node:assert/strict';
import { aeronefDe, arbre, basculer, classementDisponible, cleSousType, comptes, elaguer, etat, feuilles, toutMasquer, visible } from '../../web/js/donnees/avions.js';

const A = (type, rang, famille, sous_type, nom, couleur = '#000000') => ({ type, type_nom: type.toUpperCase(), rang, couleur, famille, sous_type, nom });
const vol = (aeronef, n = 1) => Array.from({ length: n }, () => ({ aeronef, avion: { titre: 'brut' } }));
const VOLS = [
  ...vol(A('ligne', 3, 'Airbus A320', 'neo', 'Airbus A320neo'), 5), ...vol(A('ligne', 3, 'Airbus A320', 'neo VIP', 'Airbus A320neo VIP'), 2),
  ...vol(A('ligne', 3, 'Boeing 737', 'Standard', 'Boeing 737'), 1),
  ...vol(A('leger', 0, 'Cessna 172', 'Standard', 'Cessna 172'), 4), ...vol(A('leger', 0, 'Cessna 172', 'Skis', 'Cessna 172 Skis'), 1),
  ...vol(A('leger', 0, 'Cessna 152', 'Standard', 'Cessna 152'), 9),
];

Deno.test('arbre : types dans l\'ordre du serveur, familles et sous-types du plus fréquent au moins fréquent', () => {
  const t = arbre(VOLS);
  assert.deepEqual(t.map((x) => [x.cle, x.n]), [['leger', 14], ['ligne', 8]]);
  assert.deepEqual(t[0].familles.map((f) => [f.nom, f.n]), [['Cessna 152', 9], ['Cessna 172', 5]]);
  assert.deepEqual(t[1].familles[0].sousTypes.map((s) => [s.nom, s.n]), [['Airbus A320neo', 5], ['Airbus A320neo VIP', 2]]);
  assert.equal(t[1].familles[0].sousTypes[0].cle, 'ligne/Airbus A320/neo');
  assert.equal(arbre([]).length, 0);
});

Deno.test('arbre : égalité de fréquence départagée par le nom', () => {
  const t = arbre([...vol(A('leger', 0, 'Zebra', 'Standard', 'Zebra')), ...vol(A('leger', 0, 'Alpha', 'Standard', 'Alpha'))]);
  assert.deepEqual(t[0].familles.map((f) => f.nom), ['Alpha', 'Zebra']);
});

Deno.test('feuilles : sous un type, une famille ou un sous-type', () => {
  const t = arbre(VOLS);
  assert.equal(feuilles(t[1]).length, 3);
  assert.equal(feuilles(t[1].familles[0]).length, 2);
  assert.equal(feuilles(t[1].familles[0].sousTypes[0]).length, 1);
});

Deno.test('état coché : tous, aucun, partiel, à chaque niveau', () => {
  const t = arbre(VOLS);
  const masques = new Set(['ligne/Airbus A320/neo VIP']);
  assert.equal(etat(t[0], masques), 'tous');                       // les avions légers sont intacts
  assert.equal(etat(t[1], masques), 'partiel');
  assert.equal(etat(t[1].familles[0], masques), 'partiel');
  assert.equal(etat(t[1].familles[0].sousTypes[1], masques), 'aucun');
  assert.equal(etat(t[1].familles[1], masques), 'tous');
  assert.equal(etat(t[1], toutMasquer(t)), 'aucun');
});

Deno.test('basculer : tout affiché → tout masqué ; partiel ou masqué → tout affiché', () => {
  const t = arbre(VOLS);
  const apres = basculer(t[1], new Set());
  assert.deepEqual([...apres].sort(), ['ligne/Airbus A320/neo', 'ligne/Airbus A320/neo VIP', 'ligne/Boeing 737/Standard']);
  assert.equal(etat(t[1], apres), 'aucun');
  assert.equal(basculer(t[1], apres).size, 0);                      // masqué → tout affiché
  const partiel = new Set(['ligne/Airbus A320/neo']);
  assert.equal(basculer(t[1], partiel).size, 0);                    // partiel → tout affiché, pas tout masqué
  assert.equal(basculer(t[1].familles[0], partiel).size, 0);
});

Deno.test('basculer : ne touche pas aux autres types et ne modifie pas l\'ensemble reçu', () => {
  const t = arbre(VOLS);
  const avant = new Set(['leger/Cessna 152/Standard']);
  const apres = basculer(t[1], avant);
  assert.equal(avant.size, 1);
  assert.ok(apres.has('leger/Cessna 152/Standard'));
  assert.equal(apres.size, 4);
});

Deno.test('comptes : seulement les sous-types qui existent', () => {
  const t = arbre(VOLS);
  assert.deepEqual(comptes(t, new Set(['ligne/Boeing 737/Standard', 'cle/périmée/Standard'])), { masques: 1, total: 6 });
  assert.deepEqual(comptes([], new Set()), { masques: 0, total: 0 });
});

Deno.test('visible : un vol est masqué par la clé de son sous-type', () => {
  const [v] = VOLS;
  assert.equal(visible(v, new Set()), true);
  assert.equal(visible(v, new Set([cleSousType(v.aeronef)])), false);
  assert.equal(visible(v, new Set(['autre/clé/Standard'])), true);
});

Deno.test('vol sans classement : « Autre », sous son nom brut', () => {
  const a = aeronefDe({ avion: { titre: 'Mon avion' } });
  assert.deepEqual([a.type, a.famille, a.sous_type, a.nom], ['autre', 'Mon avion', 'Standard', 'Mon avion']);
  assert.equal(aeronefDe({}).nom, 'Avion inconnu');
  assert.equal(aeronefDe(null).nom, 'Avion inconnu');
  const t = arbre([{ avion: { titre: 'X' } }, ...vol(A('leger', 0, 'C', 'Standard', 'C'))]);
  assert.deepEqual(t.map((x) => x.cle), ['leger', 'autre']);        // « Autre » (rang 99) en dernier
});

Deno.test('elaguer : retire les clés qui ne correspondent à aucun sous-type', () => {
  const t = arbre(VOLS);
  const nettoye = elaguer(t, new Set(['ligne/Boeing 737/Standard', 'autre/737 Max 8 BBJ/Standard', 'périmée']));
  assert.deepEqual([...nettoye], ['ligne/Boeing 737/Standard']);
  assert.equal(elaguer(t, new Set()).size, 0);
  assert.equal(elaguer([], new Set(['x'])).size, 0);
});

Deno.test('classementDisponible : faux dès qu\'un vol n\'est pas classé (service pas encore mis à jour)', () => {
  assert.equal(classementDisponible(VOLS), true);
  assert.equal(classementDisponible([]), true);
  assert.equal(classementDisponible([...VOLS, { avion: { titre: 'x' } }]), false);
});
