// Relief des pages : choix de la source MNT (une fois par page), sources `raster-dem` de MapLibre, terrain 3D (exagération), lecture des
// mêmes tuiles pour l'altitude du sol sous chaque point d'un vol. `maplibregl` est global (script chargé avant les modules).
// Sources dans config/relief.js ; `?mnt=aws` impose le secours, `?mnt=essai` un relief généré dans le
// navigateur (tests sans Internet, comme `?fond=aucun`). Le terrain 3D et le fonds Relief et Pente ont chacun leur source (`mnt`, `mnt-fond`).
import { SOURCES_MNT } from '../config/relief.js';
import { echantillonner, positionTuile, tuileEssai } from '../donnees/mnt.js';
import { signaler } from '../noyau/message.js';

const ID_TERRAIN = 'mnt';

// « mnt-essai://z/x/y » : tuile terrarium générée (PNG), sans réseau.
maplibregl.addProtocol('mnt-essai', async (parametres) => {
  const [z, x, y] = parametres.url.replace('mnt-essai://', '').split('/').map(Number);
  const { largeur, hauteur, donnees } = tuileEssai(z, x, y, SOURCES_MNT.essai.taille);
  const toile = new OffscreenCanvas(largeur, hauteur);
  toile.getContext('2d').putImageData(new ImageData(donnees, largeur, hauteur), 0, 0);
  return { data: await (await toile.convertToBlob({ type: 'image/png' })).arrayBuffer() };
});

// Identifiant d'une source dans la configuration (adresse des tuiles du fond Pente).
export const idSource = (source) => Object.keys(SOURCES_MNT).find((cle) => SOURCES_MNT[cle] === source);

const adresse = (source, z, x, y) => source.tuiles.replace('{z}', z).replace('{x}', x).replace('{y}', y);

// Tuile décodée { largeur, hauteur, donnees } ; null si la source n'a pas cette tuile (404) ; erreur pour toute autre panne.
// Pixels lus sans correction de couleur ni prémultiplication : ce sont des altitudes, pas une image.
// signal (facultatif) : abandon de la lecture.
export async function lireTuile(source, z, x, y, signal) {
  if (source.tuiles.startsWith('mnt-essai://')) return tuileEssai(z, x, y, source.taille);
  const reponse = await fetch(adresse(source, z, x, y), { signal });
  if (reponse.status === 404) return null;
  if (!reponse.ok) throw new Error(`${source.nom} : HTTP ${reponse.status}`);
  const image = await createImageBitmap(await reponse.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
  const toile = new OffscreenCanvas(image.width, image.height);
  const contexte = toile.getContext('2d', { willReadFrequently: true, colorSpace: 'srgb' });
  contexte.drawImage(image, 0, 0);
  image.close();
  return { largeur: toile.width, hauteur: toile.height, donnees: contexte.getImageData(0, 0, toile.width, toile.height).data };
}

// Source retenue : celle imposée par l'adresse, sinon Mapterhorn si une tuile sous `[lng, lat]` se lit, sinon AWS ; erreur si aucune.
async function choisirSourceMnt([lng, lat]) {
  const impose = new URLSearchParams(location.search).get('mnt');
  if (SOURCES_MNT[impose]) return SOURCES_MNT[impose];
  const t = positionTuile(lng, lat, 10);
  try {
    await lireTuile(SOURCES_MNT.mapterhorn, t.z, t.x, t.y);
    return SOURCES_MNT.mapterhorn;
  } catch (erreur) {
    signaler(`Relief Mapterhorn indisponible (${erreur.message}) : relief AWS utilisé.`);
  }
  await lireTuile(SOURCES_MNT.aws, t.z, t.x, t.y);
  return SOURCES_MNT.aws;
}

// Source de la page, choisie une seule fois (fonds Relief et Pente, terrain 3D) ; un échec n'est pas retenu : l'essai suivant recommence.
let choix = null;
export function sourceMnt(position) {
  choix ??= choisirSourceMnt(position).catch((erreur) => { choix = null; throw erreur; });
  return choix;
}

// Source `raster-dem` de la carte (une par usage : MapLibre déconseille de partager celle du terrain avec un ombrage).
export function ajouterSourceMnt(carte, id, source) {
  if (carte.getSource(id)) return;
  carte.addSource(id, { type: 'raster-dem', tiles: [source.tuiles], encoding: 'terrarium', tileSize: source.taille, maxzoom: source.max,
    attribution: source.attribution });
}

// Altitude du MNT (m) sous chaque point [lng, lat] (ou null) ; hauteurs au-dessus du sol (m) : zoom des tuiles lues.
export const altitudesMnt = (source, points, hauteurs) => echantillonner(points, hauteurs, source.max, (z, x, y) => lireTuile(source, z, x, y));

// Terrain 3D, avec son attribution ; retiré en 2D (source comprise : son attribution ne reste pas).
export function activerRelief(carte, source, exageration) {
  ajouterSourceMnt(carte, ID_TERRAIN, source);
  carte.setTerrain({ source: ID_TERRAIN, exaggeration: exageration });
}

export const reglerRelief = (carte, exageration) => carte.setTerrain({ source: ID_TERRAIN, exaggeration: exageration });

export function retirerRelief(carte) {
  carte.setTerrain(null);
  if (carte.getSource(ID_TERRAIN)) carte.removeSource(ID_TERRAIN);
}
