"""Cineteca Madrid. La agenda mezcla proyecciones con jornadas y música."""

import json
import re
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .. import registro
from ..coincidencias import key
from ..errors import SchemaError
from ..plazo import remaining
from .util import DAYS, MONTHS, fetch, listing, text

ROOT = "https://www.cinetecamadrid.com/"
HOME = ROOT + "programacion?to=today"
NOTICE = (
    "Información obtenida del Sitio Web. Cineteca Madrid, Madrid Destino, CC BY 4.0. "
    "Solo se incluyen proyecciones comprobadas en la agenda y en la ficha. "
    "La selección puede ser parcial. " + HOME
)
_ZONE = ZoneInfo("Europe/Madrid")
_HOUR = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
_LINE = re.compile(rf"([a-záéíóú]{{3}})-([0-9]{{1,2}}) \(({_HOUR}(?:, {_HOUR})*)\)", re.I)
_OMIT = re.compile(
    r"\b(?:cancelad[ao]s?|anulad[ao]s?|aplazad[ao]s?|suspendid[ao]s?|socios?|socias?|"
    r"sesion privada|pase privado|solo con invitacion|sesion de escucha|mesa redonda|conferencia)\b"
)


def _require(value):
    if not value:
        raise SchemaError("No se pudo verificar la programación de Cineteca Madrid.")


def _one(items):
    _require(len(items) == 1)
    return items[0]


def _url(slug):
    _require(len(slug) <= 140 and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug))
    return ROOT + "programacion/" + slug


def _document(html):
    doc = BeautifulSoup(html, "html.parser")
    for node in doc.select("template, noscript, svg, style, [hidden], [aria-hidden=true]"):
        node.decompose()
    schemas = [json.loads(n.string or "") for n in doc.select('script[type="application/ld+json"]')]
    _require(all(s.get("@context") == "https://schema.org" for s in schemas))
    site = _one(
        [item for s in schemas for item in s.get("@graph", []) if item.get("@type") == "WebSite"]
    )
    _require(site.get("url") == ROOT and site.get("alternateName") == "Cineteca Madrid")
    return doc, schemas


def _minutes(block):
    m = re.fullmatch(r"\(([1-9][0-9]{0,3})'\)", text(_one(block.select(".field-name-field-duration"))))
    _require(m and int(m[1]) <= 1440)
    return int(m[1])


def parse_index(html: str) -> list[dict]:
    doc, _ = _document(html)
    _require(key(text(_one(doc.select("title")))) == "programacion cineteca")
    cards = _one(doc.select(".view-id-schedule")).select(".views-row")
    _require(0 < len(cards) <= 60)
    result = {}
    for card in cards:
        if not card.select_one(".field-name-field-duration") or _OMIT.search(key(text(card))):
            continue
        link = _one(card.select(".field-name-node-title h2.title a[href]"))
        title, path = text(link), link["href"]
        slug = path.removeprefix("/programacion/")
        _require(key(title) and len(title) <= 512 and ROOT.rstrip("/") + path == _url(slug))
        _require(_one(card.select(".field-name-field-outstanding-image a[href]"))["href"] == path)
        slots = []
        days = _one(card.select(".field--name-field-dias-de-proyeccion"))
        for line in days.find_all("div", recursive=False):
            label = text(_one(line.select("strong")))
            month = key(label)
            value = text(line)
            _require(month in MONTHS and value.startswith(label + " : "))
            for group in re.split(r"(?<=\)), ", value[len(label) + 3 :]):
                m = _LINE.fullmatch(group)
                _require(m and 1 <= int(m[2]) <= 31)
                for hour in m[3].split(", "):
                    slots.append([MONTHS.index(month) + 1, int(m[2]), key(m[1]), hour])
        _require(0 < len(slots) <= 120)
        item = dict(slug=slug, title=title, minutes=_minutes(card), slots=slots)
        _require(result.setdefault(slug, item) == item)
    return list(result.values())


def _stamp(value):
    _require(re.fullmatch(rf"[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}T{_HOUR}:00\+0[12]00", value))
    stamp = datetime.fromisoformat(value).astimezone(_ZONE)
    _require(stamp.strftime("%Y-%m-%dT%H:%M:%S%z") == value)
    return stamp


def _sessions(block, first, last):
    # El intervalo de la ficha solo acota los años. Cada pase exige su línea visible.
    _require(0 <= (last.date() - first.date()).days <= 180)
    group = _one(block.select(".sb-sessions__items"))
    month = day = None
    shows = []
    for node in group.find_all(recursive=False):
        if node.name == "h2":
            _require("sb-sessions__date-month" in node.get("class", []))
            month, day = key(text(node)), None
            _require(month in MONTHS)
        elif node.name == "h4":
            _require("sb-sessions__date-day" in node.get("class", []))
            m = re.fullmatch(r"([a-z]+) ([0-9]{1,2})", key(text(node)))
            _require(m and month)
            year = first.year + int(MONTHS.index(month) + 1 < first.month)
            day = date(year, MONTHS.index(month) + 1, int(m[2]))
            _require(first.date() <= day <= last.date() and DAYS[day.weekday()] == m[1])
        else:
            _require(day and node.name == "ul" and "sb-sessions__date-hours" in node.get("class", []))
            _require(len(node.find_all(recursive=False)) == 2)
            hour = re.fullmatch(
                rf"({_HOUR}) h", text(_one(node.select(".sb-sessions__date-hours-hour")))
            )
            room = text(_one(node.select(".sb-sessions__date-hours-space")))
            _require(hour and room in ("Sala Azcona", "Sala Plató", "Sala Borau") and len(shows) < 120)
            shows.append((day, hour[1], room))
    _require(shows and len(shows) == len(set(shows)))
    _require(all(a[:2] <= b[:2] for a, b in zip(shows, shows[1:])))
    _require(shows[0][:2] == (first.date(), first.strftime("%H:%M")))
    _require(shows[-1][:2] == (last.date(), last.strftime("%H:%M")))
    return shows


