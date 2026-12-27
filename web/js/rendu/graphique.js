// Graphique sur canvas : un ou plusieurs panneaux empilés qui partagent l'axe des abscisses (le temps, ou la distance parcourue). Dans un
// panneau, chaque série a sa propre échelle (comme le profil de tracker) : la première série active donne l'axe de gauche, la deuxième
// l'axe de droite. Sert au profil d'un vol (zoom à la molette ou au pincement, glisser pour se déplacer, courbes lissées) et au détail
// d'un contact (fenêtre de ±4 s, à pleine cadence, sans lissage).
import { echelle, etendue, graduationsTemps, indiceProche } from '../donnees/echelle.js';

const ESPACE = { gauche: 58, droite: 58, haut: 6, bas: 24, entre: 10, phases: 10 };

function couleurs() {
  const style = getComputedStyle(document.documentElement);
  const lire = (nom, defaut) => style.getPropertyValue(nom).trim() || defaut;
  return { encre: lire('--encre', '#1f2328'), sourdine: lire('--sourdine', '#5f6670'), courbe: lire('--courbe', '#e3e6eb'), carte: lire('--carte', '#fff') };
}

const APLAT = 'rgb(134 142 150 / 0.32)';     // terrain : le gris de l'altitude du profil de tracker

const TOLERANCE_APPUI = 5;      // px : en deçà, un appui est un appui (bulle), au-delà un glissement (comme tracker)

export class GraphiqueTemps {
  /**
   * conteneur : élément .toile (le canvas et l'info-bulle y sont créés)
   * options : { colonnes, panneaux: [{ titre, series: [{ cle, nom, couleur, format, remplir, aplat, echelleAvec, palier, min, max, zero }], zones: [{ de, a, couleur }],
   *             poids }], phases: [{ de, a, couleur, libelle }], pauses: [{ de, a }], marqueurs: [{ t, libelle, couleur }],
   *             formatTemps, zoom, onSurvol(indice|null), contenuInfo(indice) → élément de l'info-bulle (sinon contenu par défaut),
   *             abscisse (valeurs croissantes, une par mesure ; par défaut colonnes.t), graduer(debut, fin, n) → { marques },
   *             largeurMin (plus petite largeur de vue), lisser (courbes lissées comme tracker, tracées sans angles et sans point au curseur), onDomaine(a, b) : indices de la portion
   *             affichée après un zoom ou un déplacement de l'utilisateur }
   * Phases, pauses, zones et marqueurs sont donnés dans l'unité de l'abscisse.
   */
  constructor(conteneur, options) {
    this.conteneur = conteneur;
    this.o = { zoom: false, lisser: false, phases: [], pauses: [], marqueurs: [], formatTemps: (t) => String(Math.round(t / 1000)),
      graduer: graduationsTemps, largeurMin: 5000, ...options };
    this.o.graduer ??= graduationsTemps;                        // une option passée « undefined » garde la valeur par défaut
    this.canvas = document.createElement('canvas');
    this.info = document.createElement('div');
    this.info.className = 'info-profil';
    this.info.hidden = true;
    conteneur.replaceChildren(this.canvas, this.info);
    this.t = this.o.abscisse ?? this.o.colonnes.t;          // abscisse de chaque mesure (temps ou distance)
    this.complet = { debut: this.o.debut ?? this.t[0] ?? 0, fin: this.o.fin ?? this.t.at(-1) ?? 1 };
    if (this.complet.fin <= this.complet.debut) this.complet.fin = this.complet.debut + 1;
    this.vue = { ...this.complet };
    this.curseurT = null;
    this.echelles = new Map();
    this.#brancher();
    this.observateur = new ResizeObserver(() => this.redessiner());
    this.observateur.observe(conteneur);
  }

  definirPanneaux(panneaux) { this.o.panneaux = panneaux; this.echelles.clear(); this.redessiner(); }
  definirMarqueurs(marqueurs) { this.o.marqueurs = marqueurs; this.redessiner(); }

