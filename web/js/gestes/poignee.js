// Poignée de redimensionnement d'un panneau (table du Carnet, profil de la page d'un vol) : à la souris ou au doigt, la hauteur suit le
// pointeur ; aux flèches haut et bas, elle change de 5 % ; la hauteur choisie (part de la fenêtre) est mémorisée et le panneau déplié.
// options : maximum (part de la fenêtre), classeRepli (classe du panneau replié), estReplie(), baseClavier() (hauteur de départ des flèches),
//           memoriser(hauteur), appliquer() (état final du panneau).
import { marquerRepli } from './repli.js';

export function brancherPoignee(poignee, panneau, { maximum, classeRepli, estReplie, baseClavier, memoriser, appliquer }) {
  const borner = (fraction) => Math.min(maximum, Math.max(0.1, fraction));
  poignee.addEventListener('pointerdown', (depart) => {
    if (depart.button !== 0) return;
    depart.preventDefault();
    poignee.setPointerCapture(depart.pointerId);
    const hauteurInitiale = estReplie() ? 0.1 * innerHeight : panneau.offsetHeight;
    panneau.classList.remove(classeRepli);
    marquerRepli(panneau, false);
    const bouger = (e) => { panneau.style.height = `${borner((hauteurInitiale + depart.clientY - e.clientY) / innerHeight) * innerHeight}px`; };
    const finir = () => {
      poignee.removeEventListener('pointermove', bouger);
      memoriser(borner(panneau.offsetHeight / innerHeight));
      appliquer();
    };
    poignee.addEventListener('pointermove', bouger);
    poignee.addEventListener('pointerup', finir, { once: true });
    poignee.addEventListener('pointercancel', finir, { once: true });
  });
  poignee.addEventListener('keydown', (e) => {
    const pas = { ArrowUp: 0.05, ArrowDown: -0.05 }[e.key];
    if (!pas) return;
    e.preventDefault();
    memoriser(borner(baseClavier() + pas));
    appliquer();
  });
}
