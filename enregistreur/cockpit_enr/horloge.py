"""Horloge injectable : la vraie pour l'enregistreur, une fausse (sans attente réelle) pour les tests."""

import time


class Horloge:
    def maintenant(self):
        """Secondes d'une horloge monotone (mesures de durée)."""
        return time.monotonic()

    def epoch_ms(self):
        """Millisecondes Unix UTC de l'horloge du PC : le `t` du format d'échange."""
        return time.time_ns() // 1_000_000

    def dormir(self, secondes, arret=None):
        """Attend ; si `arret` (threading.Event) est donné, se réveille dès qu'il est levé."""
        if secondes <= 0:
            return
        if arret is not None:
            arret.wait(secondes)
        else:
            time.sleep(secondes)
