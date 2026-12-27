// Filtres du Carnet, repris de tracker (filtres.js) : période (glissante, année, mois, tout) et distance (moins de, plus de, en milles
// nautiques). Module pur : testable sans navigateur. Identifiants identiques à ceux du serveur (reglages.py : GLISSANTES, SEUILS_DISTANCE).
// `court` : abréviation des pastilles du bloc Filtres (1m : 30 jours, 3m, 6m, 1a : 12 mois, 2a : 24 mois).
const GLISSANTES = {
  '30j': { jours: 30, court: '1m', libelle: '30 derniers jours' },
  '3m': { mois: 3, court: '3m', libelle: '3 derniers mois' },
  '6m': { mois: 6, court: '6m', libelle: '6 derniers mois' },
  '1a': { mois: 12, court: '1a', libelle: '12 derniers mois' },
  '2a': { mois: 24, court: '2a', libelle: '24 derniers mois' },
};
export const CHOIX_GLISSANTS = Object.entries(GLISSANTES).map(([valeur, { court, libelle }]) => ({ valeur, court, libelle }));
export const SEUILS_DISTANCE = [10, 50, 100, 200];
export const libelleDistance = ({ mode, seuil }) => (mode === 'toutes' ? '' : `${mode === 'moins' ? '< ' : '> '}${seuil} NM`);
export const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];

const jour = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

// Bornes « AAAA-MM-JJ » (jour local) : début compris, fin exclue ; null = sans borne.
export function bornes(periode, aujourdhui = new Date()) {
  if (periode.mode === 'glissante') {
    const { jours, mois } = GLISSANTES[periode.valeur] ?? GLISSANTES['1a'];
    const debut = new Date(aujourdhui);
    if (jours) debut.setDate(debut.getDate() - jours + 1);
    else debut.setMonth(debut.getMonth() - mois);
    return [jour(debut), null];
  }
  if (periode.mode === 'annee') return [`${periode.annee}-01-01`, `${periode.annee + 1}-01-01`];
  if (periode.mode === 'mois') {
    const suivant = periode.mois === 12 ? [periode.annee + 1, 1] : [periode.annee, periode.mois + 1];
    const deux = (n) => String(n).padStart(2, '0');
    return [`${periode.annee}-${deux(periode.mois)}-01`, `${suivant[0]}-${deux(suivant[1])}-01`];
  }
  return [null, null];
}

export function libellePeriode(periode) {
  if (periode.mode === 'glissante') return (GLISSANTES[periode.valeur] ?? GLISSANTES['1a']).libelle;
  if (periode.mode === 'annee') return `Année ${periode.annee}`;
  if (periode.mode === 'mois') return `${MOIS[periode.mois - 1].replace(/^./, (c) => c.toUpperCase())} ${periode.annee}`;
  return 'Toute la période';
}

// Prédicat de période et de distance appliqué à chaque vol (jour local du départ ; distance du résumé, en NM). Avec un filtre de distance,
// un vol sans résumé (pas encore analysé) est écarté : sa distance n'est pas connue.
export function creerFiltre({ periode, distance }, aujourdhui = new Date()) {
  const [debut, fin] = bornes(periode, aujourdhui);
  const { mode, seuil } = distance;
  return (v) => {
    const date = jour(new Date(v.debut_utc));
    const nm = v.resume?.distance_nm;
    return (debut === null || date >= debut) && (fin === null || date < fin)
      && (mode === 'toutes' || (Number.isFinite(nm) && (mode === 'moins' ? nm < seuil : nm > seuil)));
  };
}
