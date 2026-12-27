// Calculs des graphiques Évolution et Comparaison du tableau de bord, repris de tracker (tableau.js). Module pur : testable sans navigateur.
// Dates au jour local (« AAAA-MM-JJ ») ; un vol compte au jour local de son départ.
import { aeronefDe } from './avions.js';

export const JOUR_MS = 86_400_000;
export const MOIS_COURTS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
// Évolution : vue glissante de `jours` jours finissant au jour `fin` (null : aujourd'hui) ; l'échelle des barres suit l'étendue
// (semaines sous 6 mois, mois jusqu'à 3 ans, années au-delà). Bornes identiques à celles du serveur (reglages.py).
export const EVOLUTION_DEFAUT = { jours: 365, fin: null };
export const JOURS_MIN = 56, JOURS_MAX = 10958;
export const COMPARAISON_DEFAUT = { debut: 0, jours: 365 };
export const JOURS_COMPARAISON_MIN = 28;
export const granulariteDe = (jours) => (jours < 183 ? 'semaine' : jours <= 1096 ? 'mois' : 'annee');
export const NOMS_GRANULARITE = { semaine: 'par semaine', mois: 'par mois', annee: 'par année' };

export const jour = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const date = (texte) => new Date(`${texte}T12:00:00`);
const lundi = (d) => { const l = new Date(d); l.setDate(l.getDate() - ((l.getDay() + 6) % 7)); return l; };
export const jourDuVol = (v) => jour(new Date(v.debut_utc));

// Clé de la période (semaine : son lundi ; mois ; année) d'un jour « AAAA-MM-JJ ».
export function cle(texte, granularite) {
  if (granularite === 'annee') return texte.slice(0, 4);
  if (granularite === 'mois') return texte.slice(0, 7);
  return jour(lundi(date(texte)));
}

// Périodes successives qui recouvrent `debut` à `fin` (« AAAA-MM-JJ ») : { cle, libelle, debut, fin } (millisecondes, fin exclue).
export function periodes(debut, fin, granularite) {
  const suite = [];
  const d = date(debut);
  if (granularite === 'annee') d.setMonth(0, 1);
  else if (granularite === 'mois') d.setDate(1);
  else d.setTime(lundi(d).getTime());
  while (jour(d) <= fin) {
    const texte = jour(d), depart = d.getTime();
    let periode;
    if (granularite === 'annee') { periode = { cle: texte.slice(0, 4), libelle: texte.slice(0, 4) }; d.setFullYear(d.getFullYear() + 1); }
    else if (granularite === 'mois') {
      periode = { cle: texte.slice(0, 7), libelle: `${MOIS_COURTS[d.getMonth()]} ${String(d.getFullYear()).slice(2)}` };
      d.setMonth(d.getMonth() + 1);
    } else { periode = { cle: texte, libelle: `${texte.slice(8)}/${texte.slice(5, 7)}` }; d.setDate(d.getDate() + 7); }
    suite.push({ ...periode, debut: depart, fin: d.getTime() });
  }
  return suite;
}

// Fenêtre [t0, t1[ de l'Évolution (millisecondes, dernier jour compris) ; `aujourdhui` : midi du jour courant.
export function bornesEvolution({ jours, fin }, aujourdhui) {
  const t1 = fin ? date(fin).getTime() : aujourdhui;
  return [t1 - (jours - 1) * JOUR_MS, t1 + JOUR_MS];
}

// Nouvelle vue : étendue bornée, fin jamais après aujourd'hui (null quand c'est aujourd'hui).
export function reglerEvolution(jours, finMs, aujourdhui) {
  jours = Math.round(Math.min(JOURS_MAX, Math.max(JOURS_MIN, jours)));
  const finJour = Math.min(aujourdhui, Math.max(date('1970-01-01').getTime() + jours * JOUR_MS, finMs));
  return { jours, fin: finJour >= aujourdhui - JOUR_MS / 2 ? null : jour(new Date(finJour)) };
}

// Histogramme empilé par type d'aéroplane sur la fenêtre : { suite, series: [{ type, nom, couleur, valeurs }] } (types dans l'ordre du menu).
export function empiler(vols, valeur, debut, fin, granularite) {
  const suite = periodes(debut, fin, granularite);
  const index = new Map(suite.map((p, k) => [p.cle, k]));
  const premiere = jour(new Date(suite[0].debut));
  const parType = new Map();
  for (const v of vols) {
    const texte = jourDuVol(v);
    if (texte < premiere || texte > fin) continue;
    const k = index.get(cle(texte, granularite));
    if (k === undefined) continue;
    const a = aeronefDe(v);
    if (!parType.has(a.type)) parType.set(a.type, { type: a.type, nom: a.type_nom, couleur: a.couleur, rang: a.rang ?? 99, valeurs: new Array(suite.length).fill(0) });
    parType.get(a.type).valeurs[k] += valeur(v);
  }
  return { suite, series: [...parType.values()].sort((x, y) => x.rang - y.rang) };
}

// Total de la période la plus chargée de tout l'historique, au pas de la granularité : l'axe vertical de l'Évolution ne bouge ni au glissement
// ni au zoom (comme tracker).
export function maximumSerie(vols, valeur, granularite) {
  const totaux = new Map();
  for (const v of vols) {
    const periode = cle(jourDuVol(v), granularite);
    totaux.set(periode, (totaux.get(periode) ?? 0) + valeur(v));
  }
  return Math.max(0, ...totaux.values());
}

// Rang du jour dans son année (0 pour le 1er janvier).
export const quantieme = (texte) => Math.round((date(texte) - date(`${texte.slice(0, 4)}-01-01`)) / JOUR_MS);

// Comparaison des années : cumul jour par jour depuis le 1er janvier (366 valeurs) ; l'année en cours s'arrête aujourd'hui (null ensuite).
// Renvoie [{ annee, valeurs, actuelle }] dans l'ordre des années.
export function cumulsParAnnee(vols, valeur, aujourdhui) {
  const parAnnee = new Map();
  for (const v of vols) {
    const texte = jourDuVol(v), an = Number(texte.slice(0, 4));
    if (!parAnnee.has(an)) parAnnee.set(an, new Array(366).fill(0));
    parAnnee.get(an)[quantieme(texte)] += valeur(v);
  }
  const texteAujourdhui = jour(new Date(aujourdhui));
  const anneeCourante = Number(texteAujourdhui.slice(0, 4)), rangCourant = quantieme(texteAujourdhui);
  return [...parAnnee.keys()].sort((a, b) => a - b).map((annee) => {
    let cumul = 0;
    const valeurs = parAnnee.get(annee).map((x, k) => {
      if (annee === anneeCourante && k > rangCourant) return null;
      cumul += x;
      return cumul;
    });
    return { annee, valeurs, actuelle: annee === anneeCourante, dernier: rangCourant };
  });
}
