// Conversions d'unités des pages : le seul endroit où les mesures du simulateur (pieds) passent en mètres (relief, vue 3D).
// Module pur, testé par Deno. Une mesure absente (null ou undefined) reste absente.
export const M_PAR_PIED = 0.3048;

export const piedsEnMetres = (v) => (v === null || v === undefined ? null : v * M_PAR_PIED);

// Colonne entière (série du vol) : même longueur, valeurs absentes gardées.
export const colonneEnMetres = (valeurs) => (valeurs ?? []).map(piedsEnMetres);
