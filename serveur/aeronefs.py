"""Classement des avions : type d'aéroplane → famille → sous-type, et nom simplifié. Module pur.

Les noms bruts sont ceux du simulateur (« C172SP G1000 Cargo », « Cessna Skyhawk G1000 Aso » : FsHub les tronque à 24 caractères) :
une quinzaine d'écritures pour un même Cessna 172. On classe d'après le **désignateur OACI** (FsHub le donne ; l'enregistreur l'envoie dans
`modele_brut`, « ATCCOM.AC_MODEL C172.0.text »), à défaut d'après des motifs sur le nom.

    Type d'aéroplane   « Avion de ligne »
      Famille          « Airbus A320 »
        Sous-type      « Airbus A320neo », « Airbus A320neo VIP » : le modèle précis (variante) et sa configuration (skis, cargo, VIP…)

Pour ajouter un avion ou corriger un classement : modifier le tableau FAMILLES ci-dessous, puis `sudo systemctl restart cockpit-web`
(rien n'est stocké : le classement est calculé à chaque lecture). Un avion inconnu tombe dans le type « Autre », famille = son nom FsHub
ou son titre : rien n'est perdu, il reste à le ranger.
"""

from __future__ import annotations

import re

# (identifiant, nom, couleur) ; l'ordre est celui du menu. Les couleurs colorent aussi les traces de la carte.
TYPES = (
    ("leger", "Avion léger", "#1c7ed6"),
    ("turbo", "Turbopropulseur", "#e8590c"),
    ("jet", "Jet d'affaires", "#7048e8"),
    ("ligne", "Avion de ligne", "#0c8599"),
    ("militaire", "Militaire", "#c92a2a"),
    ("voltige", "Voltige et expérimental", "#f08c00"),
    ("amphibie", "Hydravion et amphibie", "#37b24d"),
    ("historique", "Historique", "#a0522d"),
    ("helico", "Hélicoptère", "#d6336c"),
    ("planeur", "Planeur et ultraléger", "#5c940d"),
    ("autre", "Autre", "#868e96"),
)
TYPE_PAR_ID = {t[0]: (rang, t[1], t[2]) for rang, t in enumerate(TYPES)}
TYPE_INCONNU = "autre"

# Désignateurs OACI qui ne désignent pas un avion précis (FsHub y range ce qui n'a pas de code) : on regarde alors le nom.
OACI_GENERIQUES = {"", "????", "ZZZZ", "HXC", "UNKNOWN", "NONE"}

