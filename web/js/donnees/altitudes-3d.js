// Altitudes affichées dans la vue 3D (mètres) : la trace et le bas de ses rideaux. Module pur, testé par Deno.
//
// Le relief affiché (MNT) n'est pas celui du simulateur : une trace à son altitude réelle passerait parfois sous le relief. Règle :
// altitude réelle, relevée seulement là où elle passerait à moins de MARGE_SOL_M du relief affiché. Ne PAS y ajouter la hauteur au-dessus
// du sol : dès que le MNT dépassait le relief du simulateur, la trace en croisière était relevée d'autant et copiait le terrain (jusqu'à
// 243 m, par marches, sur un vol en ligne droite au-dessus de montagnes). L'exagération k multiplie la trace et le relief : z ≥ mnt entraîne k·z ≥ k·mnt, aucune traversée.
// Vol sans altitude (importé de FsHub) : trace posée sur le relief, sans rideau.
import { piedsEnMetres } from './unites.js';

export const MARGE_SOL_M = 3;            // la trace d'un avion au sol reste visible au-dessus du relief
export const SOUS_SOL_RIDEAU_M = 20;     // le rideau descend un peu sous le relief (caché par lui) : jamais de jour entre les deux

const present = (v) => v !== null && v !== undefined && Number.isFinite(v);

// altitudes, hauteurs : colonnes de la série du vol (pieds) ; mnt : altitude du relief sous chaque point (m, null si inconnue).
// → { haut, bas } en mètres (null pour un point sans altitude ni relief), `rideau` : le vol a des altitudes.
export function altitudes3D(altitudes, hauteurs, mnt) {
  const rideau = Boolean(altitudes?.some(present));
  const haut = [], bas = [];
  for (let i = 0; i < mnt.length; i++) {
    const sol = present(mnt[i]) ? mnt[i] : null;
    const altitude = rideau ? piedsEnMetres(altitudes[i]) : null;
    const hauteur = piedsEnMetres(hauteurs?.[i]);
    if (!present(altitude)) {
      haut.push(sol === null ? null : sol + MARGE_SOL_M);
      bas.push(sol);
      continue;
    }
    const plancher = sol === null ? -Infinity : sol + MARGE_SOL_M;
    haut.push(Math.max(altitude, plancher));
    // sans MNT : le relief du simulateur (altitude − hauteur), sinon le niveau de la mer
    bas.push((sol ?? (present(hauteur) ? altitude - hauteur : 0)) - SOUS_SOL_RIDEAU_M);
  }
  return { haut, bas, rideau };
}
