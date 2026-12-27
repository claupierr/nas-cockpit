// Blocs intégrés aux cartes (contrôles MapLibre) : Fonds de plan en bas à droite (page Vols et page d'un vol). Leurs
// changements passent par les réglages (reglages.js), donc par le serveur. Même comportement que tracker.
import { picto } from '../noyau/pictos.js';
import { el } from '../noyau/dom.js';
import { FONDS, lacherImposition, reglageFond } from './fonds.js';
import { modifier, reglages } from '../noyau/reglages.js';

class Bloc {
  onAdd() {
    return this.conteneur;
  }

  onRemove() {
    this.conteneur.remove();
  }
}

// --- Fonds de plan : boutons compacts, roue crantée pour gamma, saturation, luminosité, contraste (ou les réglages propres au fond) ---
export class BlocFonds extends Bloc {
  // cle : réglage du fond choisi (`fond` ou `fond_vol`) ; appliquer() : la page repose le fond de sa carte.
  // fonds : ceux de la page (FONDS, plus les fonds Relief et Pente sur la page d'un vol) ; un fond avec `picto` est montré par lui.
  // supplement (facultatif) : { bouton(rendre), panneau() } → élément ou null ; un bouton de plus avant la roue et son panneau
  // (page d'un vol : exagération du relief en 3D, vol-3d.js).
  constructor(cle, appliquer, { fonds = FONDS, supplement = null } = {}) {
    super();
    this.cle = cle;
    this.appliquer = appliquer;
    this.fonds = fonds;
    this.supplement = supplement;
    this.reglagesOuverts = false;
    this.conteneur = el('div', { class: 'maplibregl-ctrl bloc-carte bloc-fonds' });
    this.rendre();
  }

  regler(changement) {
    const { fond, ...propres } = reglageFond(reglages, this.cle, this.fonds);
    modifier({ fonds_reglages: { ...reglages.fonds_reglages, [fond]: { ...propres, ...changement } } });
    this.appliquer();
  }

  curseur(libelle, cle, min, max, pas, format) {
    const valeurInitiale = reglageFond(reglages, this.cle, this.fonds)[cle];
    const sortie = el('output', {}, format(valeurInitiale));
    let minuterie = null;
    const champ = el('input', { type: 'range', min, max, step: pas, value: valeurInitiale, 'aria-label': libelle,
      oninput: (e) => {
        const valeur = Number(e.target.value);
        sortie.textContent = format(valeur);
        clearTimeout(minuterie);
        minuterie = setTimeout(() => this.regler({ [cle]: valeur }), cle === 'gamma' ? 200 : 0);   // le gamma refait les tuiles : on attend
      } });
    return el('label', { class: 'curseur' }, el('span', {}, libelle), champ, sortie);
  }

  rendre() {
    const actuel = reglageFond(reglages, this.cle, this.fonds);
    const signe = (v) => (v > 0 ? `+${v.toFixed(2)}` : v.toFixed(2)).replace('.', ',').replace('-', '−');
    const centre = (cle) => this.curseur({ saturation: 'Saturation', luminosite: 'Luminosité', contraste: 'Contraste' }[cle], cle, -1, 1, 0.05, signe);
    const choixFond = this.fonds.find((f) => f.id === actuel.fond);
    this.conteneur.replaceChildren(...[
      this.reglagesOuverts && choixFond.panneau ? el('div', { class: 'reglages-fond' },          // fond personnalisé : son propre contenu
        el('p', {}, choixFond.nom, el('small', {}, choixFond.detail)),
        choixFond.panneau(actuel, {
          regler: (changement, { rendre = true } = {}) => { this.regler(changement); if (rendre) this.rendre(); },
          rendre: () => this.rendre(),
        })) : null,
      this.reglagesOuverts && choixFond.tuiles ? el('div', { class: 'reglages-fond' },
        el('p', {}, choixFond.nom, el('small', {}, choixFond.detail)),
        this.curseur('Gamma', 'gamma', 0.5, 4, 0.05, (v) => v.toFixed(2).replace('.', ',')),
        centre('saturation'), centre('luminosite'), centre('contraste'),
        el('button', { type: 'button', class: 'bouton discret', onclick: () => {
          this.regler({ gamma: 1, saturation: 0, luminosite: 0, contraste: 0 });
          this.rendre();
        } }, 'Couleurs d’origine')) : null,
      this.supplement?.panneau(),
      el('div', { class: 'boutons-fonds', role: 'group', 'aria-label': 'Fond de plan' },
        this.fonds.filter((f) => !f.cache).map((f) => el('button', { type: 'button', title: f.nom, 'aria-pressed': String(f.id === actuel.fond),
          class: f.picto ? 'picto-fond' : null, 'aria-label': f.picto ? f.nom : null,
          onclick: () => { lacherImposition(); modifier({ [this.cle]: f.id }); this.appliquer(); this.rendre(); } }, f.picto ? picto(f.picto) : f.court)),
        this.supplement?.bouton(() => this.rendre()),
        el('button', { type: 'button', class: 'roue', title: choixFond.panneau ? 'Réglages de ce fond' : 'Réglages de ce fond (gamma, saturation, luminosité, contraste)',
          'aria-label': 'Réglages de ce fond', 'aria-expanded': String(this.reglagesOuverts),
          onclick: () => { this.reglagesOuverts = !this.reglagesOuverts; this.rendre(); } }, picto('roue'))),
    ].filter(Boolean));
  }
}