# (famille, type, désignateurs OACI, motifs sur le nom, variantes {OACI: variante})
# Une variante qui commence par « ~ » se colle au nom (« Airbus A320 » + « ~neo » → « Airbus A320neo »), sinon elle s'ajoute avec une espace.
FAMILLES = (
    # --- avions légers à piston
    ("Cessna 172", "leger", ("C172",), (r"\bc172", r"skyhawk"), {}),
    ("Cessna 152", "leger", ("C152",), (r"\bc?152\b",), {}),
    ("Cessna 185", "leger", ("C185",), (r"\bc185",), {}),
    ("Cessna 400", "leger", ("COL4",), (r"\bc400", r"corvalis"), {}),
    ("Diamond DA40", "leger", ("DA40",), (r"\bda-?40",), {}),
    ("Diamond DA62", "leger", ("DA62",), (r"\bda-?62",), {}),
    ("Robin DR400", "leger", ("DR40",), (r"\bdr-?400",), {}),
    ("Beechcraft Bonanza", "leger", ("BE36",), (r"bonanza",), {}),
    ("Piper Dakota", "leger", ("P28B",), (r"\bpa-?28", r"dakota"), {}),
    ("Edgley Optica", "leger", ("OPCA",), (r"optica",), {}),
    ("CubCrafters XCub", "leger", ("CC19",), (r"xcub",), {}),
    ("DHC-2 Beaver", "leger", ("DHC2",), (r"\bdhc-?2\b", r"beaver"), {}),
    ("Pilatus PC-6 Porter", "leger", ("PC6P",), (), {}),
    ("Paulistinha CAP-4", "leger", ("PAUL",), (r"cap-?4\b", r"paulistinha"), {}),
    ("PZL Wilga", "leger", ("PZ04",), (r"wilga", r"draco"), {}),
    # --- voltige et expérimental
    ("Extra 330", "voltige", (), (r"extra\s*330",), {}),
    ("Pitts Special", "voltige", ("PTS1", "PTS2"), (r"pitts",), {"PTS1": "S-1", "PTS2": "S-2"}),
    ("Mudry CAP 10", "voltige", ("CP10",), (r"cap-?10",), {}),
    ("MXS", "voltige", ("MXS",), (r"\bmxs\b", r"mxs-r"), {}),
    ("Ornithopter", "voltige", (), (r"ornithopter",), {}),
    # --- planeurs et ultralégers
    ("DG-1001", "planeur", ("DG1T",), (r"\bdg-?1001",), {}),
    ("Flight Design CT", "planeur", ("FDCT",), (r"flightdesign", r"flight design"), {}),
    ("Aveko VL-3", "planeur", ("VL3",), (r"\bvl-?3\b",), {}),
    ("Zlin Savage", "planeur", ("SAVG",), (r"savage",), {}),
    # --- turbopropulseurs
    ("Socata TBM 930", "turbo", ("TBM9",), (r"\btbm",), {}),
    ("Pilatus PC-12", "turbo", ("PC12",), (r"\bpc-?12",), {}),
    ("Beechcraft King Air", "turbo", ("B350",), (r"king\s*air",), {}),
    ("Cessna Caravan", "turbo", ("C208",), (r"\bc?208b?\b", r"caravan"), {}),
    ("DHC-6 Twin Otter", "turbo", ("DHC6",), (r"\bdhc-?6", r"twin otter"), {}),
    ("Pilatus PC-6 Turbo Porter", "turbo", ("PC6T",), (r"turbo porter",), {}),
    ("Air Tractor AT-802", "turbo", ("AT8T",), (r"\bat-?802",), {}),
    # --- jets d'affaires
    ("Cirrus Vision Jet", "jet", ("SF50",), (r"vision jet", r"\bsf-?50"), {}),
    ("Cessna Citation CJ4", "jet", ("C25C",), (r"\bcj4", r"citation"), {}),
    # --- avions de ligne
    ("Airbus A320", "ligne", ("A20N", "A320"), (r"\ba-?320",), {"A20N": "~neo", "A320": "~ceo"}),
    ("Airbus A310", "ligne", ("A310",), (r"\ba-?310",), {}),
    ("Boeing 737", "ligne", ("B38M",), (r"\b737",), {"B38M": "MAX 8"}),
    ("Boeing 747", "ligne", ("B748",), (r"\b747",), {"B748": "~-8"}),
    # --- militaires
    ("Boeing F/A-18 Super Hornet", "militaire", ("F18S",), (r"f/?a-?18", r"super\s*hornet"), {}),
    ("Aero L-39 Albatros", "militaire", ("L39",), (r"\bl-?39",), {}),
    ("Fairchild A-10", "militaire", ("A10",), (r"\ba-?10c?\b", r"thunderbolt"), {}),
    ("Airbus A400M", "militaire", ("A400",), (r"a-?400m?",), {}),
    # --- hydravions et amphibies
    ("Canadair CL-415", "amphibie", ("CL2T",), (r"\bcl-?415",), {}),
    ("Grumman Goose", "amphibie", ("G21",), (r"goose",), {}),
    # --- historiques
    ("Douglas DC-3", "historique", ("DC3",), (r"\bdc-?3\b",), {}),
    ("North American P-51 Mustang", "historique", ("P51",), (r"\bp-?51", r"mustang"), {}),
    ("North American T-6 Texan", "historique", ("T6",), (r"\bt-?6\b", r"texan"), {}),
    ("Spirit of St. Louis", "historique", (), (r"spirit of st",), {}),
    # --- hélicoptères
    ("Guimbal Cabri G2", "helico", ("G2CA",), (r"cabri",), {}),
    ("Robinson R66", "helico", ("R66",), (r"\br-?66\b",), {}),
)

