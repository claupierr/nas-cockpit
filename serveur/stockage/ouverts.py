"""Base SQLite : vols restés ouverts (enregistreur arrêté sans envoyer la fin), clos par le serveur."""

from __future__ import annotations

import sqlite3

from .base import _nouvelle_version, ecriture
from .lecture import echantillons_evenements


# --- Vols restés ouverts --------------------------------------------------------------------------------

def inactifs(connexion: sqlite3.Connection, avant_ms: int) -> list[sqlite3.Row]:
    return connexion.execute("SELECT id, uuid FROM vols WHERE statut = 'ouvert' AND derniere_activite < ?",
                             (avant_ms,)).fetchall()


def cloturer_inactif(connexion: sqlite3.Connection, vol_id: int) -> None:
    """Clôt un vol dont l'enregistreur s'est tu : `interrompu`, fin = dernière heure d'échantillon reçue.
    S'il reprend (lots et fin tardifs), la clôture normale prend le relais."""
    echantillons, _ = echantillons_evenements(connexion, vol_id)
    derniere = max((e["t"] for e in echantillons), default=None)
    with ecriture(connexion):
        vol = connexion.execute("SELECT debut_utc FROM vols WHERE id = ? AND statut = 'ouvert'", (vol_id,)).fetchone()
        if vol is None:
            return
        connexion.execute("UPDATE vols SET statut = 'interrompu', cause_fin = 'inactif', fin_utc = ? WHERE id = ?",
                          (derniere or vol["debut_utc"], vol_id))
        _nouvelle_version(connexion)
