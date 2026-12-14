"""Cartelera semanal de Multicines Norte, Vigo. Una sede con dos referencias."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .. import programacion, registro
from ..coincidencias import key
from ..errors import SchemaError, UpstreamError
from .util import DAYS, MONTHS, duration_for, fetch, listing, text

URL = "https://multicinesnorte.eu/"
_ADDRESSES = {609: "via norte 22", 15843582: "rua via nte 22"}
_IMAGE = re.compile(
    r"https://multicinesnorte\.eu/wp-content/uploads/([0-9]{4})/(0[1-9]|1[0-2])/([^/?#]{1,220})"
)
_TIME = re.compile(r"((?:[01][0-9]|2[0-3]):[0-5][0-9])\s*h(?: (VOSE))?", re.I)


def _venue(cinemas):
    seen = set()
    for item in cinemas:
        cid = item.get("id")
        if cid not in _ADDRESSES:
            continue
        if (
            cid in seen
            or key(item.get("nombre") or "") != "multicines norte"
            or key(item.get("localidad_nombre") or "") != "vigo"
            or key(item.get("direccion") or "") != _ADDRESSES[cid]
            or item.get("codigo_postal") != "36204"
            or item.get("recinto_id", f"cc-{cid}") != f"cc-{cid}"
        ):
            return None
        seen.add(cid)
    return 609 if 609 in seen else next(iter(seen), None)


def _day(label, today, year, month):
    # La tabla no indica el año. Exigir día de semana y de mes en una ventana
    # menor que un mes y un cartel reciente de la propia web.
    m = re.fullmatch(r"([a-z]+) ?([0-9]{1,2})(?: de ([a-z]+))?", key(label))
    if not m:
        return None
    for offset in range(-6, 14):
        day = today + timedelta(days=offset)
        name = MONTHS[day.month - 1]
        if (
            day.day == int(m[2])
            and DAYS[day.weekday()] == m[1]
            and (not m[3] or m[3] in (name, name[:3]))
            and 0 <= (day.year - year) * 12 + day.month - month <= 3
        ):
            return day
    return None


def _minutes(fields):
    values = [s for s in fields if key(s).startswith("duracion ")]
    if len(values) != 1:
        return 0
    m = re.fullmatch(
        r"Duración:\s*(?:([1-9][0-9]?)h(?:([0-5][0-9])min)?|([1-9][0-9]{0,3}) minutos)\.?",
        values[0],
        re.I,
    )
    if not m:
        return 0
    minutes = int(m[1] or 0) * 60 + int(m[2] or m[3] or 0)
    return minutes if minutes <= 1440 else 0


def _details(card, following, poster):
    fields = [text(p) for p in card.select("p")]
    if len(fields) >= 2 and key(fields[1]).startswith(("director ", "direccion ")):
        return fields[0], _minutes(fields)
    concert = [text(li) for li in card.select("li")]
    if fields and any(key(s) == "genero concierto" for s in concert):
        return fields[0], _minutes(concert)
    # Algunas fichas colocan la descripción debajo de la tabla horaria.
    # El título de esa tabla debe coincidir con el cartel de la anterior.
    if following is not None and not _hidden(following):
        tables = following.select("table.alignleft")
        if (
            len(tables) == 1
            and not _hidden(tables[0])
            and not any(_hidden(n) for n in tables[0].parents)
        ):
            fields = [text(c) for c in tables[0].select("td")]
            if (
                len(fields) >= 2
                and key(fields[1]).startswith(("director ", "direccion "))
                and (key(poster) + " ").startswith(key(fields[0]) + " ")
            ):
                return fields[0], _minutes(fields)
    return "", 0


def _hidden(node):
    return (
        node.has_attr("hidden")
        or node.get("aria-hidden") == "true"
        or any(c.startswith("vc_hidden-") for c in node.get("class", []))
        or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", node.get("style", ""), re.I)
    )


def _masked(cell):
    return _hidden(cell) or cell.find(_hidden) is not None


def parse(html, today):
    doc = BeautifulSoup(html, "html.parser")
    for node in doc.select("script, style, svg, template, noscript"):
        node.decompose()
    if (
        [e.get("href") for e in doc.select('link[rel="canonical"]')] != [URL]
        or [key(text(e)) for e in doc.select("title")]
        != ["multicines norte cine de autor y alternativo de vigo"]
        or [key(text(e)) for e in doc.select("h1")] != ["cartelera de la semana"]
    ):
        raise SchemaError("No se pudo identificar la cartelera de Multicines Norte.")
    cards = doc.select("div.full_section_inner")
    if not 0 < len(cards) <= 300:
        raise SchemaError("Estructura inesperada en la cartelera de Multicines Norte.")
    shows = {}
    for index, card in enumerate(cards):
        tables = card.select("table:not(.alignleft)")
        images = card.select("img.vc_single_image-img")
        if len(tables) != 1 or len(images) != 1 or any(_hidden(n) for n in tables[0].parents):
            continue
        image = images[0]
        poster = image.get("alt", "")
        src = _IMAGE.fullmatch(image.get("src", ""))
        if not src or not key(poster) or image.get("title") != poster or _hidden(tables[0]):
            continue
        following = cards[index + 1] if index + 1 < len(cards) else None
        title, minutes = _details(card, following, poster)
        if not key(title) or len(title) > 512:
            continue
        timing = {} if minutes else duration_for(src[0], title, "poster_label", [poster])
        identity = key(title) + "|" + key(poster)
        for tr in tables[0].select("tr"):
            cells = tr.find_all("td", recursive=False)
            if len(cells) < 2 or _hidden(tr) or _hidden(tr.parent) or _masked(cells[0]):
                continue
            day = _day(text(cells[0]), today, int(src[1]), int(src[2]))
            if not day:
                continue
            for cell in cells[1:]:
                slot = _TIME.fullmatch(text(cell))
                if not slot or _masked(cell):
                    continue
                hour, version = slot[1], "VOSE" if slot[2] else ""
                shows[identity, day, hour, version] = (
                    listing(
                        "multicines-norte", identity, title, day, hour, minutes=minutes, version=version
                    )
                    | timing
                )
                if len(shows) > 500:
                    raise SchemaError("Demasiados pases en la cartelera de Multicines Norte.")
    return list(shows.values())


def reconcile(rows, cinemas, day, film=""):
    venue = _venue(cinemas)
    if venue is None:
        return False
    if any(r["cinema_id"] in _ADDRESSES and r["date"] == day for r in rows):
        rows.notices.append(
            "Multicines Norte de Vigo tiene dos fichas. Se conservan los pases del proveedor "
            f"sin agrupar posibles duplicados. Comprueba los horarios en {URL}"
        )
        return False
    today = datetime.now(ZoneInfo("Europe/Madrid")).date()
    try:
        shows, checked = registro.cached(
            f"multicines-norte:{today}",
            900,
            lambda: parse(fetch(URL), today),
            domain="multicinesnorte.eu",
        )
    except (registro.Unavailable, OSError, SchemaError, UpstreamError):
        rows.notices.append(f"No se pudo comprobar la cartelera de Multicines Norte de Vigo. {URL}")
        return False
    current = [r for r in shows if r["date"] == day]
    if not current:
        rows.notices.append(
            f"Multicines Norte de Vigo no muestra pases verificables para el {day}. {URL}"
        )
        return False
    target = key(film or "")
    rows.extend(
        dict(r, cinema_id=venue, source_url=URL, checked=programacion.checked(checked))
        for r in current
        if not target or target in key(r["title"])
    )
    rows.notices.append(
        "Multicines Norte de Vigo tiene dos fichas para la misma sede. "
        "La cartelera del cine se muestra una sola vez, sin atribuir salas ni entradas."
    )
    return True