# Configurations reconnues dans le nom (équipement, puis mission) : « Skis », « Roues », « Cargo », « VIP »… Les noms tronqués par FsHub
# (« Twin Otter Whe », « Twin Otter Flo ») sont reconnus. Les liveries (« Asobo », « Microsoft », « Livery ») ne comptent pas.
EQUIPEMENTS = (
    (r"\bskis?\b", "Skis"),
    (r"\bflo(at|ats|ats?)?\b", "Flotteurs"),
    (r"\bwhe(el|els)?\b|\bwheels?\b", "Roues"),
)
MISSIONS = (
    (r"\bvip\b", "VIP"),
    (r"cargo", "Cargo"),
    (r"passeng|\bpax\b", "Passagers"),
    (r"fire\s*fight|firefight|\bfire\b", "Lutte incendie"),
    (r"ambulance|\bmedic", "Médical"),
    (r"advertis", "Publicité"),
    (r"scientific", "Recherche"),
    (r"spray", "Épandage"),
    (r"red\s*bull", "Red Bull"),
    (r"\brace\b|\breno\b", "Course"),
    (r"private", "Privé"),
)

_COMPILE = [(nom, type_, set(oaci), [re.compile(m, re.I) for m in motifs], variantes) for nom, type_, oaci, motifs, variantes in FAMILLES]
_EQUIP = [(re.compile(m, re.I), nom) for m, nom in EQUIPEMENTS]
_MISSIONS = [(re.compile(m, re.I), nom) for m, nom in MISSIONS]
_MODELE_BRUT = re.compile(r"AC_MODEL\s+([A-Za-z0-9]+)")


def _oaci(avion: dict) -> str:
    """Désignateur OACI : celui que FsHub donne, sinon celui du `modele_brut` de l'enregistreur (« ATCCOM.AC_MODEL C172.0.text »)."""
    direct = (avion.get("icao") or "").strip().upper()
    if direct:
        return direct
    trouve = _MODELE_BRUT.search(avion.get("modele_brut") or "")
    return trouve.group(1).upper() if trouve else ""


def _famille(avion: dict):
    oaci = _oaci(avion)
    texte = " ".join(str(avion.get(c) or "") for c in ("titre", "modele_brut"))
    if oaci and oaci not in OACI_GENERIQUES:
        for entree in _COMPILE:
            if oaci in entree[2]:
                return entree, oaci
    for entree in _COMPILE:                                   # pas de code utilisable (ou code inconnu) : le nom
        if any(m.search(texte) for m in entree[3]):
            return entree, oaci
    return None, oaci


def configuration(titre: str) -> str:
    """« Skis », « Cargo », « Roues Passagers »… d'après le titre ; chaîne vide pour la configuration de base."""
    elements = []
    for liste in (_EQUIP, _MISSIONS):
        for motif, nom in liste:
            if motif.search(titre or ""):
                elements.append(nom)
                break
    return " ".join(elements)


def _assembler(base: str, complement: str) -> str:
    if not complement:
        return base
    return base + complement[1:] if complement.startswith("~") else f"{base} {complement}"


def classer(avion: dict | None) -> dict:
    """{type, type_nom, couleur, rang, famille, sous_type, nom} d'un avion (dict de l'en-tête : titre, modele_brut, icao…).
    `nom` est le nom simplifié : la famille, plus la variante et la configuration quand il y en a ; `sous_type` ce qui s'y ajoute
    (« neo VIP », « Skis »), « Standard » pour la version de base."""
    avion = avion or {}
    entree, oaci = _famille(avion)
    titre = avion.get("titre") or ""
    config = configuration(titre)
    if entree is None:                      # avion inconnu : rangé sous « Autre », sous son propre nom
        type_id = TYPE_INCONNU
        famille = (titre or avion.get("modele_brut") or "Avion inconnu").strip()
        variante = ""
    else:
        famille, type_id, _, _, variantes = entree
        variante = variantes.get(oaci, "")
    rang, type_nom, couleur = TYPE_PAR_ID[type_id]
    if entree is None:                      # le titre est déjà le nom complet : on n'y rajoute pas sa configuration
        return {"type": type_id, "type_nom": type_nom, "couleur": couleur, "rang": rang, "famille": famille, "sous_type": "Standard", "nom": famille}
    nom = _assembler(_assembler(famille, variante), config)
    reste = nom[len(famille):].strip()
    return {"type": type_id, "type_nom": type_nom, "couleur": couleur, "rang": rang, "famille": famille,
            "sous_type": reste or "Standard", "nom": nom}
