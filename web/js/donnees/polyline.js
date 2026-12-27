// Polyligne encodée (format Google, 1e-5 degré) → morceaux de coordonnées [longitude, latitude].
// Les morceaux sont séparés par une espace (coupure de la trace au-delà de 500 m, côté serveur).
function decoderMorceau(texte) {
  const points = [];
  let index = 0, lat = 0, lng = 0;
  while (index < texte.length) {
    for (let axe = 0; axe < 2; axe++) {
      let decalage = 0, resultat = 0, octet;
      do {
        octet = texte.charCodeAt(index++) - 63;
        resultat |= (octet & 0x1f) << decalage;
        decalage += 5;
      } while (octet >= 0x20);
      const ecart = resultat & 1 ? ~(resultat >> 1) : resultat >> 1;
      if (axe === 0) lat += ecart; else lng += ecart;
    }
    points.push([lng / 1e5, lat / 1e5]);
  }
  return points;
}

export const decoder = (texte) => texte.split(' ').map(decoderMorceau);
