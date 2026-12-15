"""Normalización de títulos y cruce local con la lista de pendientes."""

from collections import defaultdict
from collections.abc import Callable, Iterable
from json import dumps
from unicodedata import category, normalize

from .errors import UsageError


def key(s: str) -> str:
    """Conserva las fronteras entre palabras al quitar tildes y puntuación."""
    chars = (
        c if c.isalpha() or c.isdecimal() else " "
        for c in normalize("NFD", s.lower())
        if category(c) != "Mn"
    )
    return " ".join("".join(chars).split())


def check_format(value: str) -> list[str]:
    if not value:
        return []
    tags = []
    for part in value.split(","):
        tag = key(part)
        if tag == "v o s e":
            tag = "vose"
        if tag not in {"vose", "sub esp", "imax", "4dx", "dolby", "doblada", "3d"}:
            raise UsageError(
                f"formato no reconocido {dumps(part, ensure_ascii=False)}. "
                "Usa VOSE, SUB ESP, IMAX, 4DX, Dolby, doblada o 3D"
            )
        tags.append(tag)
    return tags


def has_tags(version: str, tags: list[str]) -> bool:
    if not tags:
        return True
    label = key(version)
    words = set(label.split())
    if " v o s e " in f" {label} ":
        words.add("vose")
    # Los subtítulos en español no acreditan el idioma de la pista de audio.
    if "sub esp" in tags and (
        "vose" in words or " sub esp " in f" {label} " or " sub espanol " in f" {label} "
    ):
        words.add("sub esp")
    if "doblado" in words:
        words.add("doblada")
    return words.issuperset(tags)


def match_listings(watchlist: dict, shows: Iterable[dict] = ()) -> Callable[[dict], bool]:
    """Descarta homónimos en toda la cartelera antes de aplicar los filtros."""
    confirmed = set()
    rows = defaultdict(set)
    for index, film in enumerate(watchlist.get("films", [])):
        if film.get("cartelera_id", 0) > 0:
            confirmed.add(film["cartelera_id"])
            continue
        for prefix in ("", "export_"):
            name = key(film.get(prefix + "name", ""))
            year = film.get(prefix + "year", 0)
            if name and year > 0:
                rows[name, year].add(index)

    def lookup(show: dict) -> int | None:
        # Ambos títulos tienen que identificar una sola fila de la exportación.
        found = set()
        for field in ("title", "original"):
            found.update(rows.get((key(show.get(field, "")), show.get("year", 0)), ()))
        return found.pop() if len(found) == 1 else None

    ids = defaultdict(set)
    for show in shows:
        if show.get("film_id", 0) > 0 and (row := lookup(show)) is not None:
            ids[row].add(show["film_id"])

    def match(show: dict) -> bool:
        if show.get("film_id") in confirmed:
            return True
        row = lookup(show)
        return row is not None and len(ids[row]) <= 1

    return match
