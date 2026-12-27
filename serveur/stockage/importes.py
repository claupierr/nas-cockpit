"""Base SQLite : vols importés de FsHub (remplacement en une transaction, idempotent), et souvenir de ceux que
l'utilisateur a supprimés (une liste JSON dans la table `meta`) : l'import de la page Paramètres ne les ramène pas."""

from __future__ import annotations

import json
import sqlite3
import zlib

from .base import ENREGISTREUR_IMPORT, _json, _nouvelle_version, ecriture, maintenant_ms


CLE_SUPPRIMES = "fshub_supprimes"

# --- Vols importés (FsHub) -------------------------------------------------------------------------------

def importer_vols(connexion: sqlite3.Connection, fshub_id: int, vols: list[dict], maintenant: int | None = None) -> tuple[int, int]:
    """Remplace, en une transaction, tous les vols Cockpit issus du vol FsHub `fshub_id` (idempotent : relancer l'import, même avec une
    autre découpe, ne laisse ni doublon ni tronçon périmé). `vols` : sortie de fshub_import.construire_vols. Renvoie (supprimés, créés)."""
    maintenant = maintenant_ms() if maintenant is None else maintenant
    with ecriture(connexion):
        supprimes = connexion.execute("DELETE FROM vols WHERE enregistreur = ? AND json_extract(avion, '$.fshub_id') = ?",
                                      (ENREGISTREUR_IMPORT, fshub_id)).rowcount
        for v in vols:
            curseur = connexion.execute(
                "INSERT INTO vols (uuid, simulateur, enregistreur, debut_utc, fin_utc, statut, cause_fin, lots_annonces, avion, recu_le, derniere_activite) "
                "VALUES (?, 'FsHub', ?, ?, ?, 'termine', 'import_fshub', 0, ?, ?, ?)",
                (v["uuid"], ENREGISTREUR_IMPORT, v["debut_ms"], v["fin_ms"], _json(v["avion"]), maintenant, maintenant))
            vol_id = curseur.lastrowid
            connexion.execute("INSERT INTO analyses (vol_id, version, calculee_le, resultat, erreur) VALUES (?, ?, ?, ?, NULL)",
                              (vol_id, v["resultat"]["version"], maintenant, _json(v["resultat"])))
            for genre, objet in v["derives"].items():
                connexion.execute("INSERT INTO derives (vol_id, genre, contenu) VALUES (?, ?, ?)",
                                  (vol_id, genre, zlib.compress(_json(objet).encode("utf-8"), 6)))
        if supprimes or vols:
            _nouvelle_version(connexion)
    return supprimes, len(vols)


def nombre_importes(connexion: sqlite3.Connection) -> int:
    return connexion.execute("SELECT COUNT(*) FROM vols WHERE enregistreur = ?", (ENREGISTREUR_IMPORT,)).fetchone()[0]


def _supprimes(connexion: sqlite3.Connection) -> set[int]:
    ligne = connexion.execute("SELECT valeur FROM meta WHERE cle = ?", (CLE_SUPPRIMES,)).fetchone()
    return set(json.loads(ligne[0])) if ligne else set()


def noter_suppression(connexion: sqlite3.Connection, uuid: str) -> None:
    """À appeler dans la transaction qui supprime le vol, avant de l'effacer ; sans effet pour un vol enregistré par Cockpit."""
    ligne = connexion.execute("SELECT json_extract(avion, '$.fshub_id') FROM vols WHERE uuid = ? AND enregistreur = ?", (uuid, ENREGISTREUR_IMPORT)).fetchone()
    if ligne and ligne[0] is not None:
        connexion.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (CLE_SUPPRIMES, json.dumps(sorted(_supprimes(connexion) | {ligne[0]}))))


def fshub_connus(connexion: sqlite3.Connection) -> set[int]:
    """Identifiants FsHub que l'import n'a plus à ajouter : ceux de la base, et ceux que l'utilisateur a supprimés."""
    presents = connexion.execute("SELECT DISTINCT json_extract(avion, '$.fshub_id') FROM vols WHERE enregistreur = ?", (ENREGISTREUR_IMPORT,))
    return {r[0] for r in presents} | _supprimes(connexion)
