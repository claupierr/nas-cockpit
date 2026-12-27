// Page d'un vol : coloration de la trace (variable, dégradé ou paliers, seuils et couleurs réglables) et ses blocs posés sur la carte
// (sélecteur, légende, réglages avancés). Choix mémorisés sur le serveur (réglages `vol`).
import { absolu, disponible, e, modifierVol, page } from './vol-etat.js';
import { coloration, COLORATIONS, COULEUR_ABSENTE, COULEUR_UNIE, definition, ecrire, TEINTES_PALIERS } from '../donnees/coloration.js';
import { lireSeuils } from '../donnees/seuils.js';
import { el } from '../noyau/dom.js';
import { picto } from '../noyau/pictos.js';
import { reglages } from '../noyau/reglages.js';
import { legendePaliers } from './paliers.js';
import { poserSegments } from './vol-carte.js';

export function calculerColoration() {
  const r = reglages.vol, cle = e.coloration, def = definition(cle);
  const valeurs = def ? e.serie[cle] : null;
  return valeurs ? coloration(valeurs, def, r.mode, r.paliers[cle], r.couleurs_paliers[cle]) : null;
}

export function segmentsColores(colo) {
  const s = e.serie, colonne = colo ? s[e.coloration] : null;
  const coupures = new Set((e.analyse?.sauts ?? []).map((x) => s.t.findIndex((t) => absolu(t) >= x.t)));
  const lignes = [], segments = [];
  let courante = [], precedent = null;        // segment : indices de ses deux bouts dans la série (d, i)
  for (let i = 0; i < s.t.length; i++) {
    if (s.lat[i] === null || s.lng[i] === null) continue;
    const point = [s.lng[i], s.lat[i]];
    if (coupures.has(i) && courante.length) { lignes.push(courante); courante = []; }
    if (courante.length) {
      const v = colonne?.[i];
      const couleur = !colo ? COULEUR_UNIE : (v === null || v === undefined ? COULEUR_ABSENTE : colo.couleur(v));
      segments.push({ type: 'Feature', properties: { c: couleur, d: precedent, i }, geometry: { type: 'LineString', coordinates: [courante.at(-1), point] } });
    }
    courante.push(point);
    precedent = i;
  }
  if (courante.length) lignes.push(courante);
  return { segments: { type: 'FeatureCollection', features: segments }, ligne: { type: 'Feature', properties: {}, geometry: { type: 'MultiLineString', coordinates: lignes } } };
}

function colorer() {
  page.colo = calculerColoration();
  poserSegments(segmentsColores(page.colo).segments);
  afficherColoration();
}

