// Altitude du terrain survolé, déduite de deux mesures du simulateur : altitude (au-dessus de la mer) moins hauteur au-dessus du sol.
// Au sol, c'est le terrain plus la hauteur du centre de gravité de l'avion (quelques pieds). Une mesure absente donne une valeur absente.
export function terrain(altitudes, hauteurs) {
  return altitudes.map((a, i) => {
    const h = hauteurs?.[i];
    return a === null || a === undefined || h === null || h === undefined ? null : a - h;
  });
}
