// Formulaire d'un groupe de réglages de fonctionnement (config/application.js) : chaque champ est enregistré dès qu'il change ; une valeur
// refusée, ici ou par le serveur, est expliquée et le champ reprend la valeur en service.
import { envoyer } from '../noyau/api.js';
import { el } from '../noyau/dom.js';
import { signaler } from '../noyau/message.js';
import { DEFAUTS, reglages } from '../noyau/reglages.js';

const ecrireChamp = (saisie, valeur) => { saisie.value = valeur; };

async function enregistrer(groupe, valeurs) {
  Object.assign(reglages, { [groupe]: (await envoyer('PATCH', '/api/reglages', { [groupe]: valeurs }))[groupe] });
}

export function formulaireReglages(groupe, champs) {
  const saisies = new Map();
  const reprendre = () => { for (const champ of champs) ecrireChamp(saisies.get(champ.cle), reglages[groupe][champ.cle]); };

  async function appliquer(changement, annonce) {
    try {
      await enregistrer(groupe, { ...reglages[groupe], ...changement });
      signaler(annonce);
    } catch (erreur) {
      signaler(`Réglage non enregistré : ${erreur.message}`, true);
    }
    reprendre();
  }

  const lignes = champs.map((champ) => {
    const saisie = el('input', { id: `reglage-${champ.cle}`, type: 'number', min: champ.min, max: champ.max, step: champ.pas,
      required: true, 'aria-describedby': `aide-${champ.cle}`,
      onchange: () => {
        if (!saisie.checkValidity()) {
          signaler(`${champ.nom} : nombre entre ${champ.min} et ${champ.max} attendu`, true);
          ecrireChamp(saisie, reglages[groupe][champ.cle]);
          return;
        }
        appliquer({ [champ.cle]: saisie.valueAsNumber }, 'Réglage enregistré.');
      } });
    saisies.set(champ.cle, saisie);
    return el('div', { class: 'reglage' }, el('label', { htmlFor: saisie.id }, champ.nom),
      el('span', { class: 'saisie' }, saisie, champ.unite ? el('span', {}, champ.unite) : null),
      el('p', { class: 'note', id: `aide-${champ.cle}` }, champ.aide));
  });
  reprendre();
  const defauts = Object.fromEntries(champs.map(({ cle }) => [cle, DEFAUTS[groupe][cle]]));
  return el('div', { class: 'reglages-fonctionnement' }, lignes,
    el('button', { type: 'button', class: 'bouton petit', onclick: () => appliquer(defauts, 'Valeurs d’origine rétablies.') }, 'Valeurs d’origine'));
}
