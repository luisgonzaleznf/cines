"""Orígenes municipales sin conexión. Obra derivada de NGMEP e IGR-PO (CC BY 4.0)."""

import csv
from collections import defaultdict
from functools import cache
from importlib.resources import files
from math import asin, cos, radians, sin, sqrt

from .coincidencias import key
from .errors import UsageError

# Los nombres unidos por / ya están en el nomenclátor. Estas variantes de uso
# habitual se identifican por INE, sin sustituir el nombre de la fuente.
_NAMES = {
    "01059": ("Vitoria", "Gasteiz"),
    "07026": ("Eivissa/Ibiza",),
    "07032": ("Maó/Mahón",),
    "07040": ("Palma de Mallorca",),
    "08101": ("L'Hospitalet",),
    "08279": ("Tarrasa",),
    "12040": ("Castellón",),
    "15030": ("A Coruña/La Coruña",),
    "17079": ("Gerona",),
    "25120": ("Lérida",),
    "32054": ("Orense",),
    "33024": ("Gijón/Xixón",),
    "33044": ("Oviedo/Uviéu",),
    "35016": ("Las Palmas",),
    "38023": ("La Laguna",),
    "46145": ("Játiva",),
    "48013": ("Baracaldo",),
    "48020": ("Bilbao/Bilbo",),
    "48044": ("Guecho",),
}
_PROVINCES = {
    "07": ("Islas Baleares", "Baleares", "Balears"),
    "15": ("La Coruña",),
    "17": ("Gerona",),
    "20": ("Guipúzcoa",),
    "25": ("Lérida",),
    "31": ("Nafarroa",),
    "32": ("Orense",),
    "33": ("Asturies",),
    "38": ("Tenerife",),
    "48": ("Vizcaya",),
}
_ARTICLES = set("el la los las a o as os l els les es sa ses s eth era".split())


def distance(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distancia en kilómetros sobre una Tierra esférica, sin estimar un trayecto."""
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    h = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * 6371.0088 * asin(min(1.0, sqrt(h)))


def _forms(name: str) -> set[str]:
    parts = name.split("/")
    forms = {key(name)}
    if len(parts) == 2:
        forms.add(key(" ".join(reversed(parts))))
    for part in parts:
        value = key(part)
        forms.add(value)
        article, _, rest = value.partition(" ")
        if article in _ARTICLES and rest:
            forms.update((rest, f"{rest} {article}"))
    return forms


@cache
def _index():
    towns = {}
    provinces = {}
    names = defaultdict(set)
    path = files("cines").joinpath("datos", "municipios.csv")
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(line for line in stream if not line.startswith("#"))
        for row in rows:
            ine = row["ine"]
            province = ine[:2]
            towns[ine] = {
                "ine": ine,
                "nombre": row["nombre"],
                "provincia": row["provincia"],
                "lat": float(row["lat"]),
                "lng": float(row["lng"]),
            }
            if province not in provinces:
                provinces[province] = _forms(row["provincia"])
                provinces[province].update(map(key, _PROVINCES.get(province, ())))
            for name in (row["nombre"], *_NAMES.get(ine, ())):
                for variant in _forms(name):
                    names[variant].add(ine)
    return towns, provinces, dict(names)


def resolve(name: str) -> dict | None:
    """Resuelve un municipio y, si se indica tras una coma, su provincia."""
    towns, provinces, names = _index()
    term = key(name)
    province = ""
    # Hay nombres oficiales con comas, además de artículos pospuestos.
    if term not in names and "," in name:
        town, _, suffix = name.rpartition(",")
        term, province = key(town), key(suffix)
        if not province:
            return None
    ids = names.get(term, set())
    if not ids and len(term) >= 4:
        # Un término incompleto como «Aguilar» permite ofrecer alternativas,
        # nunca elegir automáticamente el único parecido por prefijo o edición.
        prefix = term + " "
        options = {ine for label, group in names.items() if label.startswith(prefix) for ine in group}
        if len(options) > 1:
            ids = options
    if province:
        ids = {ine for ine in ids if province in provinces[ine[:2]]}
    if not ids:
        return None
    if len(ids) > 1:
        # «Granada» es un nombre completo. «La Granada» pierde su artículo
        # solo cuando la provincia indicada permite identificarla.
        official = {i for i in ids if term in map(key, towns[i]["nombre"].split("/"))}
        ids = official or ids
    if len(ids) > 1:
        labels = sorted(f"{towns[i]['nombre']}, {towns[i]['provincia']}" for i in ids)
        raise UsageError(
            "municipio ambiguo. Indica nombre y provincia, por ejemplo " + " o ".join(labels[:10])
        )
    return towns[next(iter(ids))].copy()
