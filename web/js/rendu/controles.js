// Contrôles de formulaire des blocs posés sur la carte, repris de tracker (blocs.js) : choix en segments ou en pastilles, liste déroulante.
import { el } from '../noyau/dom.js';

// Composants du bloc, repris de tracker (blocs.js) : choix en segments ou en pastilles, liste déroulante.
let numeroGroupe = 0;

export function segments(legende, choix, actuel, auChoix, classe = 'segments petits') {
  const groupe = `choix-${++numeroGroupe}`;
  return el('fieldset', { class: classe },
    el('legend', { class: 'invisible' }, legende),
    choix.map(({ valeur, libelle, titre }) => el('label', { title: titre },
      el('input', { type: 'radio', name: groupe, value: valeur, checked: valeur === actuel, onchange: () => auChoix(valeur) }),
      el('span', {}, libelle))));
}

export function liste(libelle, choix, actuel, auChoix) {
  return el('label', { class: 'liste' }, el('span', { class: 'invisible' }, libelle),
    el('select', { onchange: (e) => auChoix(Number(e.target.value)) },
      choix.map(({ valeur, libelle: texte }) => el('option', { value: valeur, selected: valeur === actuel }, texte))));
}
