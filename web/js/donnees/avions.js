// Arbre des avions : type d'aéroplane → famille → sous-type, états cochés (tous, aucun, partiel) et bascule. Module pur : testable sans
// navigateur. Le classement lui-même est fait par le serveur (serveur/aeronefs.py : chaque vol porte son `aeronef`) ; ici, seulement
// l'organisation du menu et du filtre.
import { nomAvion } from '../noyau/format.js';

// Vol sans classement (ancien serveur, vol incomplet) : rangé sous « Autre », sous son nom brut.
export const TYPE_INCONNU = { type: 'autre', type_nom: 'Autre', couleur: '#868e96', rang: 99 };

export function aeronefDe(vol) {
  if (vol?.aeronef) return vol.aeronef;
  const nom = nomAvion(vol?.avion);
  return { ...TYPE_INCONNU, famille: nom, sous_type: 'Standard', nom };
}

// Clé d'un sous-type, celle que mémorise le réglage `avions_masques` : « type/famille/sous-type ».
export const cleSousType = (a) => `${a.type}/${a.famille}/${a.sous_type}`;

const parNombreEtNom = (x, y) => y.n - x.n || x.nom.localeCompare(y.nom, 'fr');

// Arbre des vols : [{ cle, nom, couleur, rang, n, familles: [{ cle, nom, n, sousTypes: [{ cle, nom, n }] }] }], les types dans l'ordre du
// serveur, familles et sous-types du plus fréquent au moins fréquent.
export function arbre(vols) {
  const types = new Map();
  for (const vol of vols) {
    const a = aeronefDe(vol);
    if (!types.has(a.type)) types.set(a.type, { cle: a.type, nom: a.type_nom, couleur: a.couleur, rang: a.rang, n: 0, familles: new Map() });
    const t = types.get(a.type);
    t.n += 1;
    const cleFamille = `${a.type}/${a.famille}`;
    if (!t.familles.has(a.famille)) t.familles.set(a.famille, { cle: cleFamille, nom: a.famille, n: 0, sousTypes: new Map() });
    const f = t.familles.get(a.famille);
    f.n += 1;
    const cle = cleSousType(a);
    if (!f.sousTypes.has(cle)) f.sousTypes.set(cle, { cle, nom: a.nom, n: 0 });
    f.sousTypes.get(cle).n += 1;
  }
  return [...types.values()].sort((x, y) => x.rang - y.rang || x.nom.localeCompare(y.nom, 'fr')).map((t) => ({
    ...t, familles: [...t.familles.values()].sort(parNombreEtNom).map((f) => ({ ...f, sousTypes: [...f.sousTypes.values()].sort(parNombreEtNom) })),
  }));
}

// Sous-types (feuilles) sous un nœud de l'arbre : un type, une famille ou un sous-type.
export function feuilles(noeud) {
  if (noeud.familles) return noeud.familles.flatMap(feuilles);
  if (noeud.sousTypes) return noeud.sousTypes;
  return [noeud];
}

// 'tous' (tout est affiché), 'aucun' (tout est masqué) ou 'partiel', d'après l'ensemble des clés masquées.
export function etat(noeud, masques) {
  const f = feuilles(noeud);
  const masquees = f.filter((x) => masques.has(x.cle)).length;
  return masquees === 0 ? 'tous' : masquees === f.length ? 'aucun' : 'partiel';
}

// Nouvel ensemble de clés masquées après un clic sur la case d'un nœud : tout affiché → tout masqué ; sinon (partiel ou masqué) → tout affiché.
export function basculer(noeud, masques) {
  const suivant = new Set(masques);
  const f = feuilles(noeud);
  if (etat(noeud, masques) === 'tous') for (const x of f) suivant.add(x.cle);
  else for (const x of f) suivant.delete(x.cle);
  return suivant;
}

export const toutMasquer = (racine) => new Set(racine.flatMap(feuilles).map((x) => x.cle));

// Nombres de sous-types masqués et au total (les clés mémorisées qui ne correspondent à aucun vol actuel ne comptent pas).
export function comptes(racine, masques) {
  const f = racine.flatMap(feuilles);
  return { masques: f.filter((x) => masques.has(x.cle)).length, total: f.length };
}

// Clés masquées qui correspondent encore à un sous-type existant : celles d'un classement périmé ou d'un avion qui n'est plus dans la base
// (la clé d'un vol supprimé, ou posée quand le service n'avait pas encore le classement) ne servent plus à rien.
export const elaguer = (racine, masques) => {
  const connues = new Set(racine.flatMap(feuilles).map((x) => x.cle));
  return new Set([...masques].filter((cle) => connues.has(cle)));
};

// Le serveur a-t-il classé tous les vols ? Sinon (service pas encore redémarré après une mise à jour) tout est « Autre » et un filtre ne veut rien dire.
export const classementDisponible = (vols) => vols.every((v) => v.aeronef);

export const visible = (vol, masques) => !masques.has(cleSousType(aeronefDe(vol)));
