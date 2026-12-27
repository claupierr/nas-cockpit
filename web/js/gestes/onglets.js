// Onglets d'une page (role="tablist") : clic, flèches du clavier, et ancre de l'adresse (« parametres.html#enregistreur » ouvre le panneau
// de cet identifiant). `auChangement(id)` est appelé à chaque panneau montré, le premier compris.
export function brancherOnglets(racine, auChangement = () => {}) {
  const onglets = [...racine.querySelectorAll('[role="tab"]')];
  const idDe = (onglet) => onglet.getAttribute('aria-controls');

  function montrer(id) {
    for (const onglet of onglets) {
      const actif = idDe(onglet) === id;
      onglet.setAttribute('aria-selected', String(actif));
      onglet.tabIndex = actif ? 0 : -1;
      document.getElementById(idDe(onglet)).hidden = !actif;
    }
    auChangement(id);
  }
  function choisir(id) {
    history.replaceState(null, '', `#${id}`);
    montrer(id);
  }
  const demande = () => onglets.map(idDe).find((id) => id === location.hash.slice(1));

  onglets.forEach((onglet, i) => {
    onglet.addEventListener('click', () => choisir(idDe(onglet)));
    onglet.addEventListener('keydown', (e) => {
      const pas = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!pas) return;
      const suivant = onglets[(i + pas + onglets.length) % onglets.length];
      suivant.focus();
      choisir(idDe(suivant));
    });
  });
  addEventListener('hashchange', () => { if (demande()) montrer(demande()); });
  montrer(demande() ?? idDe(onglets[0]));
}
