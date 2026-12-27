// Pictogrammes au trait (grille 24 × 24, couleur du texte).
const TRACES = {
  avion: 'M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z',
  decollage: 'M3 19h18M4 14l15-5.5-1.2-2.7L4 9.5',
  atterrissage: 'M3 19h18M4 6l14 5 1.2 2.7L8 12',
  distance: 'M3.5 15.5l12-12 5 5-12 12zM7.5 11.5l2 2M10.5 8.5l2 2M13.5 5.5l2 2',
  montagne: 'M3 19l6.5-11 4 6.5 2.5-3.5L21 19z',
  pente: 'M4 6v12h16L4 6zM8 18v-2.5',
  vitesse: 'M4.3 17.5a8.6 8.6 0 1 1 15.4 0M12 15.2l4.3-5.6M12 17.5a2.3 2.3 0 1 0 0-4.6 2.3 2.3 0 0 0 0 4.6z',
  fermer: 'M6 6l12 12M18 6L6 18',
  chevron: 'M6 9l6 6 6-6',
  trace: 'M3 17c3-7 5.5 2 9-4.5s5-6.5 9-5',
  hauteur: 'M3 20h18M12 17V6M8 10l4-4 4 4',
  tauxv: 'M8 20V6M4 10l4-4 4 4M16 4v14M12 14l4 4 4-4',
  force: 'M16 9.5a4.5 4.5 0 1 0 0 5M16 8v9.5a3.5 3.5 0 0 1-3.5 3.5H9',
  retablir: 'M4 12a8 8 0 1 0 2.4-5.7M4 4v4.5h4.5',
  revenir: 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M12 10.5v3M10.5 12h3',
  retenir: 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M9 12l2 2 4-4',
  temps: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3.5 2',
  sync: 'M9 15l6-6M10.5 6.5l1.8-1.8a4 4 0 0 1 5.7 5.7l-1.8 1.8M13.5 17.5l-1.8 1.8a4 4 0 0 1-5.7-5.7l1.8-1.8',
  stats: 'M5 20V10M12 20V4M19 20v-7',
  roue: 'M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM19.4 13a7.6 7.6 0 0 0 0-2l2-1.6-2-3.4-2.4 1a7.4 7.4 0 0 0-1.7-1L15 3.5h-4l-.4 2.5a7.4 7.4 0 0 0-1.7 1l-2.4-1-2 3.4 2 1.6a7.6 7.6 0 0 0 0 2l-2 1.6 2 3.4 2.4-1a7.4 7.4 0 0 0 1.7 1l.4 2.5h4l.4-2.5a7.4 7.4 0 0 0 1.7-1l2.4 1 2-3.4z',
  carte: 'M9 4L3 6.5V20l6-2.5 6 2.5 6-2.5V4l-6 2.5zM9 4v13.5M15 6.5V20',
  planete: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3.5 9h17M3.5 15h17M12 3c-2.4 2.5-3.6 5.5-3.6 9s1.2 6.5 3.6 9c2.4-2.5 3.6-5.5 3.6-9S14.4 5.5 12 3z',
  externe: 'M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5',
};

export function picto(nom) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const trace = document.createElementNS(ns, 'path');
  trace.setAttribute('d', TRACES[nom]);
  svg.append(trace);
  return svg;
}
