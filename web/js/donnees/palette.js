// Couleurs : dégradé « jet » (bleu → rouge) pour colorer une trace selon une mesure.
const borne = (x) => Math.min(1, Math.max(0, x));
const hex = (v) => Math.round(255 * borne(v)).toString(16).padStart(2, '0');

// t dans [0, 1] → « #rrggbb » ; hors de [0, 1] ou illisible : gris neutre.
export function jet(t) {
  if (typeof t !== 'number' || !Number.isFinite(t)) return '#9aa3ad';
  const x = borne(t);
  const r = 1.5 - Math.abs(4 * x - 3), g = 1.5 - Math.abs(4 * x - 2), b = 1.5 - Math.abs(4 * x - 1);
  return `#${hex(r)}${hex(g)}${hex(b)}`;
}

// Valeur dans [min, max] → couleur ; la plage dégénérée donne le milieu de l'échelle.
export function couleurEchelle(valeur, min, max) {
  if (typeof valeur !== 'number' || !Number.isFinite(valeur)) return jet(NaN);
  return jet(max > min ? (valeur - min) / (max - min) : 0.5);
}
