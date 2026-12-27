// Couche personnalisée MapLibre (WebGL) de la vue 3D : trace en ruban à son altitude, halo, rideaux unis jusqu'au sol, point suivi.
// Générique : elle dessine les tampons qu'on lui donne (donnees/geometrie-3d.js) ; la page décide quoi y mettre (rendu/vol-3d.js).
// Le relief de MapLibre partage la profondeur : il cache ce qui passe derrière lui. Carte à plat (Mercator) seulement.
import { FLOTTANTS_LIGNE, FLOTTANTS_RIDEAU } from '../donnees/geometrie-3d.js';
import { matriceModele, projeterTous } from '../donnees/projection-3d.js';
import { LIGNE_FS, LIGNE_VS, POINT_FS, POINT_VS, RIDEAU_VS, UNI_FS } from './shaders-3d.js';

// Symbologie de la 2D (rendu/vol-carte.js) : halo blanc de 8 px à 0,9, trace de 4,5 px ; point suivi de 6 px cerclé de 2,5 px.
const HALO = { largeur: 8, teinte: [1, 1, 1, 0.9] };
const TRACE = { largeur: 4.5 };
const POINT = { rayon: 8.5, bord: 2.5 };
const COINS_POINT = new Float32Array([-1, -1, 1, -1, 1, 1, -1, -1, 1, 1, -1, 1]);

function programme(gl, sourceSommets, sourceFragments) {
  const compiler = (type, source) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(`Shader de la vue 3D : ${gl.getShaderInfoLog(s)}`);
    return s;
  };
  const p = gl.createProgram();
  const shaders = [compiler(gl.VERTEX_SHADER, sourceSommets), compiler(gl.FRAGMENT_SHADER, sourceFragments)];
  shaders.forEach((s) => gl.attachShader(p, s));
  gl.linkProgram(p);
  shaders.forEach((s) => gl.deleteShader(s));
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(`Programme de la vue 3D : ${gl.getProgramInfoLog(p)}`);
  const lieux = {};
  for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_ATTRIBUTES); i++) { const n = gl.getActiveAttrib(p, i).name; lieux[n] = gl.getAttribLocation(p, n); }
  for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const n = gl.getActiveUniform(p, i).name; lieux[n] = gl.getUniformLocation(p, n); }
  return { p, lieux };
}

export class CoucheTrace3D {
  // couleurRideau : [r, g, b, alpha] dans [0, 1].
  constructor(id, couleurRideau) {
    this.id = id;
    this.type = 'custom';
    this.renderingMode = '3d';
    this.couleurRideau = couleurRideau;
    this.exageration = 1;
    this.donnees = null;        // { origine, points, ligne, couleurs, rideau }
    this.curseur = null;        // indice du point suivi
    this.matrice = null;        // dernière matrice dessinée (projection à l'écran pour le survol)
    this.gl = null;
  }

  // Géométrie complète (nouveau vol) : origine, points (Float64Array n × 3), tampons de la trace, des couleurs et des rideaux (ou null).
  definir(donnees) {
    this.donnees = donnees;
    if (this.gl) this.televerser();
  }

  colorer(couleurs) {
    this.donnees.couleurs = couleurs;
    if (this.gl) this.remplir(this.tampons.couleurs, couleurs);
    this.carte?.triggerRepaint();
  }

  regler(exageration) {
    this.exageration = exageration;
    this.carte?.triggerRepaint();
  }

  placerCurseur(indice) {
    this.curseur = indice;
    this.carte?.triggerRepaint();
  }

  // Points du vol à l'écran (pixels CSS) selon la dernière image dessinée ; null tant que rien n'est dessiné.
  ecran() {
    if (!this.matrice || !this.donnees) return null;
    const toile = this.carte.getCanvas();
    return projeterTous(this.donnees.points, this.matrice, this.exageration, toile.clientWidth, toile.clientHeight);
  }

  onAdd(carte, gl) {
    this.carte = carte;
    this.gl = gl;
    this.programmes = { ligne: programme(gl, LIGNE_VS, LIGNE_FS), uni: programme(gl, RIDEAU_VS, UNI_FS), point: programme(gl, POINT_VS, POINT_FS) };
    this.tampons = { ligne: gl.createBuffer(), couleurs: gl.createBuffer(), rideau: gl.createBuffer(), point: gl.createBuffer() };
    this.remplir(this.tampons.point, COINS_POINT);
    if (this.donnees) this.televerser();
  }

  onRemove(_carte, gl) {
    Object.values(this.tampons ?? {}).forEach((t) => gl.deleteBuffer(t));
    Object.values(this.programmes ?? {}).forEach(({ p }) => gl.deleteProgram(p));
    this.programmes = this.tampons = null;
    this.gl = null;
    this.matrice = null;
  }

