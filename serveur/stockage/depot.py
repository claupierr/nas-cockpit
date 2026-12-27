"""Base SQLite : dépôt des vols envoyés par l'enregistreur (en-tête, lots tels que reçus, clôture)."""

from __future__ import annotations

import sqlite3
import zlib
import reception

from .base import ENREGISTREUR_IMPORT, Conflit, Introuvable, _json, _nouvelle_version, ecriture, maintenant_ms


# --- Réception ------------------------------------------------------------------------------------------

def deposer_entete(connexion: sqlite3.Connection, uuid: str, entete: dict, maintenant: int | None = None) -> str:
    """'cree', 'inchange' ou 'mis_a_jour'. Un en-tête différent d'un vol déjà clos est un conflit."""
    maintenant = maintenant_ms() if maintenant is None else maintenant
    avion = _json(entete["avion"])
    with ecriture(connexion):
        ligne = connexion.execute("SELECT * FROM vols WHERE uuid = ?", (uuid,)).fetchone()
        if ligne is None:
            _refuser_doublon(connexion, uuid, entete, avion)
            connexion.execute(
                "INSERT INTO vols (uuid, simulateur, enregistreur, debut_utc, statut, avion, recu_le, derniere_activite) "
                "VALUES (?, ?, ?, ?, 'ouvert', ?, ?, ?)",
                (uuid, entete["simulateur"], entete["enregistreur"], entete["debut_utc"], avion, maintenant, maintenant))
            _nouvelle_version(connexion)
            return "cree"
        identique = (ligne["simulateur"], ligne["enregistreur"], ligne["debut_utc"], ligne["avion"]) == \
                    (entete["simulateur"], entete["enregistreur"], entete["debut_utc"], avion)
        if identique:
            connexion.execute("UPDATE vols SET derniere_activite = ? WHERE id = ?", (maintenant, ligne["id"]))
            return "inchange"
        if ligne["statut"] != "ouvert":
            raise Conflit("en-tête différent de celui d'un vol déjà clos")
        connexion.execute("UPDATE vols SET simulateur = ?, enregistreur = ?, debut_utc = ?, avion = ?, "
                          "derniere_activite = ? WHERE id = ?",
                          (entete["simulateur"], entete["enregistreur"], entete["debut_utc"], avion, maintenant,
                           ligne["id"]))
        _nouvelle_version(connexion)
        return "mis_a_jour"


# Deux enregistreurs lancés en même temps ouvrent chacun le même vol, sous deux uuid, à quelques millisecondes d'écart (27/11/2026).
# Un seul simulateur ne fait pas deux vols à la fois : même simulateur, même avion et début à moins de DOUBLON_MS d'un vol déjà
# reçu de l'enregistreur = doublon, refusé (409 : l'enregistreur range le vol dans `rejets/` avec la raison).
DOUBLON_MS = 5000


def _refuser_doublon(connexion: sqlite3.Connection, uuid: str, entete: dict, avion: str) -> None:
    autre = connexion.execute(
        "SELECT uuid, debut_utc FROM vols WHERE uuid != ? AND simulateur = ? AND avion = ? AND enregistreur != ? "
        "AND debut_utc BETWEEN ? AND ? LIMIT 1",
        (uuid, entete["simulateur"], avion, ENREGISTREUR_IMPORT, entete["debut_utc"] - DOUBLON_MS, entete["debut_utc"] + DOUBLON_MS)).fetchone()
    if autre is not None:
        ecart = abs(autre["debut_utc"] - entete["debut_utc"])
        raise Conflit(f"doublon du vol {autre['uuid'][:8]} (même avion, début à {ecart} ms) : deux enregistreurs lancés en même temps ?")


def deposer_lot(connexion: sqlite3.Connection, uuid: str, numero: int, lot: dict, maintenant: int | None = None) -> str:
    """'recu' ou 'deja_recu' (même contenu). Un autre contenu sous le même numéro est un conflit (bug de l'émetteur)."""
    maintenant = maintenant_ms() if maintenant is None else maintenant
    empreinte = reception.empreinte(lot)
    contenu = zlib.compress(_json(lot).encode("utf-8"), 6)
    with ecriture(connexion):
        vol = connexion.execute("SELECT id, statut, lots_annonces FROM vols WHERE uuid = ?", (uuid,)).fetchone()
        if vol is None:
            raise Introuvable("en-tête du vol non reçu")
        existant = connexion.execute("SELECT empreinte FROM lots WHERE vol_id = ? AND numero = ?",
                                     (vol["id"], numero)).fetchone()
        if existant is not None:
            if existant["empreinte"] != empreinte:
                raise Conflit(f"lot {numero} déjà reçu avec un autre contenu")
            connexion.execute("UPDATE vols SET derniere_activite = ? WHERE id = ?", (maintenant, vol["id"]))
            return "deja_recu"
        if vol["lots_annonces"] is not None and numero >= vol["lots_annonces"]:
            raise Conflit(f"lot {numero} au-delà des {vol['lots_annonces']} lots annoncés à la fin du vol")
        connexion.execute("INSERT INTO lots (vol_id, numero, empreinte, nb_echantillons, contenu) VALUES (?, ?, ?, ?, ?)",
                          (vol["id"], numero, empreinte, len(lot["echantillons"]), contenu))
        connexion.execute("UPDATE vols SET derniere_activite = ? WHERE id = ?", (maintenant, vol["id"]))
        _nouvelle_version(connexion)
        return "recu"


def cloturer(connexion: sqlite3.Connection, uuid: str, fin: dict, maintenant: int | None = None) -> tuple[str, int]:
    """Clôt le vol si tous les lots 0..N-1 sont là. Renvoie ('termine' | 'deja_termine', id du vol)."""
    maintenant = maintenant_ms() if maintenant is None else maintenant
    statut = "interrompu" if fin["interrompu"] else "termine"
    with ecriture(connexion):
        vol = connexion.execute("SELECT * FROM vols WHERE uuid = ?", (uuid,)).fetchone()
        if vol is None:
            raise Introuvable("vol inconnu")
        presents = {ligne[0] for ligne in connexion.execute("SELECT numero FROM lots WHERE vol_id = ?", (vol["id"],))}
        manquants = [n for n in range(fin["lots"]) if n not in presents]
        if manquants:
            raise Conflit("lots manquants", manquants)
        en_trop = sorted(n for n in presents if n >= fin["lots"])
        if en_trop:
            raise Conflit(f"lots {en_trop} au-delà du nombre annoncé ({fin['lots']})")
        deja = (vol["statut"], vol["lots_annonces"], vol["fin_utc"], vol["cause_fin"]) == \
               (statut, fin["lots"], fin["fin_utc"], fin["cause"])
        if deja:
            connexion.execute("UPDATE vols SET derniere_activite = ? WHERE id = ?", (maintenant, vol["id"]))
            return "deja_termine", vol["id"]
        connexion.execute("UPDATE vols SET statut = ?, fin_utc = ?, cause_fin = ?, lots_annonces = ?, "
                          "derniere_activite = ? WHERE id = ?",
                          (statut, fin["fin_utc"], fin["cause"], fin["lots"], maintenant, vol["id"]))
        _nouvelle_version(connexion)
        return "termine", vol["id"]
