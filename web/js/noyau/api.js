// Échanges avec le serveur : JSON ; toute réponse non réussie lève une erreur nommant l'adresse (et le message du serveur
// quand il en donne un : les réglages refusés disent pourquoi).
async function traiter(url, reponse) {
  if (reponse.ok) return reponse.status === 204 ? null : reponse.json();
  let detail = '';
  try {
    const corps = await reponse.json();
    if (typeof corps.detail === 'string') detail = ` : ${corps.detail}`;
  } catch { /* corps non JSON : le code HTTP suffit */ }
  const erreur = new Error(`${url} : HTTP ${reponse.status}${detail}`);
  erreur.statut = reponse.status;
  throw erreur;
}

export async function lire(url) {
  return traiter(url, await fetch(url, { headers: { Accept: 'application/json' } }));
}

export async function envoyer(methode, url, corps, options = {}) {
  return traiter(url, await fetch(url, {
    method: methode,
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: corps === undefined ? undefined : JSON.stringify(corps),
    ...options,
  }));
}

// Liste des vols : jusqu'à 5 000. Un service resté sur l'ancienne version du code refuse (400) au-delà de 1 000 : on se contente alors de
// 1 000, ce qui évite une page cassée tant que le service n'a pas été redémarré après une mise à jour.
export async function lireVols() {
  try {
    return await lire('/api/vols?limite=5000');
  } catch (erreur) {
    if (erreur.statut !== 400) throw erreur;
    return lire('/api/vols?limite=1000');
  }
}
