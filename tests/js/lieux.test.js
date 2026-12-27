// Tests de web/js/lieux.js : noms, trajet, écart à l'axe, phrases de position sur la piste, agrégat par aéroport.
import assert from 'node:assert/strict';
import { aeroportCourt, ecartAxe, nomAeroport, parAeroport, positionSurPiste, trajet } from '../../web/js/donnees/lieux.js';

const espaces = (t) => t.replace(/[  ]/g, ' ');
const AP = (ident, nom = 'Nom', extra = {}) => ({ ident, nom, ville: 'V', pays: 'FR', ...extra });
const LIEU = { piste: '09', fiable: true, distance_seuil_ft: 2958, depuis_bout_ft: 3991, ecart_axe_ft: -9, restant_ft: 3392, seuil_decale_ft: 1033 };

Deno.test('nomAeroport : code et nom, ou code seul', () => {
  assert.equal(nomAeroport(AP('LFBH', 'La Rochelle')), 'LFBH · La Rochelle');
  assert.equal(nomAeroport({ ident: 'ZZZZ', nom: null }), 'ZZZZ');
  assert.equal(nomAeroport(null), '');
});

Deno.test('trajet : extrémité inconnue = tiret, aucun aéroport = tiret seul', () => {
  assert.equal(trajet({ depart: AP('LFBO'), arrivee: AP('LFBH') }), 'LFBO → LFBH');
  assert.equal(trajet({ depart: null, arrivee: AP('LFBH') }), '— → LFBH');
  assert.equal(trajet({ depart: AP('LFBO'), arrivee: null }), 'LFBO → —');
  assert.equal(trajet({ depart: null, arrivee: null }), '—');
  assert.equal(trajet(undefined), '—');
  assert.equal(trajet({}), '—');
});

Deno.test('trajet : vol commencé ou fini en l\'air', () => {
  assert.equal(trajet({ debut_en_vol: true, fin_en_vol: false, arrivee: AP('KJAC') }), 'En vol → KJAC');
  assert.equal(trajet({ debut_en_vol: false, fin_en_vol: true, depart: AP('LFBO') }), 'LFBO → En vol');
  assert.equal(trajet({ debut_en_vol: true, fin_en_vol: true }), 'En vol');
  assert.equal(trajet({ debut_en_vol: true, fin_en_vol: false }), 'En vol → —');      // posé hors d'un aéroport connu
  assert.equal(trajet({ debut_en_vol: true, arrivee: AP('KJAC') }, aeroportCourt), 'En vol → KJAC V');
});

Deno.test('ecartAxe : gauche négatif, droite positif, sur l\'axe sous 1 ft, absent = null', () => {
  assert.equal(espaces(ecartAxe(-15.7)), '16 ft à gauche de l’axe');
  assert.equal(espaces(ecartAxe(40)), '40 ft à droite de l’axe');
  assert.equal(ecartAxe(0.4), 'sur l’axe');
  assert.equal(ecartAxe(-0.9), 'sur l’axe');
  for (const v of [null, undefined, NaN, 'x']) assert.equal(ecartAxe(v), null);
});

Deno.test('atterrissage : piste, distance après le seuil, écart, piste restante', () => {
  const p = positionSurPiste(LIEU, false).map(espaces);
  assert.deepEqual(p, ['Piste 09', '2 958 ft après le seuil', '9 ft à gauche de l’axe', '3 392 ft de piste restants']);
});

Deno.test('atterrissage avant le seuil décalé : on donne aussi la distance au bout de piste', () => {
  const p = positionSurPiste({ ...LIEU, distance_seuil_ft: -544, depuis_bout_ft: 988, seuil_decale_ft: 1532 }, false).map(espaces);
  assert.equal(p[1], '544 ft avant le seuil décalé (988 ft du bout de piste)');
  const sans = positionSurPiste({ ...LIEU, distance_seuil_ft: -200, depuis_bout_ft: -200, seuil_decale_ft: 0 }, false).map(espaces);
  assert.equal(sans[1], '200 ft avant le seuil');
});

Deno.test('décollage : distance depuis le bout de piste, pas de piste restante', () => {
  const p = positionSurPiste(LIEU, true).map(espaces);
  assert.deepEqual(p, ['Piste 09', 'envol à 3 991 ft du bout de piste', '9 ft à gauche de l’axe']);
});

Deno.test('piste sans coordonnées : la piste seule, aucune mesure inventée', () => {
  const p = positionSurPiste({ piste: '18', fiable: false, distance_seuil_ft: null }, false);
  assert.equal(p.length, 2);
  assert.equal(p[0], 'Piste 18');
  assert.match(p[1], /indisponibles/);
});

Deno.test('aucune piste reconnue ou aucun lieu : aucune phrase', () => {
  assert.deepEqual(positionSurPiste({ piste: null, fiable: false }, false), []);
  assert.deepEqual(positionSurPiste(null, true), []);
  assert.deepEqual(positionSurPiste(undefined, false), []);
});

Deno.test('parAeroport : départs et arrivées, le plus fréquenté d\'abord', () => {
  const vols = [
    { resume: { depart: AP('LFBO'), arrivee: AP('LFBH') } }, { resume: { depart: AP('LFBH'), arrivee: AP('LFBO') } },
    { resume: { depart: AP('LFBO'), arrivee: AP('LFBO') } }, { resume: { depart: null, arrivee: AP('LFBH') } }, { resume: {} }, {},
  ];
  const a = parAeroport(vols);
  assert.deepEqual(a.map((x) => [x.ident, x.departs, x.arrivees]), [['LFBO', 2, 2], ['LFBH', 1, 2]]);      // LFBO : 4 passages, LFBH : 3
  assert.deepEqual(parAeroport([]), []);
});

Deno.test('parAeroport : égalité départagée par le code, nom gardé quand un code connu sans nom devient connu avec nom', () => {
  const a = parAeroport([{ resume: { depart: { ident: 'ZZ' }, arrivee: AP('AA') } }, { resume: { depart: AP('ZZ', 'Zed'), arrivee: null } }]);
  assert.deepEqual(a.map((x) => x.ident), ['ZZ', 'AA']);          // ZZ : 2 passages ; AA : 1
  assert.equal(a[0].nom, 'Zed');
});

Deno.test('aeroportCourt : code et ville', () => {
  assert.equal(aeroportCourt({ ident: 'LFBO', ville: 'Toulouse' }), 'LFBO Toulouse');
  assert.equal(aeroportCourt({ ident: 'ZZZZ', ville: null }), 'ZZZZ');
  assert.equal(aeroportCourt(null), '');
});