def parse_details(html: str, item: dict) -> list[dict]:
    url = _url(item["slug"])
    doc, schemas = _document(html)
    _require(_one(doc.select('link[rel="canonical"]')).get("href") == url)
    event = _one([s for s in schemas if s.get("@type") == "VisualArtsEvent"])
    place = event.get("location", {})
    address = place.get("address", {})
    _require(
        event.get("url") == url
        and event.get("name") == item["title"]
        and event.get("organizer", {}).get("url") == ROOT
        and place.get("name") == "Cineteca Madrid"
        and key(address.get("streetAddress", "")) == "plaza de legazpi 8"
        and address.get("addressLocality") == "Madrid"
        and address.get("postalCode") == "28045"
        and address.get("addressCountry") == "ES"
    )
    if event.get("eventStatus") not in (None, "https://schema.org/EventScheduled"):
        return []
    # La taxonomía pública distingue cine de música incluso en la misma sala.
    # Leer solo el objeto JSON de la actividad. Nunca ejecutar el script.
    metas = re.findall(
        r"window\.dataLayer\.push\((\{[^\n]*?\})\);",
        " ".join(n.string or "" for n in doc.select("script:not([src])")),
    )
    meta = json.loads(_one(metas))
    _require(
        meta.get("entityBundle") == "activity"
        and meta.get("primaryCategory") == "programacion"
        and meta.get("subCategory1") == item["slug"]
    )
    taxonomy = meta["entityTaxonomy"]
    if taxonomy["category_md"].get("452") != "Cine":
        return []
    block = _one(doc.select(".node--type-activity.node--view-mode-full"))
    for related in block.select(".view-related, .node--type-activity"):
        related.decompose()
    _require(text(_one(block.select(".field-name-node-title h2.title"))) == item["title"])
    if _OMIT.search(key(text(block))) or not block.select_one(".field--name-field-director"):
        return []
    _require(
        text(_one(block.select(".field--name-field-director"))) and _minutes(block) == item["minutes"]
    )
    _require(text(_one(block.select(".field-name-field-format"))).startswith("Formato: "))
    language = text(_one(block.select(".field-name-field-language")))
    _require(language.startswith("Idioma: ") and 8 < len(language) <= 104)
    years = block.select(".field--name-field-ano-filmacion")
    year = text(_one(years)) if years else ""
    _require(not year or re.fullmatch(r"(?:18|19|20)[0-9]{2}", year))
    rows = []
    shows = _sessions(block, _stamp(event["startDate"]), _stamp(event["endDate"]))
    labels = {(d.month, d.day, DAYS[d.weekday()][:3], h) for d, h, _ in shows}
    _require(all(tuple(s) in labels for s in item["slots"]))
    for day, hour, room in shows:
        _require(room in taxonomy["area"].values())
        row = listing(
            "cineteca",
            item["slug"],
            item["title"],
            day,
            hour,
            minutes=item["minutes"],
            year=int(year or 0),
            version=language[8:],
        )
        rows.append(dict(row, room=room, film_page=url, duration_source=url))
    return rows


def schedule(today: date, day: date) -> list[dict]:
    next_read = 0.0

    def read(url):
        nonlocal next_read
        wait = next_read - time.monotonic()
        if wait > 0:
            time.sleep(remaining(wait))
        remaining()
        next_read = time.monotonic() + 1
        return fetch(url)

    host = "www.cinetecamadrid.com"
    index, _ = registro.cached(
        f"cineteca:indice:{today}", 900, lambda: parse_index(read(HOME)), domain=host
    )
    selected = []
    for item in index:
        hours = [
            hour
            for month, number, weekday, hour in item["slots"]
            if (month, number, weekday) == (day.month, day.day, DAYS[day.weekday()][:3])
        ]
        if hours:
            selected.append((item, hours))
    rows = []
    failure = None
    for item, hours in selected[:4]:
        try:
            slug = item["slug"]
            shows, _ = registro.cached(
                f"cineteca:ficha:{slug}",
                900,
                lambda item=item: parse_details(read(_url(item["slug"])), item),
                domain=host,
            )
            daily = [r for r in shows if r["date"] == day.isoformat()]
            if daily:
                _require(
                    all(r["title"] == item["title"] and r["minutes"] == item["minutes"] for r in daily)
                )
                _require(sorted(r["hour"][:5] for r in daily) == sorted(hours))
                rows.extend(daily)
        except (registro.Unavailable, SchemaError) as error:
            failure = error
            if getattr(error.__cause__, "retry_after", 0):
                break
    if failure and not rows:
        raise failure
    return rows