  // --- géométrie -----------------------------------------------------------------------------------------------
  #zone() {
    const w = this.largeur, h = this.hauteur;
    const gauche = ESPACE.gauche, droite = w - ESPACE.droite;
    const haut = ESPACE.haut + (this.o.phases.length ? ESPACE.phases + 4 : 0), bas = h - ESPACE.bas;
    return { gauche, droite, haut, bas, w: Math.max(10, droite - gauche), h: Math.max(10, bas - haut) };
  }
  #x(t, z) { return z.gauche + ((t - this.vue.debut) / (this.vue.fin - this.vue.debut)) * z.w; }
  #t(x, z) { return this.vue.debut + ((x - z.gauche) / z.w) * (this.vue.fin - this.vue.debut); }

  #panneaux(z) {
    const poids = this.o.panneaux.map((p) => p.poids ?? 1);
    const total = poids.reduce((a, b) => a + b, 0), vide = ESPACE.entre * (poids.length - 1);
    let y = z.haut;
    return this.o.panneaux.map((p, i) => {
      const h = ((z.h - vide) * poids[i]) / total;
      const zone = { ...p, haut: y, bas: y + h, h };
      y += h + ESPACE.entre;
      return zone;
    });
  }

  // `echelleAvec` : séries qui partagent la même échelle (altitude et terrain : l'écart entre les deux courbes se lit alors directement)
  #echelleSerie(s) {
    const avec = s.echelleAvec ?? [s.cle];
    const cle = `${avec.join('+')}|${s.min}|${s.max}`;
    if (!this.echelles.has(cle)) {
      const e = etendue(avec.flatMap((k) => this.o.colonnes[k] ?? []));
      let min = s.min ?? e?.min ?? 0, max = s.max ?? e?.max ?? 1;
      if (s.zero && min > 0) min = 0;
      this.echelles.set(cle, echelle(min, max, 5));
    }
    return this.echelles.get(cle);
  }

  // --- dessin ----------------------------------------------------------------------------------------------------
  redessiner() {
    const dpr = window.devicePixelRatio || 1;
    this.largeur = this.conteneur.clientWidth - 12;
    this.hauteur = this.conteneur.clientHeight - 10;
    if (this.largeur < 50 || this.hauteur < 50) return;
    this.canvas.width = Math.round(this.largeur * dpr);
    this.canvas.height = Math.round(this.hauteur * dpr);
    this.canvas.style.width = `${this.largeur}px`;
    this.canvas.style.height = `${this.hauteur}px`;
    const c = this.canvas.getContext('2d');
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, this.largeur, this.hauteur);
    const couleur = couleurs();
    const z = this.#zone();
    const panneaux = this.#panneaux(z);
    c.font = '11px system-ui, sans-serif';
    this.#phases(c, z);
    for (const p of panneaux) this.#panneau(c, p, z, couleur);
    this.#axeTemps(c, z, couleur);
    this.#marqueurs(c, z, panneaux);
    this.#curseur(c, z, panneaux, couleur);
    this.dernier = { z, panneaux };
  }

  #phases(c, z) {
    if (!this.o.phases.length) return;
    const y = ESPACE.haut;
    for (const p of this.o.phases) {
      const x0 = Math.max(z.gauche, this.#x(p.de, z)), x1 = Math.min(z.droite, this.#x(p.a, z));
      if (x1 <= x0) continue;
      c.fillStyle = p.couleur;
      c.fillRect(x0, y, Math.max(1, x1 - x0), ESPACE.phases);
    }
  }

  #axeTemps(c, z, couleur) {
    c.fillStyle = couleur.sourdine;
    c.strokeStyle = couleur.courbe;
    c.textAlign = 'center';
    c.textBaseline = 'top';
    const { marques } = this.o.graduer(this.vue.debut, this.vue.fin, Math.max(3, Math.floor(z.w / 90)));
    for (const t of marques) c.fillText(this.o.formatTemps(t), this.#x(t, z), z.bas + 5);
    c.beginPath();
    c.moveTo(z.gauche, z.bas + 0.5);
    c.lineTo(z.droite, z.bas + 0.5);
    c.stroke();
  }

  #panneau(c, p, z, couleur) {
    // fond : pauses et zones
    for (const pause of this.o.pauses) {
      const x0 = Math.max(z.gauche, this.#x(pause.de, z)), x1 = Math.min(z.droite, this.#x(pause.a, z));
      if (x1 > x0) { c.fillStyle = 'rgb(134 142 150 / 0.22)'; c.fillRect(x0, p.haut, x1 - x0, p.h); }
    }
    for (const zone of p.zones ?? []) {
      const x0 = Math.max(z.gauche, this.#x(zone.de, z)), x1 = Math.min(z.droite, this.#x(zone.a, z));
      if (x1 > x0) { c.fillStyle = zone.couleur ?? 'rgb(28 126 214 / 0.14)'; c.fillRect(x0, p.haut, x1 - x0, p.h); }
    }
    const actives = p.series.filter((s) => (this.o.colonnes[s.cle] ?? []).some((v) => v !== null));
    // grille horizontale sur l'échelle de la première série, titre du panneau
    const premiere = actives[0];
    c.strokeStyle = couleur.courbe;
    c.lineWidth = 1;
    c.setLineDash([3, 5]);
    if (premiere) {
      const e = this.#echelleSerie(premiere);
      for (const g of e.graduations) {
        const y = p.bas - ((g - e.min) / (e.max - e.min)) * p.h;
        c.beginPath(); c.moveTo(z.gauche, y + 0.5); c.lineTo(z.droite, y + 0.5); c.stroke();
      }
    }
    c.setLineDash([]);
    c.strokeRect(z.gauche + 0.5, p.haut + 0.5, z.w, p.h);
    if (p.titre) { c.fillStyle = couleur.sourdine; c.textAlign = 'left'; c.textBaseline = 'top'; c.fillText(p.titre, z.gauche + 6, p.haut + 4); }
    // courbes ; seules les deux premières échelles à axe (s.axe !== false) ont un axe gradué, l'une à gauche, l'autre à droite (des séries de
    // même échelle n'en ont qu'un, celui de la première). Les aplats (terrain) sont dessinés d'abord, sous toutes les courbes.
    const cotes = new Map(), echellesVues = new Set();
    for (const s of actives) {
      const cle = (s.echelleAvec ?? [s.cle]).join('+');
      if (s.axe === false || echellesVues.has(cle) || echellesVues.size >= 2) continue;
      cotes.set(s, echellesVues.size === 0 ? 'gauche' : 'droite');
      echellesVues.add(cle);
    }
    [...actives.filter((s) => s.aplat), ...actives.filter((s) => !s.aplat)].forEach((s) => {
      const e = this.#echelleSerie(s);
      const y = (v) => p.bas - ((v - e.min) / (e.max - e.min)) * p.h;
      if (e.min < 0 && e.max > 0 && cotes.has(s)) {                 // ligne du zéro
        c.strokeStyle = couleur.sourdine; c.lineWidth = 1; c.beginPath();
        c.moveTo(z.gauche, y(0) + 0.5); c.lineTo(z.droite, y(0) + 0.5); c.stroke();
      }
      this.#courbe(c, s, p, z, y);
      if (cotes.has(s)) this.#axe(c, s, e, p, z, cotes.get(s), y);
    });
  }

  // Points à tracer, comme le profil de tracker : plusieurs mesures par pixel → moyenne par colonne de pixels puis lissage [1, 2, 3, 2, 1] ;
  // sinon lissage léger [1, 2, 1]. Une colonne dont toutes les mesures sont vides coupe la courbe. Sans lissage (ou palier) : les mesures telles quelles.
  #points(col, i0, i1, z, lisser) {
    const t = this.t;
    if (!lisser) {
      const bruts = [];
      for (let i = i0; i <= i1; i++) bruts.push([this.#x(t[i], z), col[i] ?? null, i]);
      return bruts;
    }
    let bruts, noyau;
    if (i1 - i0 + 1 > z.w) {
      const colonnes = Math.max(1, Math.ceil(z.w)) + 2;
      const sommes = new Float64Array(colonnes), valides = new Uint32Array(colonnes), presents = new Uint32Array(colonnes);
      for (let i = i0; i <= i1; i++) {
        const k = Math.min(colonnes - 1, Math.max(0, Math.floor(this.#x(t[i], z) - z.gauche) + 1));
        presents[k]++;
        const v = col[i];
        if (v !== null && v !== undefined) { sommes[k] += v; valides[k]++; }
      }
      bruts = [];
      for (let k = 0; k < colonnes; k++) if (presents[k]) bruts.push([z.gauche + k - 0.5, valides[k] ? sommes[k] / valides[k] : null]);
      noyau = [1, 2, 3, 2, 1];
    } else {
      bruts = [];
      for (let i = i0; i <= i1; i++) bruts.push([this.#x(t[i], z), col[i] ?? null]);
      noyau = [1, 2, 1];
    }
    const demi = (noyau.length - 1) / 2;
    return bruts.map(([px, v], k) => {
      if (v === null) return [px, null];
      let somme = 0, poids = 0;
      for (let j = -demi; j <= demi; j++) {
        const voisin = bruts[k + j]?.[1];
        if (voisin !== null && voisin !== undefined) { somme += voisin * noyau[j + demi]; poids += noyau[j + demi]; }
      }
      return [px, somme / poids];
    });
  }

  #courbe(c, s, p, z, y) {
    const col = this.o.colonnes[s.cle], t = this.t;
    const i0 = Math.max(0, indiceProche(t, this.vue.debut) - 1), i1 = Math.min(t.length - 1, indiceProche(t, this.vue.fin) + 1);
    const lisser = this.o.lisser && !s.palier;
    c.save();
    c.beginPath();
    c.rect(z.gauche, p.haut, z.w, p.h);
    c.clip();
    c.lineWidth = lisser ? 2.25 : 1.8;
    c.lineJoin = 'round';
    c.lineCap = 'round';
    c.strokeStyle = s.couleur;
    // un morceau par suite de valeurs ; chaque morceau d'une série remplie est refermé sur le bas du panneau
    const morceaux = [];
    let courant = null, precedent = null;
    for (const [px, v] of this.#points(col, i0, i1, z, lisser)) {
      if (v === null) { courant = null; precedent = null; continue; }
      if (!courant) { courant = []; morceaux.push(courant); }
      if (s.palier && precedent !== null) courant.push([px, y(precedent)]);
      courant.push([px, y(v)]);
      precedent = v;
    }
    if (s.aplat) {                 // terrain : aplat gris fermé sur le bas du panneau, sans trait (comme le profil de tracker)
      c.beginPath();
      for (const m of morceaux) {
        tracer(c, m, lisser);
        c.lineTo(m.at(-1)[0], p.bas); c.lineTo(m[0][0], p.bas); c.closePath();
      }
      c.fillStyle = APLAT; c.fill();
      c.restore();
      return;
    }
    c.beginPath();
    for (const m of morceaux) tracer(c, m, lisser);
    c.stroke();
    if (s.remplir) {
      c.beginPath();
      for (const m of morceaux) {
        tracer(c, m, lisser);
        c.lineTo(m.at(-1)[0], p.bas); c.lineTo(m[0][0], p.bas); c.closePath();
      }
      c.globalAlpha = 0.14; c.fillStyle = s.couleur; c.fill(); c.globalAlpha = 1;
    }
    c.restore();
  }

  #axe(c, s, e, p, z, cote, y) {
    c.fillStyle = s.couleur;
    c.textBaseline = 'middle';
    c.textAlign = cote === 'gauche' ? 'right' : 'left';
    const x = cote === 'gauche' ? z.gauche - 6 : z.droite + 6;
    for (const g of e.graduations) {
      const py = y(g);
      if (py < p.haut - 2 || py > p.bas + 2) continue;
      c.fillText(g.toLocaleString('fr-FR', { minimumFractionDigits: 0, maximumFractionDigits: e.decimales, useGrouping: false }).replace('-', '−'), x, py);
    }
    c.save();
    c.translate(cote === 'gauche' ? 10 : this.largeur - 10, (p.haut + p.bas) / 2);
    c.rotate(cote === 'gauche' ? -Math.PI / 2 : Math.PI / 2);
    c.textAlign = 'center'; c.textBaseline = 'middle';
    c.fillText(s.unite ?? s.nom, 0, 0);
    c.restore();
  }

  #marqueurs(c, z, panneaux) {
    c.textBaseline = 'top';
    for (const m of this.o.marqueurs) {
      const x = this.#x(m.t, z);
      if (x < z.gauche - 1 || x > z.droite + 1) continue;
      c.strokeStyle = m.couleur; c.lineWidth = 1.5; c.setLineDash([5, 4]);
      c.beginPath(); c.moveTo(x + 0.5, z.haut); c.lineTo(x + 0.5, z.bas); c.stroke();
      c.setLineDash([]);
      if (m.libelle) {
        c.fillStyle = m.couleur; c.textAlign = x > z.droite - 120 ? 'right' : 'left';
        c.fillText(m.libelle, x + (x > z.droite - 120 ? -4 : 4), panneaux.at(-1).bas - 14 - (m.niveau ?? 0) * 13);
      }
    }
  }

  #curseur(c, z, panneaux, couleur) {
    if (this.curseurT === null) return;
    const x = this.#x(this.curseurT, z);
    if (x < z.gauche || x > z.droite) return;
    c.strokeStyle = couleur.encre; c.lineWidth = 1; c.setLineDash([2, 3]);
    c.beginPath(); c.moveTo(x + 0.5, z.haut); c.lineTo(x + 0.5, z.bas); c.stroke();
    c.setLineDash([]);
    if (this.o.lisser) return;     // courbe lissée : la mesure brute tomberait à côté du trait, la ligne du curseur suffit
    const i = indiceProche(this.t, this.curseurT);
    for (const p of panneaux) {
      for (const s of p.series) {
        const v = this.o.colonnes[s.cle]?.[i];
        if (v === null || v === undefined) continue;
        const e = this.#echelleSerie(s);
        const y = p.bas - ((v - e.min) / (e.max - e.min)) * p.h;
        c.fillStyle = s.couleur; c.strokeStyle = couleur.carte; c.lineWidth = 2;
        c.beginPath(); c.arc(this.#x(this.t[i], z), y, 3.5, 0, 2 * Math.PI); c.fill(); c.stroke();
      }
    }
  }

  // --- curseur et info-bulle ----------------------------------------------------------------------------------
  // Comme tracker : la bulle suit le POINTEUR (14 px à sa droite, à sa gauche seulement si elle déborderait), à 8 px du haut ; elle disparaît dès
  // que la vue change (zoom, glissement). `bulle: false` place seulement le curseur (survol de la carte : la bulle est alors sur la carte).
  /** Curseur sur la mesure i (survol de la carte, appel du programme). */
  placerIndice(i, options) { this.placerCurseur(i === null ? null : this.t[i], options); }

  placerCurseur(t, { notifier = true, bulle = true, clientX = null } = {}) {
    this.curseurT = t;
    this.redessiner();
    if (t === null) { this.cacherInfo(); if (notifier) this.o.onSurvol?.(null); return; }
    const i = indiceProche(this.t, t);
    if (i < 0) return;
    if (bulle) this.#montrerInfo(i, clientX); else this.cacherInfo();
    if (notifier) this.o.onSurvol?.(i);
  }

  cacherInfo() { this.info.hidden = true; }

  #contenuParDefaut(i) {
    const contenu = document.createElement('div');
    const titre = document.createElement('p');
    titre.className = 'titre';
    titre.textContent = this.o.formatTemps(this.t[i]);   // abscisse de la mesure
    const liste = document.createElement('dl');
    liste.className = 'valeurs-bulle';
    for (const p of this.o.panneaux) {
      for (const s of p.series) {
        const v = this.o.colonnes[s.cle]?.[i];
        if (v === null || v === undefined) continue;
        const ligne = document.createElement('div');
        ligne.style.setProperty('--couleur', s.couleur);
        const dt = document.createElement('dt'), dd = document.createElement('dd');
        dt.textContent = s.nom; dd.textContent = s.format ? s.format(v) : String(v);
        ligne.append(dt, dd);
        liste.append(ligne);
      }
    }
    contenu.append(titre, liste);
    return contenu;
  }

  #montrerInfo(i, clientX) {
    this.info.replaceChildren(this.o.contenuInfo ? this.o.contenuInfo(i) : this.#contenuParDefaut(i));
    this.info.hidden = false;
    const cadre = this.conteneur.getBoundingClientRect();
    const ancre = clientX ?? cadre.left + this.#x(this.t[i], this.dernier.z);     // sans pointeur (appel du programme) : le point de donnée
    let gauche = ancre - cadre.left + 14;
    if (gauche + this.info.offsetWidth > cadre.width) gauche = ancre - cadre.left - this.info.offsetWidth - 14;
    this.info.style.left = `${Math.max(4, gauche)}px`;
    this.info.style.top = '8px';
  }

  // Gestes (repris du profil de tracker) : souris = survol qui montre la bulle ; doigt = un appui bref (moins de 5 px) montre la bulle, qui reste
  // jusqu'au prochain appui ou jusqu'à un changement de vue ; glisser déplace la vue au-delà de 5 px ; molette ou pincement à deux doigts : zoom
  // continu autour du pointeur (du milieu des doigts). Chaque changement de vue voulu par l'utilisateur est annoncé (onDomaine).
  #brancher() {
    const c = this.canvas;
    c.style.touchAction = this.o.zoom ? 'none' : 'pan-y';       // profil : le navigateur ne zoome ni ne défile la page sous les doigts
    const posX = (e) => e.clientX - c.getBoundingClientRect().left;
    const pointeurs = new Map();                                 // doigts posés : identifiant → abscisse locale
    let appui = null, glisse = null, pincement = null;
    const changerVue = (debut, fin) => { this.#fixerVue(debut, fin); this.cacherInfo(); this.redessiner(); this.#annoncerDomaine(); };
    c.addEventListener('pointermove', (e) => {
      if (!this.dernier) return;
      const z = this.dernier.z;
      if (pointeurs.has(e.pointerId)) pointeurs.set(e.pointerId, posX(e));
      if (pincement && pointeurs.size === 2) {
        const [p, q] = [...pointeurs.values()];
        const facteur = pincement.ecart / (Math.abs(p - q) || 1);
        const { debut, fin } = pincement.vue;
        changerVue(pincement.centre - (pincement.centre - debut) * facteur, pincement.centre + (fin - pincement.centre) * facteur);
        return;
      }
      if (appui && !glisse && this.o.zoom && Math.abs(e.clientX - appui.clientX) > TOLERANCE_APPUI
          && (this.vue.fin - this.vue.debut) < (this.complet.fin - this.complet.debut) - 1e-9) {
        glisse = appui;
        this.conteneur.classList.add('glisse');
      }
      if (glisse) {
        const dt = ((glisse.x - posX(e)) / z.w) * (glisse.vue.fin - glisse.vue.debut);
        changerVue(glisse.vue.debut + dt, glisse.vue.fin + dt);
        return;
      }
      if (e.pointerType !== 'mouse' || appui) return;     // le survol est celui de la souris ; le doigt passe par l'appui
      const x = posX(e);
      if (x < z.gauche || x > z.droite) return;
      this.placerCurseur(this.#t(x, z), { clientX: e.clientX });
    });
    c.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse' && !glisse) this.placerCurseur(null); });
    c.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      pointeurs.set(e.pointerId, posX(e));
      c.setPointerCapture(e.pointerId);
      if (pointeurs.size === 2 && this.o.zoom && this.dernier) {             // deuxième doigt : pincement (plus d'appui ni de glissement)
        const [p, q] = [...pointeurs.values()];
        pincement = { ecart: Math.abs(p - q) || 1, vue: { ...this.vue }, centre: this.#t((p + q) / 2, this.dernier.z) };
        appui = null; glisse = null;
        this.conteneur.classList.remove('glisse');
        return;
      }
      appui = { x: posX(e), clientX: e.clientX, vue: { ...this.vue } };
    });
    const finir = (e) => {
      pointeurs.delete(e.pointerId);
      if (pincement) { if (pointeurs.size < 2) pincement = null; appui = null; return; }   // fin d'un pincement : ni bulle ni glissement
      const etaitGlisse = Boolean(glisse);
      glisse = null;
      this.conteneur.classList.remove('glisse');
      if (appui && !etaitGlisse && e.type === 'pointerup' && e.pointerType !== 'mouse' && this.dernier) {     // appui bref au doigt : bulle épinglée
        const x = posX(e), z = this.dernier.z;
        if (x >= z.gauche && x <= z.droite) this.placerCurseur(this.#t(x, z), { clientX: e.clientX });
      }
      appui = null;
    };
    c.addEventListener('pointerup', finir);
    c.addEventListener('pointercancel', finir);
    if (this.o.zoom) {
      c.addEventListener('wheel', (e) => {
        e.preventDefault();
        const t = this.#t(posX(e), this.dernier.z);
        const facteur = 1.0015 ** e.deltaY;                       // continu, comme tracker : un cran de souris ≈ ×1,16, un pavé tactile reste fluide
        changerVue(t - (t - this.vue.debut) * facteur, t + (this.vue.fin - t) * facteur);
      }, { passive: false });
      c.addEventListener('dblclick', () => { this.vue = { ...this.complet }; this.cacherInfo(); this.redessiner(); this.#annoncerDomaine(); });
    }
  }

  /** Indices (première et dernière mesure) de la portion affichée. */
  indices() {
    const t = this.t;
    let a = indiceProche(t, this.vue.debut), b = indiceProche(t, this.vue.fin);
    if (t[a] < this.vue.debut && a < t.length - 1) a++;
    if (t[b] > this.vue.fin && b > 0) b--;
    return [Math.min(a, b), Math.max(a, b)];
  }

  #annoncerDomaine() { this.o.onDomaine?.(...this.indices()); }

  /** Montre la portion des mesures a à b (carte déplacée, zoom synchronisé) : sans annonce en retour. */
  montrerIndices(a, b) {
    const t = this.t;
    this.#fixerVue(t[a], t[b] > t[a] ? t[b] : t[a] + this.o.largeurMin);
    this.cacherInfo();
    this.redessiner();
  }

  /** Vue entière (bouton « Rétablir la vue entière » de la page). */
  toutVoir() { this.vue = { ...this.complet }; this.cacherInfo(); this.redessiner(); }

  #fixerVue(debut, fin) {
    const largeurComplete = this.complet.fin - this.complet.debut;
    let largeur = Math.min(largeurComplete, Math.max(this.o.largeurMin, fin - debut));
    debut = Math.min(Math.max(this.complet.debut, debut), this.complet.fin - largeur);
    this.vue = { debut, fin: debut + largeur };
  }

  detruire() { this.observateur.disconnect(); }
}

// Trace un morceau de courbe ([x, y] en pixels, x croissant). Lissé : courbe d'Hermite monotone (Fritsch-Carlson), sans angles et sans
// dépassement (elle ne passe jamais au-delà des points entre lesquels elle va : un maximum affiché reste une valeur tracée).
function tracer(c, m, lisse) {
  c.moveTo(m[0][0], m[0][1]);
  if (!lisse || m.length < 3) {
    for (let k = 1; k < m.length; k++) c.lineTo(m[k][0], m[k][1]);
    return;
  }
  const n = m.length, h = new Float64Array(n - 1), d = new Float64Array(n - 1), pente = new Float64Array(n);
  for (let k = 0; k < n - 1; k++) {
    h[k] = m[k + 1][0] - m[k][0];
    d[k] = h[k] > 0 ? (m[k + 1][1] - m[k][1]) / h[k] : 0;
  }
  pente[0] = d[0];
  pente[n - 1] = d[n - 2];
  for (let k = 1; k < n - 1; k++) {
    pente[k] = d[k - 1] * d[k] <= 0 || h[k - 1] <= 0 || h[k] <= 0 ? 0
      : (3 * (h[k - 1] + h[k])) / ((2 * h[k] + h[k - 1]) / d[k - 1] + (h[k] + 2 * h[k - 1]) / d[k]);
  }
  for (let k = 0; k < n - 1; k++) {
    const [x0, y0] = m[k], [x1, y1] = m[k + 1];
    if (h[k] <= 0) { c.lineTo(x1, y1); continue; }
    const tiers = h[k] / 3;
    c.bezierCurveTo(x0 + tiers, y0 + pente[k] * tiers, x1 - tiers, y1 - pente[k + 1] * tiers, x1, y1);
  }
}
