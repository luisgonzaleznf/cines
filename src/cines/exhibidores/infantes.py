"""Sesiones de Cines 7 Infantes. Solo se consultan la portada y las fichas públicas."""

import json
import re
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .. import programacion, registro
from ..coincidencias import key
from ..errors import SchemaError
from ..plazo import budget, remaining
from ..tiempos import rfc3339
from .util import DAYS, MONTHS, fetch, listing, text

CINEMA = 16940461
DOMAIN = "www.cines7infantes.com"
ROOT = "https://" + DOMAIN
INDEX = ROOT + "/"
_ZONE = ZoneInfo("Europe/Madrid")
_DATES = re.compile(r"!filtering && isVisible\('([0-9,-]*)',showcase,coming_soon,vose\)")
_TICKET = re.compile(r"https://cines7infantes\.admit-one\.eu/\?p=tickets&perfCode=[0-9]{1,14}&lang=ESP")
_MAX_FILMS = 24


@dataclass(frozen=True)
class Template:
    cinema_id: int
    root: str
    namespace: str
    name: str
    postal: str
    towns: tuple[str, ...]
    street: str
    ticket: re.Pattern
    version: Callable[[str], tuple[str, tuple[str, ...]]]


def _version(label):
    if label.split()[:1] == ["vose"]:
        return "VOSE", ("castellano",)
    return "Doblada" if label == "doblada" else "", ("",)


_SITE = Template(
    CINEMA,
    ROOT,
    "infantes",
    "cines 7infantes",
    "26007",
    ("la rioja", "logrono"),
    "c siete infantes de lara 19",
    _TICKET,
    _version,
)


def applies(cinemas):
    matches = [c for c in cinemas if c["id"] == CINEMA]
    if len(matches) != 1:
        return False
    c = matches[0]
    return (
        key(c.get("nombre", "")) == "cines 7 infantes"
        and key(c.get("localidad_nombre", "")) == "logrono"
        and c.get("codigo_postal") == "26007"
        and key(c.get("direccion", "")) == "calle siete infantes de lara 19"
    )


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo confirmar la cartelera del cine.")


def _one(items):
    values = list(items)
    _require(len(values) == 1)
    return values[0]


def _page(html, kind, site=_SITE):
    doc = BeautifulSoup(html, "html.parser")
    script = _one(doc.select('script[type="application/ld+json"]'))
    graph = json.loads(script.string)["@graph"]
    cinema = _one(x for x in graph if x["@type"] == "MovieTheater")
    address = cinema["address"]
    _require(
        cinema["@id"] == site.root + "#cinema"
        and key(cinema["name"]) == site.name
        and address["postalCode"] == site.postal
        and key(address["addressLocality"]) in site.towns
        and key(address["streetAddress"]) == site.street
    )
    return doc, _one(x for x in graph if x["@type"] == kind)


def film_url(slug, site=_SITE):
    _require(
        isinstance(slug, str) and len(slug) <= 120 and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
    )
    return site.root + "/" + slug


def parse_index(html):
    """El calendario de cada cartel permite descartar días sin pases antes de leer la ficha."""
    doc, collection = _page(html, "ItemList")
    _require(key(text(doc.title)) == "cines 7infantes")
    films = [x["item"] for x in collection["itemListElement"] if x["@type"] == "ListItem"]
    cards = doc.select("main .main-grid-posters a.movie[href][title][x-show]")
    _require(0 < len(cards) <= 100 and len(films) <= 100)
    items = []
    for node in cards:
        dates = _DATES.fullmatch(node["x-show"])
        if not dates or not dates[1]:
            continue
        slug = node["href"].removeprefix("/")
        url = film_url(slug)
        title = text(node.select_one("figcaption h2"))
        _require(ROOT + node["href"] == url and 0 < len(title) <= 512 and title == node["title"])
        film = _one(f for f in films if f.get("url") == url)
        _require(film["@type"] == "Movie" and film["@id"] == url and film["name"] == title)
        days = [date.fromisoformat(value).isoformat() for value in dates[1].split(",")]
        items.append(dict(slug=slug, title=title, days=days, vose=node.get("data-vose") == "1"))
    names = Counter(key(x["title"]) for x in items)
    return [x for x in items if names[key(x["title"])] == 1]


def _visible(doc, site):
    records = {}
    section = _one(doc.select("section.performances-vert"))
    for header in section.select(":scope > div > time"):
        weekday, number, month, year = key(text(header)).split()
        day = date(int(year), [m[:3] for m in MONTHS].index(month) + 1, int(number))
        _require(DAYS[day.weekday()] == weekday)
        block = header.parent.find_next_sibling("div")
        _require(block)
        for link in block.find_all("a", recursive=False):
            url = link["href"]
            hour = text(_one(link.select("time")))
            stamp = day.strftime("%Y%m%d") + hour.replace(":", "") + "00"
            _require(site.ticket.fullmatch(url) and url not in records)
            _require(link.get("x-show") == f"!isPast('{stamp}')")
            label = key(text(link.select_one("small")))
            version, subtitles = site.version(label)
            records[url] = (day, hour, version, subtitles, "agotadas" not in key(text(link)))
    return records


