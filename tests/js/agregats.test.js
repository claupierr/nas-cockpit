// Tests de web/js/agregats.js : cumuls du tableau de bord. Les dates sont construites en heure locale, comme le code testé.
import assert from 'node:assert/strict';
import { atterrissagesDe, depuis, estReel, parAvion, parMois, repartitionClasses, totaux, volsReels } from '../../web/js/donnees/agregats.js';

const debut = (annee, mois, jour) => new Date(annee, mois - 1, jour, 12).getTime();
let compteur = 0;
const vol = (quand, duree_vol_s, distance_nm, titre, atterrissages = []) => ({
  uuid: `vol-${++compteur}`, debut_utc: quand, avion: { titre, immatriculation: 'F-TEST' },
  resume: { duree_vol_s, distance_nm }, atterrissages,
});
const at = (t, vz_contact, type = 'atterrissage', g = 1.1) => ({ t, vz_contact, type, g });

const VOLS = [
  vol(debut(2026, 11, 20), 3600, 100, 'Cessna', [at(10, -100), at(20, -300, 'touch_and_go'), at(30, -250, 'rebond')]),
  vol(debut(2026, 10, 5), 1800, 40, 'Cessna', [at(5, -500)]),
  vol(debut(2026, 11, 2), 900, 20, 'Optica', [at(7, -50)]),
  vol(debut(2026, 11, 3), 0, 0, 'Cessna', [at(1, -999)]),    // enregistrement sans vol : ni vol, ni heure, ni atterrissage
];

Deno.test('estReel / volsReels : une durée de vol nulle n\'est pas un vol', () => {
  assert.equal(estReel(VOLS[0]), true);
  assert.equal(estReel(VOLS[3]), false);
  assert.equal(estReel({}), false);
  assert.equal(volsReels(VOLS).length, 3);
});

Deno.test('atterrissagesDe : les rebonds ne comptent pas, tri chronologique, classe attachée', () => {
  const liste = atterrissagesDe(VOLS.slice(0, 1));
  assert.deepEqual(liste.map((a) => a.type), ['atterrissage', 'touch_and_go']);
  assert.deepEqual(liste.map((a) => a.classe.id), ['douce', 'ferme']);
  assert.equal(liste[0].avion, 'Cessna');
  assert.ok(liste.every((a, i) => i === 0 || liste[i - 1].t <= a.t));
});

Deno.test('totaux : cumuls, taux moyen en valeur absolue, meilleur atterrissage', () => {
  const t = totaux(VOLS);
  assert.equal(t.vols, 3);
  assert.equal(t.secondes, 6300);
  assert.equal(t.milles, 160);
  assert.equal(t.atterrissages, 4);                          // −100, −300, −500, −50 (le vol à 0 s est exclu, le rebond aussi)
  assert.equal(t.tauxMoyen, (100 + 300 + 500 + 50) / 4);
  assert.equal(t.meilleur, 50);
});

Deno.test('totaux : aucun vol → zéros et null, pas de NaN', () => {
  const t = totaux([]);
  assert.deepEqual(t, { vols: 0, secondes: 0, milles: 0, atterrissages: 0, tauxMoyen: null, meilleur: null, gMoyen: null });
});

Deno.test('parMois : mois vides compris, ancien d\'abord', () => {
  const m = parMois(VOLS, 3, new Date(2026, 10, 23));        // novembre 2026
  assert.deepEqual(m.map((x) => x.cle), ['2026-09', '2026-10', '2026-11']);
  assert.deepEqual(m.map((x) => x.secondes), [0, 1800, 4500]);
  assert.deepEqual(m.map((x) => x.vols), [0, 1, 2]);
});

Deno.test('parMois : franchissement d\'année', () => {
  const m = parMois([], 3, new Date(2027, 0, 15));
  assert.deepEqual(m.map((x) => x.cle), ['2026-11', '2026-12', '2027-01']);
});

Deno.test('parAvion : regroupe par titre, le plus utilisé d\'abord', () => {
  const a = parAvion(VOLS);
  assert.deepEqual(a.map((x) => x.cle), ['Cessna', 'Optica']);
  assert.equal(a[0].secondes, 5400);
  assert.equal(a[0].vols, 2);
  assert.equal(a[0].atterrissages, 3);
  assert.deepEqual(a[0].immatriculations, ['F-TEST']);
  assert.equal(a[1].tauxMoyen, 50);
});

Deno.test('repartitionClasses : toutes les classes présentes, même à zéro', () => {
  const r = repartitionClasses(VOLS);
  assert.deepEqual(r.map((c) => c.id), ['douce', 'parfaite', 'ferme', 'brutale', 'violente']);
  assert.deepEqual(r.map((c) => c.n), [2, 0, 1, 1, 0]);
});

Deno.test('depuis : mois civils, le mois en cours compris ; 0 = tout', () => {
  const maintenant = new Date(2026, 10, 23);
  assert.equal(depuis(VOLS, 1, maintenant).length, 3);       // novembre seul : trois vols dont celui à 0 s
  assert.equal(depuis(VOLS, 2, maintenant).length, 4);
  assert.equal(depuis(VOLS, 0, maintenant).length, 4);
  assert.equal(depuis(VOLS, null, maintenant), VOLS);
});
