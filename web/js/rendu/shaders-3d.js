// Shaders de la vue 3D d'un vol (GLSL ES 1.00, WebGL 1 et 2) : ruban de la trace en largeur d'écran, rideau uni, point suivi.
// Positions : Mercator relatif à l'origine du vol ; l'altitude (z) est multipliée par l'exagération `u_k`, comme le relief de MapLibre.
// Couleurs en sortie prémultipliées par l'alpha (mélange de MapLibre : ONE, ONE_MINUS_SRC_ALPHA).

// Ruban : chaque sommet connaît son bout et l'autre bout du segment ; il est écarté de `u_demi_largeur` pixels de l'axe (côté) et prolongé
// d'autant au-delà de son bout (les segments se recouvrent aux jonctions, sans jour).
export const LIGNE_VS = `
attribute vec3 a_pos;
attribute vec3 a_autre;
attribute vec2 a_coin;
attribute vec3 a_couleur;
uniform mat4 u_matrice;
uniform float u_k;
uniform vec2 u_ecran;
uniform float u_demi_largeur;
varying vec3 v_couleur;
void main() {
  vec4 p = u_matrice * vec4(a_pos.xy, a_pos.z * u_k, 1.0);
  vec4 q = u_matrice * vec4(a_autre.xy, a_autre.z * u_k, 1.0);
  v_couleur = a_couleur;
  if (p.w <= 0.0 || q.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }   // derrière la caméra : hors du champ
  vec2 demi = u_ecran * 0.5;
  vec2 d = (q.xy / q.w - p.xy / p.w) * demi;
  float l = length(d);
  d = (l > 0.0 ? d / l : vec2(1.0, 0.0)) * -a_coin.y;       // sens du segment, du début vers la fin
  vec2 decalage = (vec2(-d.y, d.x) * a_coin.x + d * a_coin.y) * u_demi_largeur;
  gl_Position = p + vec4(decalage / demi * p.w, 0.0, 0.0);
}`;

// u_unie = 1 : teinte unie (halo blanc) ; 0 : couleur du sommet (coloration de la trace).
export const LIGNE_FS = `
precision mediump float;
uniform vec4 u_teinte;
uniform float u_unie;
varying vec3 v_couleur;
void main() {
  vec3 c = mix(v_couleur, u_teinte.rgb, u_unie);
  gl_FragColor = vec4(c * u_teinte.a, u_teinte.a);
}`;

export const RIDEAU_VS = `
attribute vec3 a_pos;
uniform mat4 u_matrice;
uniform float u_k;
void main() {
  gl_Position = u_matrice * vec4(a_pos.xy, a_pos.z * u_k, 1.0);
}`;

export const UNI_FS = `
precision mediump float;
uniform vec4 u_teinte;
void main() {
  gl_FragColor = vec4(u_teinte.rgb * u_teinte.a, u_teinte.a);
}`;

// Point suivi : carré de côté 2 × u_rayon pixels autour du point, découpé en disque blanc cerclé de sombre (comme la 2D). Aucun uniforme
// commun aux deux shaders (leurs précisions par défaut diffèrent : WebGL refuserait de les lier) ; u_bord : épaisseur du cercle / rayon.
export const POINT_VS = `
attribute vec2 a_coin;
uniform mat4 u_matrice;
uniform float u_k;
uniform vec3 u_point;
uniform vec2 u_ecran;
uniform float u_rayon;
varying vec2 v_coin;
void main() {
  vec4 p = u_matrice * vec4(u_point.xy, u_point.z * u_k, 1.0);
  v_coin = a_coin;
  gl_Position = p + vec4(a_coin * u_rayon / (u_ecran * 0.5) * p.w, 0.0, 0.0);
}`;

export const POINT_FS = `
precision mediump float;
uniform float u_bord;
varying vec2 v_coin;
void main() {
  float d = length(v_coin);
  if (d > 1.0) discard;
  gl_FragColor = d > 1.0 - u_bord ? vec4(0.122, 0.169, 0.145, 1.0) : vec4(1.0);
}`;