def parse_film(html, item, site=_SITE):
    """Cruzar por sesión de taquilla, sin guardar ni visitar su enlace."""
    doc, movie = _page(html, "Movie", site)
    url = film_url(item["slug"], site)
    title = item["title"]
    double = site.namespace == "verdi-madrid" and "feature" in item
    canonical = film_url(item["feature_slug"], site) if double else url
    _require(
        movie["@id"]
        == movie["url"]
        == _one(doc.select('meta[property="og:url"]'))["content"]
        == canonical
    )
    _require(key(movie["name"]) == key(item["feature"] if double else title))
    _require(key(text(_one(doc.select("h1")))) == key(title))
    fields = {key(text(dt)): text(dt.find_next_sibling("dd")) for dt in doc.select("dl dt")}
    length = re.fullmatch(r"PT([1-9][0-9]{0,2})M", movie["duration"])
    _require(length and fields["duracion"] == length[1] + " min.")
    _require(re.fullmatch(r"[12][0-9]{3}", fields["ano"]))
    release = date.fromisoformat(movie["datePublished"]).isoformat()
    visible = _visible(doc, site)
    rows = []
    seen = set()
    for event in movie["event"]:
        _require(
            event["@type"] == "ScreeningEvent" and event["location"]["@id"] == site.root + "#cinema"
        )
        _require(event["workPresented"]["@id"] == canonical)
        offer = event["offers"]
        ticket = offer["url"]
        _require(ticket in visible)
        day, hour, version, subtitles, active = visible.pop(ticket)
        start = rfc3339(event["startDate"])
        _require(start.utcoffset() == start.astimezone(_ZONE).utcoffset())
        _require(
            start.date() == day
            and start.strftime("%H:%M") == hour
            and not start.second
            and not start.microsecond
        )
        _require(key(event.get("subtitleLanguage", "")) in subtitles)
        if not active or offer.get("availability") != "https://schema.org/InStock":
            continue
        slot = day, hour, version
        if slot in seen:
            continue
        seen.add(slot)
        row = listing(
            site.namespace,
            item["slug"],
            title,
            day,
            hour,
            # El minutaje y el estreno de una sola obra no describen el programa doble.
            year=0 if double else int(fields["ano"]),
            minutes=0 if double else int(length[1]),
            version=version,
            release="" if double else release,
        )
        rows.append(
            dict(
                row,
                cinema_id=site.cinema_id,
                original="" if double else fields.get("titulo original", ""),
                source_url=url,
            )
        )
    _require(not visible)
    return rows


def read_schedule(day, target, known, *, site=_SITE, index_url=INDEX, parser=parse_index, exact=False):
    next_request = 0.0

    def load(cache_key, url, parse):
        def read():
            nonlocal next_request
            delay = next_request - time.monotonic()
            if delay > 0:
                time.sleep(remaining(delay))
            remaining()
            next_request = time.monotonic() + 1
            try:
                return parse(fetch(url))
            except (
                ValueError,
                KeyError,
                TypeError,
                IndexError,
                AttributeError,
                RecursionError,
                OverflowError,
            ) as exc:
                raise SchemaError("Formato de cartelera inesperado.") from exc

        return registro.cached(
            site.namespace + ":" + cache_key, 1800, read, domain=site.root.removeprefix("https://")
        )

    with budget(25):
        index, _ = load("portada", index_url, parser)
        candidates = [i for i in index if "days" not in i or day in i["days"]]
        if exact and known:
            candidates = [i for i in candidates if key(i["title"]) not in known]
        candidates.sort(
            key=lambda i: (key(i["title"]) != target, key(i["title"]) in known, not i.get("vose"))
        )
        if target and (exact or any(key(i["title"]) == target for i in candidates)):
            candidates = [i for i in candidates if target in key(i["title"])]
        for pos, item in enumerate(candidates):
            if pos >= _MAX_FILMS or remaining() < 1.5:
                raise registro.Unavailable()
            slug = item["slug"]
            try:
                shows, when = load(
                    "ficha:" + slug, film_url(slug, site), lambda html, i=item: parse_film(html, i, site)
                )
            except registro.Unavailable as exc:
                if isinstance(exc.__cause__, SchemaError) or exc.__cause__ is None:
                    yield None
                    continue
                raise
            for row in shows:
                if row["date"] != day or row["title"] != item["title"]:
                    continue
                if target and not any(target in key(value) for value in (row["title"], row["original"])):
                    continue
                yield dict(row, checked=programacion.checked(when))


def reconcile(rows, day, film=""):
    """Priorizar las películas ausentes y distinguir dos versiones a la misma hora."""
    known = {}
    for row in rows:
        if row["cinema_id"] == CINEMA and row["date"] == day:
            known.setdefault(key(row["title"]), []).append(row)
    official = []
    partial = False
    try:
        for show in read_schedule(day, key(film), known):
            if show is None:
                partial = True
                continue
            existing = known.get(key(show["title"]), [])
            ids = {x.get("film_id") for x in existing}
            if len(ids) == 1 and all(not x.get("year") or x["year"] == show["year"] for x in existing):
                ident = ids.pop()
                if type(ident) is int and ident > 0:
                    show["film_id"] = ident
            official.append(show)
    except (registro.Unavailable, OSError, RuntimeError, ValueError):
        partial = True
    if partial:
        rows.notices.append(f"Cobertura parcial de Cines 7 Infantes. Comprueba los pases en {INDEX}")
    if official:
        programacion.merge(rows, official, CINEMA, rows.notices)
        rows.notices.append(
            "Pases contrastados con las fichas de Cines 7 Infantes. Confirma la disponibilidad con el cine."
        )
    return bool(official)
