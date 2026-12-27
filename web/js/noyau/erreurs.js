// Toute erreur non rattrapée s'affiche dans la page (message passager rouge, message.js) : jamais en silence, y compris sur un
// téléphone sans console.
import { signaler as message } from './message.js';

addEventListener('error', (e) => message(`${e.message} (${(e.filename || '').split('/').pop()}:${e.lineno})`, true));
addEventListener('unhandledrejection', (e) => message(`Erreur : ${e.reason?.message ?? e.reason}`, true));

// Pour les erreurs qu'on rattrape soi-même pour afficher autre chose : on les signale quand même.
export function signaler(erreur) { message(erreur?.message ?? String(erreur), true); }
