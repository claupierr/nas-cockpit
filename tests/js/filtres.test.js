// Tests de web/js/filtres.js : bornes des périodes, libellés, filtre de période et de distance.
import assert from 'node:assert/strict';
import { bornes, CHOIX_GLISSANTS, creerFiltre, libelleDistance, libellePeriode } from '../../web/js/donnees/filtres.js';

const ici = new Date(2026, 10, 24, 12);       // 24 novembre 2026, midi (heure locale)
const vol = (a, m, j, nm) => ({ debut_utc: new Date(a, m - 1, j, 10).getTime(), resume: nm === undefined ? undefined : { distance_nm: nm } });

Deno.test('pastilles 1m 3m 6m 1a 2a', () => {
  assert.deepEqual(CHOIX_GLISSANTS.map((c) => c.court), ['1m', '3m', '6m', '1a', '2a']);
});

Deno.test('bornes : glissante, année, mois (décembre compris), tout', () => {
  assert.deepEqual(bornes({ mode: 'glissante', valeur: '30j' }, ici), ['2026-10-26', null]);
  assert.deepEqual(bornes({ mode: 'glissante', valeur: '1a' }, ici), ['2025-11-24', null]);
  assert.deepEqual(bornes({ mode: 'annee', annee: 2024 }, ici), ['2024-01-01', '2025-01-01']);
  assert.deepEqual(bornes({ mode: 'mois', annee: 2025, mois: 12 }, ici), ['2025-12-01', '2026-01-01']);
  assert.deepEqual(bornes({ mode: 'tout' }, ici), [null, null]);
});

Deno.test('libellés du résumé du bloc', () => {
  assert.equal(libellePeriode({ mode: 'mois', annee: 2025, mois: 3 }), 'Mars 2025');
  assert.equal(libellePeriode({ mode: 'glissante', valeur: '2a' }), '24 derniers mois');
  assert.equal(libelleDistance({ mode: 'plus', seuil: 200 }), '> 200 NM');
  assert.equal(libelleDistance({ mode: 'toutes', seuil: 50 }), '');
});

Deno.test('filtre : période et distance ; sans résumé, écarté seulement si la distance est filtrée', () => {
  const filtre = creerFiltre({ periode: { mode: 'annee', annee: 2026 }, distance: { mode: 'plus', seuil: 50 } }, ici);
  assert.equal(filtre(vol(2026, 3, 1, 120)), true);
  assert.equal(filtre(vol(2026, 3, 1, 30)), false);
  assert.equal(filtre(vol(2025, 12, 31, 120)), false);
  assert.equal(filtre(vol(2026, 3, 1)), false);
  const moins = creerFiltre({ periode: { mode: 'tout' }, distance: { mode: 'moins', seuil: 10 } }, ici);
  assert.equal(moins(vol(2020, 1, 1, 9.5)), true);
  assert.equal(moins(vol(2020, 1, 1, 10)), false);
  assert.equal(creerFiltre({ periode: { mode: 'tout' }, distance: { mode: 'toutes', seuil: 50 } }, ici)(vol(2020, 1, 1)), true);
});
