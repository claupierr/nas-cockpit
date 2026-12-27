// Agrégats du tableau de bord à partir de la liste des vols. Module pur : testable sans navigateur.
import { CLASSES, classeAtterrissage } from '../noyau/format.js';
import { aeronefDe } from './avions.js';

// Un « vol » compté est un vol qui a réellement volé : un enregistrement sans heure de vol (simulateur en pause, vol de quelques
// secondes au chargement) n'est ni un vol ni une heure.
export const estReel = (v) => (v.resume?.duree_vol_s ?? 0) > 0;
export const volsReels = (vols) => vols.filter(estReel);

const vrai = (a) => a.type === 'atterrissage' || a.type === 'touch_and_go';

// Atterrissages comptés (les rebonds n'en sont pas), à plat, du plus ancien au plus récent.
export function atterrissagesDe(vols) {
  const liste = [];
  for (const v of vols) {
    for (const a of v.atterrissages ?? []) {
      if (vrai(a) && Number.isFinite(a.vz_contact)) liste.push({ ...a, uuid: v.uuid, avion: aeronefDe(v).nom, classe: classeAtterrissage(a.vz_contact) });
    }
  }
  return liste.sort((x, y) => x.t - y.t);
}

export function totaux(vols) {
  const reels = volsReels(vols);
  const atterr = atterrissagesDe(reels);
  const somme = (f) => reels.reduce((s, v) => s + (f(v) ?? 0), 0);
  const rythmes = atterr.map((a) => Math.abs(a.vz_contact));
  const g = atterr.map((a) => a.g).filter(Number.isFinite);
  return {
    vols: reels.length,
    secondes: somme((v) => v.resume.duree_vol_s),
    milles: somme((v) => v.resume.distance_nm),
    atterrissages: atterr.length,
    tauxMoyen: rythmes.length ? rythmes.reduce((a, b) => a + b, 0) / rythmes.length : null,   // ft/min, valeur absolue
    meilleur: rythmes.length ? Math.min(...rythmes) : null,
    gMoyen: g.length ? g.reduce((a, b) => a + b, 0) / g.length : null,
  };
}

const cleMois = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;

// Heures de vol par mois civil (heure locale) sur les `nombre` derniers mois, mois vides compris ; le plus ancien d'abord.
export function parMois(vols, nombre, maintenant = new Date()) {
  const mois = [];
  for (let i = nombre - 1; i >= 0; i--) {
    const date = new Date(maintenant.getFullYear(), maintenant.getMonth() - i, 1);
    mois.push({ cle: cleMois(date), date, secondes: 0, vols: 0 });
  }
  const parCle = new Map(mois.map((m) => [m.cle, m]));
  for (const v of volsReels(vols)) {
    const m = parCle.get(cleMois(new Date(v.debut_utc)));
    if (m) { m.secondes += v.resume.duree_vol_s; m.vols += 1; }
  }
  return mois;
}

// Un avion = une famille (« Cessna 172 », « Airbus A320 » : serveur/aeronefs.py, qui regroupe les écritures du simulateur) ; heures, vols,
// atterrissages et taux moyen ; le plus utilisé d'abord. La couleur est celle du type d'aéroplane.
export function parAvion(vols) {
  const groupes = new Map();
  for (const v of volsReels(vols)) {
    const a = aeronefDe(v), cle = a.famille;
    if (!groupes.has(cle)) groupes.set(cle, { cle, couleur: a.couleur, type: a.type_nom, secondes: 0, vols: 0, immatriculations: new Set(), liste: [] });
    const g = groupes.get(cle);
    g.secondes += v.resume.duree_vol_s;
    g.vols += 1;
    if (v.avion?.immatriculation) g.immatriculations.add(v.avion.immatriculation);
    g.liste.push(v);
  }
  return [...groupes.values()].map((g) => {
    const t = totaux(g.liste);
    return { cle: g.cle, couleur: g.couleur, type: g.type, secondes: g.secondes, vols: g.vols, immatriculations: [...g.immatriculations], atterrissages: t.atterrissages, tauxMoyen: t.tauxMoyen };
  }).sort((a, b) => b.secondes - a.secondes || a.cle.localeCompare(b.cle));
}

// Nombre d'atterrissages par classe de qualité, dans l'ordre de CLASSES (toutes présentes, même à zéro).
export function repartitionClasses(vols) {
  const atterr = atterrissagesDe(volsReels(vols));
  return CLASSES.map((classe) => ({ ...classe, n: atterr.filter((a) => a.classe?.id === classe.id).length }));
}

// Vols des `mois` derniers mois civils (le mois en cours compris) ; mois nul : tous.
export function depuis(vols, mois, maintenant = new Date()) {
  if (!mois) return vols;
  const limite = new Date(maintenant.getFullYear(), maintenant.getMonth() - (mois - 1), 1).getTime();
  return vols.filter((v) => v.debut_utc >= limite);
}
