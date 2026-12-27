// Diagrammes SVG du tableau de bord (barres horizontales, nuage de points) avec l'info-bulle commune. Les teintes viennent du style du site.
import { svg } from '../noyau/dom.js';
import { echelle } from '../donnees/echelle.js';
import { cacherInfobulle, montrerInfobulle } from '../gestes/zone-graphique.js';

// Info-bulle commune à tous les graphiques du tableau de bord (zone-graphique.js) : pastille de couleur, nom, valeur.
const montrer = (evenement, titre, lignes, couleur) => montrerInfobulle(titre, lignes.map(([cle, valeur]) => [couleur, cle, valeur]), evenement);
const cacher = cacherInfobulle;

// Le dessin est fait à la largeur réelle du conteneur (1 unité = 1 pixel) : les textes gardent leur taille quelle que soit la carte.
function cadre(hauteur, largeur) {
  return svg('svg', { class: 'diagramme', viewBox: `0 0 ${largeur} ${hauteur}`, role: 'img' });
}

// Barres horizontales : donnees = [{ libelle, valeur, couleur, titre, lignes }] ; la plus grande barre occupe toute la largeur.
export function barresHorizontales(conteneur, { donnees, largeur = 560, formatValeur = String }) {
  const ligneH = 30, g = { gauche: 92, droite: 60, haut: 4 };
  const hauteur = g.haut + donnees.length * ligneH + 4;
  const racine = cadre(hauteur, largeur);
  const max = Math.max(...donnees.map((d) => d.valeur), 1);
  donnees.forEach((d, i) => {
    const y = g.haut + i * ligneH;
    const longueur = ((largeur - g.gauche - g.droite) * d.valeur) / max;
    const rect = svg('rect', { class: 'barre', x: g.gauche, y: y + 5, width: Math.max(d.valeur > 0 ? 3 : 0, longueur), height: ligneH - 12, rx: 3, fill: d.couleur });
    const zone = svg('rect', { x: 0, y, width: largeur, height: ligneH, fill: 'transparent' });
    zone.addEventListener('pointerenter', () => { racine.classList.add('survol'); rect.classList.add('active'); });
    zone.addEventListener('pointermove', (ev) => montrer(ev, d.titre ?? d.libelle, d.lignes ?? [], d.couleur));
    zone.addEventListener('pointerleave', () => { racine.classList.remove('survol'); rect.classList.remove('active'); cacher(); });
    racine.append(svg('text', { x: g.gauche - 8, y: y + ligneH / 2 + 4, 'text-anchor': 'end' }, d.libelle), rect,
      svg('text', { class: 'valeur', x: g.gauche + Math.max(3, longueur) + 8, y: y + ligneH / 2 + 4 }, formatValeur(d.valeur)), zone);
  });
  conteneur.replaceChildren(racine);
}

// Nuage de points dans le temps. points = [{ t, valeur, couleur, titre, lignes, ouvrir }] ; bandes = [{ de, a, couleur, libelle }]
// (en valeur) ; la valeur croît vers le bas : les atterrissages doux sont en haut.
export function nuage(conteneur, { points, largeur = 560, bandes = [], hauteur = 260, formatX = String, formatY = String }) {
  const g = { gauche: 48, droite: 74, haut: 12, bas: 26 };
  const racine = cadre(hauteur, largeur);
  const max = Math.max(...points.map((p) => p.valeur), ...bandes.filter((b) => b.a !== Infinity).map((b) => b.a)) * 1.08;
  let debut = Math.min(...points.map((p) => p.t)), fin = Math.max(...points.map((p) => p.t));
  if (fin - debut < 3600_000) { const m = (debut + fin) / 2; debut = m - 1800_000; fin = m + 1800_000; }
  const marge = (fin - debut) * 0.04;
  debut -= marge; fin += marge;
  const x = (t) => g.gauche + ((t - debut) / (fin - debut)) * (largeur - g.gauche - g.droite);
  const y = (v) => g.haut + (v / max) * (hauteur - g.haut - g.bas);
  for (const b of bandes) {
    const haut = y(Math.min(b.de, max)), bas = y(Math.min(b.a, max));
    if (bas <= haut) continue;
    racine.append(svg('rect', { x: g.gauche, y: haut, width: largeur - g.gauche - g.droite, height: bas - haut, fill: b.couleur, 'fill-opacity': 0.09 }),
      svg('text', { x: largeur - g.droite + 6, y: (haut + bas) / 2 + 4 }, b.libelle));
  }
  const e = echelle(0, max, 5);
  for (const t of e.graduations.filter((v) => v <= max)) {
    racine.append(svg('line', { class: 'grille', x1: g.gauche, x2: largeur - g.droite, y1: y(t), y2: y(t) }), svg('text', { x: g.gauche - 6, y: y(t) + 4, 'text-anchor': 'end' }, formatY(t)));
  }
  const nb = 5;
  for (let i = 0; i < nb; i++) {
    const t = debut + ((fin - debut) * i) / (nb - 1);
    racine.append(svg('text', { x: x(t), y: hauteur - 8, 'text-anchor': i === 0 ? 'start' : i === nb - 1 ? 'end' : 'middle' }, formatX(t, fin - debut)));
  }
  racine.append(svg('line', { class: 'axe', x1: g.gauche, x2: largeur - g.droite, y1: hauteur - g.bas, y2: hauteur - g.bas }));
  for (const p of points) {
    const cercle = svg('circle', { class: 'point', cx: x(p.t), cy: y(p.valeur), r: 5, fill: p.couleur, style: p.ouvrir ? 'cursor:pointer' : null });
    cercle.addEventListener('pointermove', (ev) => montrer(ev, p.titre, p.lignes ?? [], p.couleur));
    cercle.addEventListener('pointerleave', cacher);
    if (p.ouvrir) cercle.addEventListener('click', p.ouvrir);
    racine.append(cercle);
  }
  conteneur.replaceChildren(racine);
}
