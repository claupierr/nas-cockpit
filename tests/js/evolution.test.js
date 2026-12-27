// Tests de web/js/evolution.js : périodes, fenêtre glissante, empilement par type, échelle fixe, cumuls par année.
import assert from 'node:assert/strict';
import { bornesEvolution, cle, cumulsParAnnee, date, empiler, granulariteDe, jour, JOUR_MS, maximumSerie, periodes, quantieme,
  reglerEvolution } from '../../web/js/donnees/evolution.js';

const vol = (texte, heures, type = 'leger') => ({ debut_utc: date(texte).getTime(), resume: { duree_vol_s: heures * 3600 },
  aeronef: { type, type_nom: type === 'leger' ? 'Avion léger' : 'Avion de ligne', couleur: type === 'leger' ? '#1c7ed6' : '#0c8599', rang: type === 'leger' ? 0 : 3 } });
const heures = (v) => v.resume.duree_vol_s / 3600;
const aujourdhui = date('2026-11-24').getTime();

Deno.test('granularité selon l’étendue : semaines, mois, années', () => {
  assert.equal(granulariteDe(90), 'semaine');
  assert.equal(granulariteDe(365), 'mois');
  assert.equal(granulariteDe(2000), 'annee');
});

Deno.test('périodes : semaines commençant le lundi, mois, années', () => {
  assert.equal(cle('2026-11-26', 'semaine'), '2026-11-23');          // jeudi → lundi
  const mois = periodes('2026-01-15', '2026-03-02', 'mois');
  assert.deepEqual(mois.map((p) => p.cle), ['2026-01', '2026-02', '2026-03']);
  assert.equal(mois[0].libelle, 'janv. 26');
  assert.deepEqual(periodes('2024-06-01', '2026-01-01', 'annee').map((p) => p.cle), ['2024', '2025', '2026']);
});

Deno.test('fenêtre glissante : bornes, fin ramenée à aujourd’hui, étendue bornée', () => {
  const [t0, t1] = bornesEvolution({ jours: 365, fin: null }, aujourdhui);
  assert.equal((t1 - t0) / JOUR_MS, 365);
  assert.equal(jour(new Date(t1 - JOUR_MS)), '2026-11-24');
  assert.deepEqual(reglerEvolution(365, aujourdhui + 40 * JOUR_MS, aujourdhui), { jours: 365, fin: null });   // pas de futur
  assert.deepEqual(reglerEvolution(10, aujourdhui - 30 * JOUR_MS, aujourdhui), { jours: 56, fin: '2026-10-25' });
  assert.equal(reglerEvolution(1e9, aujourdhui, aujourdhui).jours, 10958);
});

Deno.test('empilement par type, dans l’ordre des types ; vols hors fenêtre ignorés', () => {
  const vols = [vol('2026-10-03', 1.5), vol('2026-10-20', 2, 'ligne'), vol('2026-11-02', 1), vol('2025-01-01', 9)];
  const { suite, series } = empiler(vols, heures, '2026-10-01', '2026-11-24', 'mois');
  assert.deepEqual(suite.map((p) => p.cle), ['2026-10', '2026-11']);
  assert.deepEqual(series.map((s) => [s.type, s.valeurs]), [['leger', [1.5, 1]], ['ligne', [2, 0]]]);
});

Deno.test('échelle fixe : la période la plus chargée de tout l’historique', () => {
  const vols = [vol('2023-05-02', 4), vol('2023-05-20', 3), vol('2026-11-02', 1)];
  assert.equal(maximumSerie(vols, heures, 'mois'), 7);
  assert.equal(maximumSerie(vols, () => 1, 'annee'), 2);
});

Deno.test('cumuls par année depuis le 1er janvier ; l’année en cours s’arrête aujourd’hui', () => {
  assert.equal(quantieme('2024-12-31'), 365);
  const [a2025, a2026] = cumulsParAnnee([vol('2025-01-01', 1), vol('2025-03-01', 2), vol('2026-02-01', 5)], heures, aujourdhui);
  assert.equal(a2025.annee, 2025);
  assert.equal(a2025.valeurs[0], 1);
  assert.equal(a2025.valeurs[59], 3);                          // 1er mars 2025 : 59e jour
  assert.equal(a2025.valeurs[365], 3);
  assert.equal(a2026.actuelle, true);
  assert.equal(a2026.valeurs[quantieme('2026-11-24')], 5);
  assert.equal(a2026.valeurs[quantieme('2026-11-25')], null);
});
