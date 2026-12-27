"""Un vol FsHub (liste + trace) → vols Cockpit prêts à être enregistrés. Module pur : ne touche ni au réseau ni à la base.

Ce que FsHub ne donne pas : altitude, heure par point, g. On ne les invente pas : ces colonnes restent nulles et les pages ne montrent
que ce qui existe (vue aérienne, vitesse). Les heures sont ESTIMÉES : FsHub enregistre un point à intervalle régulier (≈ 19 s), donc
t(i) = départ + i × intervalle, et la vitesse sol d'un point se déduit de la distance entre ses voisins (± quelques nœuds).

Un vol FsHub devient autant de vols Cockpit que de tronçons retenus (fshub_traces.troncons) : FsHub a parfois collé bout à bout deux
vrais vols, ou gardé une téléportation dans un vol. Décisions de l'utilisateur (23-24/11/2026) : une téléportation SÉPARE le vol ;
tous les tronçons en mouvement sont gardés (les courts sont marqués « fragment ») ; les tronçons fantômes (avion à l'arrêt) sont écartés.
Départ et décollage vont au premier tronçon s'il commence au début de la trace ; arrivée, atterrissage et taux d'atterrissage au
dernier tronçon s'il finit à la fin de la trace.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import timedelta

import analyse
from sources.fshub import traces as fshub_traces
import geometrie
from sources import ourairports
from sources.fshub import client as source_fshub

ENREGISTREUR_IMPORT = "import-fshub"
VERSION_ANALYSE_IMPORT = 1000                  # jamais « plus ancienne » que la version d'analyse courante : pas de recalcul
ESPACE_UUID = uuid.UUID("5c0f6a52-3f0e-4a58-9d5e-2a6a8b7f4c11")
COLONNES_VIDES = ("alt_mer", "alt_sol", "vz", "g")      # derives.COLONNES, sauf vs_sol
ECART_MAX_TRACE_M = 100_000.0                  # un écart de 1 à 8 km entre points est normal ici ; les sauts sont déjà coupés
VIOLENT_FPM = -1500                            # comme le paquet analyse (contacts)


def uuid_du_vol(fshub_id: int, debut: int) -> str:
    """Identifiant stable : le même tronçon (vol FsHub, indice de son premier point) retrouve toujours le même uuid."""
    return str(uuid.uuid5(ESPACE_UUID, f"fshub:{fshub_id}:{debut}"))


def _ms(heure) -> int:
    return int(round(heure.timestamp() * 1000))


def _vitesses(pts, debut: int, fin: int, intervalle_s: float) -> list[float]:
    """Vitesse sol (kt) de chaque point du tronçon : distance entre ses voisins ÷ le temps qui les sépare."""
    resultat = []
    for i in range(debut, fin + 1):
        a, b = max(i - 1, debut), min(i + 1, fin)
        resultat.append(round(fshub_traces.distance_km(pts[a], pts[b]) / fshub_traces.KM_PAR_NM / ((b - a) * intervalle_s / 3600), 1))
    return resultat


def _avion(vol: dict, k: int, nb: int, fragment: bool) -> dict:
    appareil = vol.get("aircraft") or {}
    compagnie = vol.get("airline") or {}
    return {"titre": appareil.get("name") or appareil.get("icao_name") or "Avion inconnu", "modele_brut": appareil.get("icao_name") or appareil.get("icao"), "icao": appareil.get("icao"),
            "immatriculation": ((appareil.get("user_conf") or {}).get("tail") or None), "compagnie": compagnie.get("name") if compagnie else None,
            "numero_vol": ((vol.get("plan") or {}).get("callsign") or None),
            "source": "fshub", "fshub_id": vol["id"], "troncon": k, "troncons": nb, "fragment": fragment}


def _contact(point, t_ms: int) -> dict:
    """Décollage ou atterrissage : heure et position. Cap, vitesse air, assiette, vent et carburant de FsHub ne sont pas repris
    (comme pour les vols enregistrés, depuis le 19/12/2026) ; le cap sert seulement à reconnaître la piste (`_lieu`)."""
    return {"t": t_ms, "route": None, "vs_sol": None, "lat": point[1], "lng": point[0], "alt_mer": None}


def _lieu(base, extremite: dict, point, code):
    """Aéroport, piste et mesures d'un décollage ou d'un atterrissage : la position est celle de la trace (confondue avec `geo` de FsHub), le cap
    est le cap vrai de FsHub, le code d'aéroport de FsHub guide le choix. Sans base OurAirports : None."""
    if base is None:
        return None
    return ourairports.arrondir(base.localiser(point[1], point[0], (extremite.get("hdg") or {}).get("true"), attendu=code))


def _aeroport_declare(base, lieu: dict | None, code):
    """Aéroport du résumé : celui que la position a reconnu ; sinon celui du code FsHub (même loin de la trace) ; sinon le code seul."""
    if lieu:
        return lieu["aeroport"]
    if not code:
        return None
    trouve = base.par_code(code) if base is not None else None
    return trouve.bref() if trouve else {"ident": code, "nom": None, "ville": None, "pays": None, "iata": None, "lat": None, "lng": None, "altitude_ft": None}