// Deux blocs séparés : le sélecteur (un picto par variable, molette des réglages avancés), toujours visible ; la légende, étroite et
// haute, qui se masque d'un clic (animation) et revient par un clic sur le picto de la variable active ou sur un autre picto.
// Les réglages avancés s'ouvrent sous la légende (sous le sélecteur quand elle est masquée).
export function afficherColoration() {
  const r = reglages.vol, cle = e.coloration, def = definition(cle), colo = page.colo, masquee = r.legende_masquee;
  const choisir = (k) => {
    page.paletteOuverte = null;
    page.erreurSeuils = null;
    if (k === cle) { if (colo) modifierVol({ legende_masquee: !masquee }); }          // variable active : bascule de la légende
    else { e.coloration = k; modifierVol({ couleur: k, legende_masquee: false }); }
    colorer();
  };
  const selecteur = el('div', { class: 'bloc-carte bloc-coloration selecteur-coloration' },
    el('div', { class: 'pictos-indicateurs', role: 'group', 'aria-label': 'Colorer la trace selon' },
      COLORATIONS.filter((c) => c.cle === 'aucune' || disponible(c.cle)).map((c) => {
        const actif = c.cle === cle;
        const action = actif && colo ? (masquee ? ' : afficher la légende' : ' : masquer la légende') : '';
        return el('button', { type: 'button', class: 'picto-indicateur', 'aria-pressed': String(actif), title: c.libelle + action, 'aria-label': c.libelle + action,
          style: c.couleur ? { '--couleur': c.couleur } : {}, onclick: () => choisir(c.cle) }, picto(c.picto));
      }),
      colo ? el('button', { type: 'button', class: 'icone petite molette', 'aria-expanded': String(page.avancee),
        title: 'Réglages avancés : dégradé ou paliers, seuils, couleurs', 'aria-label': 'Réglages avancés de la coloration',
        onclick: () => { page.avancee = !page.avancee; page.paletteOuverte = null; afficherColoration(); } }, picto('roue')) : null));

  let legende = null;
  if (colo?.mode === 'continu') {
    // barre verticale : borne haute en haut, borne basse en bas
    legende = el('div', { class: 'degrade' }, el('span', { class: 'barre-degrade', style: { '--sens': 'to top' } }),
      el('span', { class: 'bornes' }, el('span', {}, ecrire(def, colo.haut)), el('span', {}, ecrire(def, colo.bas))));
  } else if (colo) {
    const choisirTeinte = (k, teinte) => {
      const couleurs = [...colo.couleurs];
      couleurs[k] = teinte;
      page.paletteOuverte = null;
      modifierVol({ couleurs_paliers: { ...r.couleurs_paliers, [cle]: couleurs } });
      colorer();
    };
    // « moins de » pour le premier palier, puis le seuil bas de chacun
    const libelles = colo.couleurs.map((_, k) => (k === 0 ? `< ${ecrire(def, colo.seuils[0])}` : `≥ ${ecrire(def, colo.seuils[k - 1])}`));
    legende = legendePaliers({ couleurs: colo.couleurs, libelles, teintes: TEINTES_PALIERS, modifiable: page.avancee, ouverte: page.paletteOuverte,
      ouvrir: (k) => { page.paletteOuverte = k; afficherColoration(); }, choisir: choisirTeinte });
  }

  const appliquerSeuils = (ev) => {
    ev.preventDefault();
    const texte = ev.target.elements.seuils.value.trim();
    let lus;
    try {
      lus = texte ? lireSeuils(texte) : null;          // vide : seuils par défaut
    } catch (erreur) {
      page.erreurSeuils = erreur.message;
      afficherColoration();
      return;
    }
    page.erreurSeuils = null;
    const paliers = { ...r.paliers }, couleurs = { ...r.couleurs_paliers };
    if (lus === null) delete paliers[cle]; else paliers[cle] = lus;
    // les couleurs choisies ne valent que pour le même nombre de paliers
    if ((paliers[cle] ?? def.paliersDefaut ?? []).length !== (colo.seuils ?? []).length) delete couleurs[cle];
    page.paletteOuverte = null;
    modifierVol({ paliers, couleurs_paliers: couleurs });
    colorer();
  };
  const parDefaut = () => {
    const paliers = { ...r.paliers }, couleurs = { ...r.couleurs_paliers };
    delete paliers[cle]; delete couleurs[cle];
    page.paletteOuverte = null; page.erreurSeuils = null;
    modifierVol({ paliers, couleurs_paliers: couleurs });
    colorer();
  };
  const avances = page.avancee && colo ? [
    el('div', { class: 'segments petits', role: 'radiogroup', 'aria-label': 'Type de coloration' }, [['continu', 'Dégradé'], ['paliers', 'Paliers']].map(([valeur, libelle]) =>
      el('label', {}, el('input', { type: 'radio', name: 'mode-couleur', checked: r.mode === valeur,
        onchange: () => { page.paletteOuverte = null; page.erreurSeuils = null; modifierVol({ mode: valeur }); colorer(); } }), el('span', {}, libelle)))),
    colo.mode === 'paliers' ? el('form', { class: 'seuils', onsubmit: appliquerSeuils },
      el('label', {}, el('span', {}, `Seuils (${def.unite})`),
        el('input', { name: 'seuils', value: colo.seuils.join(', '), placeholder: 'ex. 0, 5, 10 ; vide : par défaut', inputMode: 'text', autocomplete: 'off' })),
      el('button', { type: 'submit', class: 'bouton' }, 'Appliquer')) : null,
    colo.mode === 'paliers' && page.erreurSeuils ? el('p', { class: 'note erreur', role: 'alert' }, page.erreurSeuils) : null,
    colo.mode === 'paliers' ? el('p', { class: 'note' }, 'Un appui sur une pastille change la couleur du palier.') : null,
    colo.mode === 'paliers' ? el('button', { type: 'button', class: 'bouton discret', onclick: parDefaut }, 'Seuils et couleurs d’origine') : null,
  ] : [];

  // légende : bloc à part, masqué d'un clic (hors boutons et champs), animé à l'apparition comme à la disparition
  let blocLegende = null;
  if (legende && !masquee) {
    blocLegende = el('div', { class: `bloc-carte bloc-coloration bloc-legende${page.legendeVue ? '' : ' entree'}`, title: 'Cliquer pour masquer la légende',
      onclick: (ev) => {
        if (ev.target.closest('button, label, input, a, form, .note, .palette-palier')) return;
        ev.currentTarget.classList.add('sort');
        setTimeout(() => { modifierVol({ legende_masquee: true }); afficherColoration(); }, 160);
      } }, el('div', { class: 'titre-legende' }, def.libelle), legende);
  }
  page.legendeVue = Boolean(blocLegende);
  const blocReglages = avances.length ? el('div', { class: 'bloc-carte bloc-coloration reglages-coloration' }, ...avances) : null;
  document.getElementById('coloration').replaceChildren(...[selecteur, blocLegende, blocReglages].filter(Boolean));
}
