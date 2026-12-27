// Carte MapLibre : création (boussole, plein écran, échelle en milles nautiques), ajustement à une emprise. Les fonds de plan sont
// dans fonds.js et blocs.js. `maplibregl` est global (script chargé avant les modules, comme dans tracker).
import { el } from '../noyau/dom.js';
import { picto } from '../noyau/pictos.js';

const couleurArrierePlan = () => getComputedStyle(document.documentElement).getPropertyValue('--surface').trim() || '#eef1f5';

// vueInitiale : { center, zoom, bearing } ou { bounds, fitBoundsOptions } : la carte naît directement sur la bonne vue (comme tracker),
// sans passer par la France entière.
// pleinEcran : false quand la page pose son propre bouton (page d'un vol : carte et profil ensemble).
// projection : « mercator » (à plat) ou « globe » ; la carte naît directement dans la vue retenue.
// boussoleInclinee : la boussole montre l'inclinaison et la remet à zéro avec le nord (page d'un vol, vue 3D) ; la carte naît à plat.
export function creerCarte(conteneur, vueInitiale = { center: [2.5, 46.5], zoom: 5 }, { pleinEcran = true, projection = 'mercator', boussoleInclinee = false } = {}) {
  const carte = new maplibregl.Map({
    container: conteneur,
    style: { version: 8, sources: {}, layers: [{ id: 'arriere-plan', type: 'background', paint: { 'background-color': couleurArrierePlan() } }],
      ...(projection === 'globe' ? { projection: { type: 'globe' } } : {}) },
    ...vueInitiale, maxPitch: 0, renderWorldCopies: false, attributionControl: { compact: true },
  });
  carte.addControl(new maplibregl.NavigationControl({ showCompass: true, visualizePitch: boussoleInclinee }), 'top-right');
  if (pleinEcran) carte.addControl(new maplibregl.FullscreenControl(), 'top-right');
  carte.addControl(new maplibregl.ScaleControl({ unit: 'nautical' }), 'bottom-left');
  new ResizeObserver(() => carte.resize()).observe(conteneur);      // panneaux repliés ou redimensionnés : la carte suit
  return carte;
}

export function quandPrete(carte, fonction) {
  if (carte.loaded() || carte.isStyleLoaded()) fonction();
  else carte.once('load', fonction);
}

// emprise : [ouest, sud, est, nord] ; le nord est remis en haut (comme tracker : 600 ms, zoom 13 au plus sur le Carnet)
// `donnees` accompagne les événements du mouvement (p. ex. { programme: true } : la page distingue ses propres cadrages de ceux de l'utilisateur).
export function ajuster(carte, emprise, marge = 40, animer = false, maxZoom = 15, donnees = undefined) {
  const [o, s, e, n] = emprise;
  carte.fitBounds([[o, s], [e, n]], { padding: marge, maxZoom, bearing: 0, duration: animer ? 600 : 0 }, donnees);
}

export function unionEmprises(liste) {
  const valides = liste.filter(Boolean);
  if (!valides.length) return null;
  return [Math.min(...valides.map((e) => e[0])), Math.min(...valides.map((e) => e[1])),
    Math.max(...valides.map((e) => e[2])), Math.max(...valides.map((e) => e[3]))];
}

// Boutons ajoutés sous le plein écran (contrôle MapLibre) : boutons = [{ titre, picto, action }]. Vue par défaut de la page Vols
// (revenir / retenir cette vue) et « rétablir la vue entière » de la page d'un vol.
export class ControleBoutons {
  constructor(boutons) {
    this.boutons = boutons;
  }

  onAdd() {
    this.conteneur = el('div', { class: 'maplibregl-ctrl maplibregl-ctrl-group cadrage' },
      this.boutons.map((b) => el('button', { type: 'button', title: b.titre, 'aria-label': b.titre, onclick: (ev) => b.action(ev.currentTarget) }, picto(b.picto))));
    return this.conteneur;
  }

  onRemove() {
    this.conteneur.remove();
  }
}

// Emprise de la vue actuelle : [ouest, sud, est, nord].
export const empriseVue = (carte) => carte.getBounds().toArray().flat().map((v) => Math.round(v * 1e6) / 1e6);

// Cadre une emprise sans marge (vue retenue) : exactement ce qui était à l'écran.
export const appliquerEmprise = (carte, emprise, animer = false) =>
  carte.fitBounds([[emprise[0], emprise[1]], [emprise[2], emprise[3]]], { padding: 0, bearing: 0, duration: animer ? 600 : 0 });

// Bouton discret à deux états, qui montre la vue où il mène. vues : { classe, versActif: { titre, picto }, versInactif: { titre, picto } }.
// auChoix(actif) fait la bascule ; elle peut être asynchrone (bouton inactif pendant ce temps) et la refuser en rendant false.
export class ControleBascule {
  constructor(actif, vues, auChoix) {
    this.actif = actif;
    this.vues = vues;
    this.auChoix = auChoix;
  }

  onAdd(carte) {
    this.carte = carte;
    this.bouton = el('button', { type: 'button', onclick: () => this.basculer() });
    this.conteneur = el('div', { class: `maplibregl-ctrl maplibregl-ctrl-group cadrage ${this.vues.classe}` }, this.bouton);
    this.majBouton();
    return this.conteneur;
  }

  async basculer() {
    const voulu = !this.actif;
    this.bouton.disabled = true;
    try {
      if (await this.auChoix(voulu) !== false) this.actif = voulu;
    } finally {
      this.bouton.disabled = false;
      this.majBouton();
    }
  }

  // État changé sans passer par le bouton (vue retrouvée à l'ouverture de la page).
  refleter(actif) {
    this.actif = actif;
    this.majBouton();
  }

  majBouton() {
    const { titre, picto: nom } = this.actif ? this.vues.versInactif : this.vues.versActif;
    this.bouton.title = titre;
    this.bouton.setAttribute('aria-label', titre);
    this.bouton.replaceChildren(picto(nom));
  }

  onRemove() {
    this.conteneur.remove();
  }
}

// Vue à plat ou globe (page Vols) : planète sur la carte à plat, carte sur le globe. `auChoix(projection)` retient le choix.
export class ControleProjection extends ControleBascule {
  constructor(actuelle, auChoix) {
    super(actuelle === 'globe', { classe: 'projection', versActif: { titre: 'Vue globe', picto: 'planete' }, versInactif: { titre: 'Vue à plat', picto: 'carte' } },
      (globe) => {
        const projection = globe ? 'globe' : 'mercator';
        this.carte.setProjection({ type: projection });
        auChoix(projection);
      });
  }
}