def construire_vols(vol: dict, geo, piece_min_s: float = 120.0, base=None) -> list[dict]:
    """Vols Cockpit d'un vol FsHub : liste de dicts {uuid, avion, debut_ms, fin_ms, resultat, derives}, dans l'ordre. Liste vide si le
    vol n'a pas de trace utilisable ou aucune date. `base` : base OurAirports (aéroports et pistes), facultative."""
    pts = fshub_traces.points(geo)
    depart, arrivee = vol.get("departure") or {}, vol.get("arrival") or {}
    t_dep, t_arr = source_fshub._heure_utc(depart.get("time")), source_fshub._heure_utc(arrivee.get("time"))
    if len(pts) < 2 or (t_dep is None and t_arr is None):
        return []
    intervalle = fshub_traces.intervalle_s(vol.get("time"), len(pts))
    t0 = t_dep if t_dep is not None else t_arr - timedelta(seconds=(len(pts) - 1) * intervalle)     # un vol qui commence en l'air n'a pas d'heure de départ
    gardes = [t for t in fshub_traces.troncons(pts, vol.get("time"), piece_min_s) if t["statut"] != "fantome"]     # tronçons en mouvement
    vols = []
    for k, t in enumerate(gardes, 1):
        d, f = t["debut"], t["fin"]
        morceau = pts[d:f + 1]
        fragment = t["statut"] == "court"
        debut_ms = _ms(t0 + timedelta(seconds=d * intervalle))
        fin_ms = _ms(t0 + timedelta(seconds=f * intervalle))
        temps = [int(round(i * intervalle * 1000)) for i in range(len(morceau))]
        vitesses = _vitesses(pts, d, f, intervalle)
        serie = {"debut": debut_ms, "t": temps, "lat": [round(p[1], 5) for p in morceau], "lng": [round(p[0], 5) for p in morceau],
                 "sol": [None] * len(morceau), "vs_sol": vitesses, **{cle: [None] * len(morceau) for cle in COLONNES_VIDES}}
        decollages, atterrissages = [], []
        if d == 0 and depart:                                         # le tronçon commence au début de la trace : c'est le départ
            decollages.append({**_contact(morceau[0], max(debut_ms, _ms(t_dep)) if t_dep else debut_ms), "lieu": _lieu(base, depart, morceau[0], depart.get("icao"))})
        if f == len(pts) - 1 and arrivee:                             # …et finit à la fin : c'est l'arrivée
            taux = vol.get("landing_rate")
            taux = float(taux) if isinstance(taux, (int, float)) and not isinstance(taux, bool) else None
            instant = min(fin_ms, _ms(t_arr)) if t_arr else fin_ms
            atterrissages.append({**_contact(morceau[-1], max(debut_ms, instant)), "type": "atterrissage",
                                  "violent": taux is not None and taux <= VIOLENT_FPM, "crash": False, "rebonds": None, "vz_contact": taux, "g": None,
                                  "g_max_1s": None, "duree_sol_s": None, "t_fin_roulage": None, "lieu": _lieu(base, arrivee, morceau[-1], arrivee.get("icao"))})
        resume = {"nb_echantillons": len(morceau), "debut": debut_ms, "fin": fin_ms, "duree_totale_s": round(t["duree_s"], 1), "duree_pause_s": 0.0,
                  "duree_active_s": round(t["duree_s"], 1), "duree_vol_s": round(t["duree_s"], 1), "distance_nm": round(t["longueur_km"] / fshub_traces.KM_PAR_NM, 2),
                  "alt_mer_max_ft": None, "alt_sol_max_ft": None, "vitesse_sol_max_kt": max(vitesses),
                  "debut_en_vol": not decollages, "fin_en_vol": not atterrissages, "nb_decollages": len(decollages), "nb_atterrissages": len(atterrissages),
                  "debut_position": {"lat": morceau[0][1], "lng": morceau[0][0]}, "fin_position": {"lat": morceau[-1][1], "lng": morceau[-1][0]},
                  "depart": _aeroport_declare(base, decollages[0]["lieu"], depart.get("icao")) if decollages else None,
                  "arrivee": _aeroport_declare(base, atterrissages[0]["lieu"], arrivee.get("icao")) if atterrissages else None}
        resultat = {"version": VERSION_ANALYSE_IMPORT, "parametres": asdict(analyse.Parametres()), "vide": False,
                    "source": {"nom": "fshub", "fshub_id": vol["id"], "troncon": k, "troncons": len(gardes), "fragment": fragment,
                               "intervalle_estime_s": round(intervalle, 1), "depart_declare": depart.get("icao"), "arrivee_declaree": arrivee.get("icao")},
                    "resume": resume, "pauses": [], "sauts": [], "decollages": decollages, "atterrissages": atterrissages, "phases": []}
        construite = geometrie.construire([(p[1], p[0]) for p in morceau], ECART_MAX_TRACE_M)
        derives = {"serie": serie, "fenetres": []}
        if construite is not None:
            emprise, niveaux = construite
            derives["traces"] = {"emprise": [round(v, 5) for v in emprise], "niveaux": niveaux}
        vols.append({"uuid": uuid_du_vol(vol["id"], d), "avion": _avion(vol, k, len(gardes), fragment), "debut_ms": debut_ms, "fin_ms": fin_ms,
                     "resultat": resultat, "derives": derives})
    return vols
