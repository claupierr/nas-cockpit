// Message passager en bas de l'écran, au premier plan (aussi par-dessus une fenêtre ouverte) : 5 s, 9 s pour une erreur. Repris de tracker.
let minuterie = null;

function boite() {
  let element = document.getElementById('message');
  if (!element) {                 // chaque page le déclare ; filet si une page l'oublie
    element = Object.assign(document.createElement('div'), { id: 'message', className: 'message' });
    element.setAttribute('popover', 'manual');
    element.setAttribute('role', 'status');
    document.body.append(element);
  }
  return element;
}

export function signaler(texte, erreur = false) {
  const element = boite();
  element.textContent = texte;
  element.classList.toggle('erreur', erreur);
  element.setAttribute('role', erreur ? 'alert' : 'status');
  if (element.matches(':popover-open')) element.hidePopover();
  element.showPopover();
  clearTimeout(minuterie);
  minuterie = setTimeout(() => element.hidePopover(), erreur ? 9000 : 5000);
}
