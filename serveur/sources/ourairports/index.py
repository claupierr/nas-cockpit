"""OurAirports : index des aéroports (recherche par code et par proximité) et localisation d'un contact (aéroport, piste, mesures)."""

from __future__ import annotations

import math
from collections import defaultdict

from .modele import Aeroport, CASE_DEG, ECART_AXE_MAX_M, ECART_CAP_MAX, FT_PAR_M, MARGE_APRES_M, MARGE_AVANT_M, RANG_TYPE, RAYON_AEROPORT_ATTENDU_KM, RAYON_AEROPORT_KM, _mesure, _piste, cap_de_piste, distance_km, ecart_cap


class Base:
    """Index des aéroports : recherche par code (ident, ICAO, GPS, IATA, local) et par proximité."""

    def __init__(self, aeroports: list[Aeroport]):
        self.aeroports = aeroports
        self._pistes: dict[str, tuple] = {}
        self._codes: dict[str, list[Aeroport]] = defaultdict(list)
        self._cases: dict[tuple[int, int], list[Aeroport]] = defaultdict(list)
        for a in aeroports:
            for code in {a.ident, a.icao, a.iata}:
                if code:
                    self._codes[code.upper()].append(a)
            self._cases[self._case(a.lat, a.lng)].append(a)

    @staticmethod
    def _case(lat: float, lng: float) -> tuple[int, int]:
        return math.floor(lat / CASE_DEG), math.floor(lng / CASE_DEG)

    def pistes_de(self, aeroport: Aeroport) -> tuple:
        """Pistes d'un aéroport (converties à la première demande : 48 000 lignes ne sont pas toutes utiles)."""
        if aeroport.ident not in self._pistes:
            self._pistes[aeroport.ident] = tuple(_piste(b) for b in aeroport.brutes)
        return self._pistes[aeroport.ident]

    def par_code(self, code: str | None) -> Aeroport | None:
        """Aéroport d'un code ICAO, IATA ou local ; si plusieurs, le plus important (grand aéroport avant petit terrain)."""
        if not code:
            return None
        candidats = self._codes.get(code.strip().upper())
        return min(candidats, key=lambda a: RANG_TYPE.get(a.type, 9)) if candidats else None

    def proches(self, lat: float, lng: float, rayon_km: float) -> list[tuple[float, Aeroport]]:
        """Aéroports à moins de `rayon_km`, du plus proche au plus éloigné."""
        n = max(1, math.ceil(rayon_km / 111 / CASE_DEG / max(0.2, math.cos(math.radians(lat)))))
        i0, j0 = self._case(lat, lng)
        trouves = []
        for i in range(i0 - n, i0 + n + 1):
            for j in range(j0 - n, j0 + n + 1):
                for a in self._cases.get((i, j), ()):
                    d = distance_km(lat, lng, a.lat, a.lng)
                    if d <= rayon_km:
                        trouves.append((d, a))
        return sorted(trouves, key=lambda x: x[0])

    def _piste(self, aeroport: Aeroport, lat: float, lng: float, cap: float | None) -> dict | None:
        """Meilleure piste de l'aéroport pour ce point et ce cap, ou None. Pistes à coordonnées : le point doit être sur l'axe (écart et
        position limités) et le cap compatible ; sans coordonnées : la piste dont le cap est le plus proche de celui de l'avion."""
        meilleur = None
        for piste in self.pistes_de(aeroport):
            if piste.fermee:
                continue
            for de, vers in ((piste.a, piste.b), (piste.b, piste.a)):
                if not de.ident:
                    continue
                if piste.avec_coordonnees:
                    m = _mesure(piste, de, vers, lat, lng)
                    if cap is not None and ecart_cap(cap, m["cap_piste"]) > ECART_CAP_MAX:
                        continue
                    if abs(m["droite_m"]) > ECART_AXE_MAX_M or not -MARGE_AVANT_M <= m["le_long_m"] <= m["longueur_m"] + MARGE_APRES_M:
                        continue
                    note = (abs(m["droite_m"]), ecart_cap(cap, m["cap_piste"]) if cap is not None else 0.0)
                    resultat = {"piste": de.ident, "fiable": True, "decale_ft": de.decale_ft, "longueur_ft": piste.longueur_ft,
                                "distance_seuil_ft": (m["le_long_m"] * FT_PAR_M) - de.decale_ft, "ecart_axe_ft": m["droite_m"] * FT_PAR_M,
                                "depuis_bout_ft": m["le_long_m"] * FT_PAR_M,
                                "restant_ft": (m["longueur_m"] - m["le_long_m"]) * FT_PAR_M, "_note": (0, *note)}
                elif cap is not None and cap_de_piste(de) is not None and ecart_cap(cap, cap_de_piste(de)) <= ECART_CAP_MAX:
                    resultat = {"piste": de.ident, "fiable": False, "decale_ft": None, "longueur_ft": piste.longueur_ft, "distance_seuil_ft": None,
                                "depuis_bout_ft": None, "ecart_axe_ft": None, "restant_ft": None, "_note": (1, ecart_cap(cap, cap_de_piste(de)), 0.0)}
                else:
                    continue
                if meilleur is None or resultat["_note"] < meilleur["_note"]:
                    meilleur = resultat
        if meilleur:
            meilleur.pop("_note")
        return meilleur

    def localiser(self, lat: float, lng: float, cap: float | None = None, attendu: str | None = None) -> dict | None:
        """{aeroport, piste, fiable, distance_seuil_ft, depuis_bout_ft, ecart_axe_ft, restant_ft, longueur_ft, seuil_decale_ft, distance_km} d'un point.
        `attendu` : code d'aéroport connu par ailleurs (FsHub), préféré s'il est proche. None si aucun aéroport n'est à moins de RAYON_AEROPORT_KM."""
        candidats = []
        voulu = self.par_code(attendu)
        if voulu is not None and distance_km(lat, lng, voulu.lat, voulu.lng) <= RAYON_AEROPORT_ATTENDU_KM:
            candidats.append((distance_km(lat, lng, voulu.lat, voulu.lng), voulu))
        candidats += [c for c in self.proches(lat, lng, RAYON_AEROPORT_KM) if c[1] != voulu]
        if not candidats:
            return None
        # un aéroport sur lequel une piste correspond passe avant un aéroport plus proche mais sans piste reconnue (héliport voisin, par exemple)
        for ordre, (d, a) in enumerate(candidats):
            trouve = self._piste(a, lat, lng, cap)
            if trouve and (trouve["fiable"] or ordre == 0 or a is voulu):
                return {"aeroport": a.bref(), **{k: trouve[k] for k in ("piste", "fiable", "distance_seuil_ft", "depuis_bout_ft", "ecart_axe_ft", "restant_ft", "longueur_ft")},
                        "seuil_decale_ft": trouve["decale_ft"], "distance_km": round(d, 2)}
        d, a = candidats[0]
        return {"aeroport": a.bref(), "piste": None, "fiable": False, "distance_seuil_ft": None, "depuis_bout_ft": None, "ecart_axe_ft": None,
                "restant_ft": None, "longueur_ft": None, "seuil_decale_ft": None, "distance_km": round(d, 2)}