  remplir(tampon, donnees) {
    this.gl.bindBuffer(this.gl.ARRAY_BUFFER, tampon);
    this.gl.bufferData(this.gl.ARRAY_BUFFER, donnees, this.gl.STATIC_DRAW);
  }

  televerser() {
    const { ligne, couleurs, rideau } = this.donnees;
    this.remplir(this.tampons.ligne, ligne);
    this.remplir(this.tampons.couleurs, couleurs);
    if (rideau) this.remplir(this.tampons.rideau, rideau);
  }

  // Attributs flottants d'un tampon : [[nom, taille, décalage en flottants]] ; rend la liste des emplacements activés.
  attributs(lieux, tampon, foulee, liste) {
    const gl = this.gl, actives = [];
    gl.bindBuffer(gl.ARRAY_BUFFER, tampon);
    for (const [nom, taille, decalage] of liste) {
      const lieu = lieux[nom];
      gl.enableVertexAttribArray(lieu);
      gl.vertexAttribPointer(lieu, taille, gl.FLOAT, false, foulee * 4, decalage * 4);
      actives.push(lieu);
    }
    return actives;
  }

  render(gl, args) {
    if (!this.donnees || !this.programmes) return;      // onAdd en échec : l'erreur est déjà signalée une fois
    this.matrice = matriceModele(args.defaultProjectionData.mainMatrix, this.donnees.origine);
    const matrice = new Float32Array(this.matrice);
    const ecran = [gl.drawingBufferWidth, gl.drawingBufferHeight];
    const pixel = gl.drawingBufferWidth / this.carte.getCanvas().clientWidth;      // pixels de l'écran par pixel CSS
    const actives = [];
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.disable(gl.CULL_FACE);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    // halo (testé contre le relief, sans écrire la profondeur : la trace passe toujours dessus), puis trace, qui l'écrit ; puis les rideaux,
    // transparents, qui ne l'écrivent pas (la trace reste visible à travers)
    const { p: pl, lieux: l } = this.programmes.ligne;
    gl.useProgram(pl);
    gl.uniformMatrix4fv(l.u_matrice, false, matrice);
    gl.uniform1f(l.u_k, this.exageration);
    gl.uniform2fv(l.u_ecran, ecran);
    actives.push(...this.attributs(l, this.tampons.ligne, FLOTTANTS_LIGNE, [['a_pos', 3, 0], ['a_autre', 3, 3], ['a_coin', 2, 6]]));
    actives.push(...this.attributs(l, this.tampons.couleurs, 3, [['a_couleur', 3, 0]]));
    const sommets = this.donnees.ligne.length / FLOTTANTS_LIGNE;
    for (const [trait, unie] of [[HALO, 1], [TRACE, 0]]) {
      gl.depthMask(trait === TRACE);
      gl.uniform1f(l.u_demi_largeur, (trait.largeur / 2) * pixel);
      gl.uniform4fv(l.u_teinte, trait.teinte ?? [0, 0, 0, 1]);
      gl.uniform1f(l.u_unie, unie);
      gl.drawArrays(gl.TRIANGLES, 0, sommets);
    }
    actives.splice(0).forEach((lieu) => gl.disableVertexAttribArray(lieu));

    if (this.curseur !== null && this.curseur !== undefined && !Number.isNaN(this.donnees.points[3 * this.curseur + 2])) {
      const { p: pp, lieux: lp } = this.programmes.point;
      gl.useProgram(pp);
      gl.uniformMatrix4fv(lp.u_matrice, false, matrice);
      gl.uniform1f(lp.u_k, this.exageration);
      gl.uniform3fv(lp.u_point, this.donnees.points.slice(3 * this.curseur, 3 * this.curseur + 3));
      gl.uniform2fv(lp.u_ecran, ecran);
      gl.uniform1f(lp.u_rayon, POINT.rayon * pixel);
      gl.uniform1f(lp.u_bord, POINT.bord / POINT.rayon);
      actives.push(...this.attributs(lp, this.tampons.point, 2, [['a_coin', 2, 0]]));
      gl.drawArrays(gl.TRIANGLES, 0, 6);
      actives.splice(0).forEach((lieu) => gl.disableVertexAttribArray(lieu));
    }

    if (this.donnees.rideau) {
      const { p: pr, lieux: lr } = this.programmes.uni;
      gl.useProgram(pr);
      gl.uniformMatrix4fv(lr.u_matrice, false, matrice);
      gl.uniform1f(lr.u_k, this.exageration);
      gl.uniform4fv(lr.u_teinte, this.couleurRideau);
      actives.push(...this.attributs(lr, this.tampons.rideau, FLOTTANTS_RIDEAU, [['a_pos', 3, 0]]));
      gl.depthMask(false);
      gl.drawArrays(gl.TRIANGLES, 0, this.donnees.rideau.length / FLOTTANTS_RIDEAU);
      gl.depthMask(true);
      actives.splice(0).forEach((lieu) => gl.disableVertexAttribArray(lieu));
    }
  }
}
