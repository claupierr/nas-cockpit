// Mise en forme (français, unités d'aviation) et vocabulaire des vols. Module pur : testable sans navigateur.
const entier = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 });
const un = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const deux = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const VIDE = '—';
const fini = (v) => typeof v === 'number' && Number.isFinite(v);
// Le vrai signe moins (U+2212), comme le donne un navigateur français : même texte partout, y compris sous Deno.
const f = (format, v) => format.format(v).replace('-', '\u2212');

export const nombre = (v) => (fini(v) ? f(entier, v) : VIDE);
export const decimal = (v) => (fini(v) ? f(un, v) : VIDE);
export const pieds = (v) => (fini(v) ? `${f(entier, v)} ft` : VIDE);
export const noeuds = (v) => (fini(v) ? `${f(entier, v)} kt` : VIDE);
export const milles = (v) => (fini(v) ? `${v < 100 ? f(un, v) : f(entier, v)} NM` : VIDE);
export const tauxVertical = (v) => (fini(v) ? `${f(entier, v)} ft/min` : VIDE);
export const forceG = (v) => (fini(v) ? `${f(deux, v)} g` : VIDE);

// Durée en secondes : « 42 min » sous l'heure, « 1 h 05 » au-delà.
export function duree(secondes) {
  if (!fini(secondes)) return VIDE;
  const minutes = Math.round(secondes / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${f(entier, Math.floor(minutes / 60))} h ${String(minutes % 60).padStart(2, '0')}`;
}

// Total d'heures de vol : « 9 min » sous l'heure, puis en décimal : « 12,5 h ».
export const heures = (secondes) => (!fini(secondes) ? VIDE : secondes < 3600 ? duree(secondes) : `${f(un, secondes / 3600)} h`);

// Temps écoulé : « 2:05 » ou « 1:02:05 ».
export function chrono(ms) {
  if (!fini(ms)) return VIDE;
  const signe = ms < 0 ? '−' : '';
  const s = Math.round(Math.abs(ms) / 1000);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return h ? `${signe}${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}` : `${signe}${m}:${String(r).padStart(2, '0')}`;
}

const formatDate = new Intl.DateTimeFormat('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric' });
const formatDateHeure = new Intl.DateTimeFormat('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const formatLong = new Intl.DateTimeFormat('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const formatHeure = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
// Heures UTC du serveur (millisecondes) affichées à l'heure locale du navigateur.
export const dateCourte = (ms) => (fini(ms) ? formatDate.format(new Date(ms)) : VIDE);
export const dateHeure = (ms) => (fini(ms) ? formatDateHeure.format(new Date(ms)) : VIDE);
export const dateLongue = (ms) => (fini(ms) ? formatLong.format(new Date(ms)) : VIDE);
export const heure = (ms) => (fini(ms) ? formatHeure.format(new Date(ms)) : VIDE);

// --- Qualité d'un atterrissage -------------------------------------------------------------------------------
// Échelle de Cockpit (à ne pas confondre avec celle de LRM) ; ses seuils suivent les libellés que LRM a donnés à sept
// atterrissages : −35 et −51 « Smooth », −171 « Perfect », −258 à −288 « Firm », −478 « Concerning ».
export const CLASSES = [
  { id: 'douce', libelle: 'Douce', max: 100, couleur: '#2f9e44' },
  { id: 'parfaite', libelle: 'Parfaite', max: 200, couleur: '#1c7ed6' },
  { id: 'ferme', libelle: 'Ferme', max: 400, couleur: '#f08c00' },
  { id: 'brutale', libelle: 'Brutale', max: 600, couleur: '#e8590c' },
  { id: 'violente', libelle: 'Violente', max: Infinity, couleur: '#d4202c' },
];

// Taux d'atterrissage en ft/min (négatif en descente) → classe ; null si la mesure manque.
export function classeAtterrissage(vz) {
  if (!fini(vz)) return null;
  const rythme = Math.abs(vz);
  return CLASSES.find((c) => rythme <= c.max);
}

export const TYPES_ATTERRISSAGE = { atterrissage: 'Atterrissage', touch_and_go: 'Posé-décollé', rebond: 'Rebond' };
export const CAUSES_FIN = {
  sim_stop: 'Fin du vol', rechargement: 'Vol rechargé', avion: 'Changement d’avion', pause_longue: 'Pause prolongée',
  deconnexion: 'MSFS fermé', arret: 'Enregistreur arrêté', enregistreur_interrompu: 'Enregistreur interrompu', inactif: 'Plus de nouvelles',
  import_fshub: 'Importé de FsHub',
};
export const STATUTS = { ouvert: 'En cours', termine: 'Terminé', interrompu: 'Interrompu' };

// --- Phases du vol --------------------------------------------------------------------------------------------
export const PHASES = {
  parking: { libelle: 'Parking', couleur: '#868e96' },
  roulage: { libelle: 'Roulage', couleur: '#adb5bd' },
  decollage: { libelle: 'Décollage', couleur: '#f08c00' },
  montee: { libelle: 'Montée', couleur: '#37b24d' },
  croisiere: { libelle: 'Croisière', couleur: '#1c7ed6' },
  descente: { libelle: 'Descente', couleur: '#7048e8' },
  approche: { libelle: 'Approche', couleur: '#d6336c' },
  atterrissage: { libelle: 'Atterrissage', couleur: '#e8590c' },
  arrivee: { libelle: 'Arrivée', couleur: '#495057' },
};

// --- Avion ---------------------------------------------------------------------------------------------------
export const nomAvion = (avion) => avion?.titre || avion?.modele_brut || 'Avion inconnu';
export const immatriculation = (avion) => avion?.immatriculation || '';
