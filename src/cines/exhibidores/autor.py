"""Contraste diario con las carteleras públicas de Renoir y Cine Albéniz."""

import re
from collections import defaultdict
from datetime import date, datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .. import programacion, registro
from ..coincidencias import key
from ..errors import SchemaError
from .util import DAYS, MONTHS, duration_for, fetch, listing, text

# Nombre, municipio, CP y dirección del directorio. La dirección impresa por el
# exhibidor puede incluir más números o prescindir del tipo de vía.
_VENUES = {
    16988767: ("Cines Princesa", "Madrid", "28008", "Princesa 3", "Princesa 3-5", "cines-princesa"),
    16988768: (
        "Renoir Plaza de España",
        "Madrid",
        "28008",
        "Martín de los Heros 12",
        "Martín de los Heros 12",
        "renoir-plaza-de-espana",
    ),
    16988769: ("Renoir Retiro", "Madrid", "28009", "Narváez 42", "Narváez 42", "renoir-retiro"),
    16750119: (
        "Renoir Floridablanca",
        "Barcelona",
        "08011",
        "Floridablanca 135",
        "Floridablanca 135",
        "renoir-floridablanca",
    ),
    17097798: (
        "Albéniz Multicines",
        "Málaga",
        "29015",
        "Calle de la Alcazabilla 4",
        "Alcazabilla 4",
        "",
    ),
}
_TIME = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
_RENOIR = "https://www.cinesrenoir.com"
_ALBENIZ = "https://cinealbeniz.com/cartelera/"
_ZONE = ZoneInfo("Europe/Madrid")


def _verified(cinemas, venue):
    matches = [c for c in cinemas if c.get("id") == venue]
    if len(matches) != 1:
        return False
    c = matches[0]
    name, city, code, street, _, _ = _VENUES[venue]
    return (
        key(c.get("nombre") or "") == key(name)
        and key(c.get("localidad_nombre") or "") == key(city)
        and c.get("codigo_postal") == code
        and key(c.get("direccion") or "") == key(street)
    )


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo validar la sede, la fecha o los pases de la cartelera.")


def _one(nodes):
    values = list(nodes)
    _require(len(values) == 1)
    return values[0]


def _url(venue, day):
    slug = _VENUES[venue][-1]
    return f"{_RENOIR}/cine/{slug}/cartelera/?fecha={day}" if slug else f"{_ALBENIZ}?fecha_sesion={day}"


def _renoir(doc, venue, day, today):
    name, city, _, _, _, slug = _VENUES[venue]
    label = f"{DAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"
    page_title = key(text(_one(doc.select("title"))))
    heads = {key(f"Cartelera para {label} {day.year} de {name} | Web oficial")}
    if day == today:
        heads.add(key(f"Cartelera para hoy de {name} | Web oficial"))
    _require(page_title in heads)
    section = _one(doc.select("section.shop_list_area"))
    _require(key(text(_one(section.select("h5")))) == key(f"Pases de {name} para el {label}"))
    selected = _one(
        opt for opt in section.select("#elige-dia option") if "seleccionado" in key(text(opt))
    )
    _require(
        selected.get("value") == _url(venue, day).removeprefix(_RENOIR)
        and key(text(selected)) == label + " seleccionado"
    )
    # La página repite los pases en la versión móvil. Tomar solo el bloque de escritorio.
    cards = section.select("div.my-account-content.d-lg-block")
    _require(0 < len(cards) <= 100)
    for card in cards:
        info = _one(card.select("div.col-4"))
        link = _one(info.select('a[href^="/pelicula/"]'))
        movie = re.fullmatch(r"/pelicula/([a-z0-9-]{1,180})/", link["href"])
        title = text(link)
        details = [text(x) for x in info.select("small")]
        length = _one(
            m for t in details if (m := re.fullmatch(r"Duración ([1-9][0-9]{0,2}) minutos", t))
        )
        version = _one(t for t in details if key(t).startswith("version "))
        if key(version) == "version original subtitulada a castellano":
            version = "VOSE"
        _require(movie and key(title) and len(version) <= 120)
        slots = card.select("div.pase-cartelera")
        _require(slots)
        for slot in slots:
            room = re.fullmatch(
                r"sala (0?[1-9][0-9]?)", key(text(_one(slot.select(":scope > span:first-child"))))
            )
            button = _one(slot.select("a.btn"))
            hour = text(button)
            # Únicamente validar el destino publicado. Nunca seguir ni devolver la URL de venta.
            route = slug.replace("plaza-de-espana", "plaza-espana")
            prefix = f"https://www.pillalas.com/pase/{key(city)}/{route}/{movie[1]}/"
            _require(
                room
                and re.fullmatch(_TIME, hour)
                and re.fullmatch(re.escape(prefix) + r"[1-9][0-9]{0,14}/", button.get("href", ""))
            )
            row = listing("renoir", movie[1], title, day, hour, version=version, minutes=int(length[1]))
            row["room"] = str(int(room[1]))
            if "btn-evento" in button.get("class", []) and (
                cycle := re.fullmatch(r"(.+) \[([^\[\]]{1,100})\]", title)
            ):
                row.update(title=cycle[1], cycle=cycle[2])
            yield row


def _albeniz(doc, day, today):
    _require(key(text(_one(doc.select("title")))) == "cine albeniz cartelera")
    label = f"{DAYS[day.weekday()]} {day.day} de {MONTHS[day.month - 1]}"
    _require(key(text(_one(doc.select("#cinema-trigger-text")))) == label)
    selected = _one(opt for opt in doc.select("li.cinema-option-item") if key(text(opt)) == label)
    value = selected.get("data-value")
    _require(value == day.isoformat() or (value == "today" and day == today))
    cards = doc.select("div.e-loop-item")
    _require(0 < len(cards) <= 100)
    for card in cards:
        headings = [text(x) for x in card.select("h2")]
        _require(
            len(headings) in (6, 7) and key(headings[0]) and re.fullmatch(r"[12][0-9]{3}", headings[2])
        )
        title, year = headings[0], int(headings[2])
        version = headings[-1].removeprefix("|").strip()
        _require(1800 <= year <= day.year + 1 and 0 < len(version) <= 120)
        links = [a["href"] for a in card.select('a[href^="https://cinealbeniz.com/pelicula/"]')]
        timing = (
            duration_for(links[0], title, "director", [headings[1]], year=year)
            if len(links) == 1
            else {}
        )
        sessions = card.select("p.loop-sesion-hoy-sala")
        _require(sessions)
        for block in sessions:
            line = re.fullmatch(r"Sesi(?:ón|ones)( hoy)? (.+?) \| Sala ([1-9][0-9]?)", text(block))
            _require(line and (not line[1] or day == today))
            # La nota de presentación puede contener números ajenos al pase.
            times = re.sub(r" \(Presentación[^()]{0,300}\)$", "", line[2])
            for part in times.split("/"):
                _require(part.strip().endswith(" h"))
                hour = part.strip().removesuffix(" h").replace(".", ":")
                _require(re.fullmatch(_TIME, hour))
                row = listing(
                    "albeniz", f"{key(title)}:{year}", title, day, hour, version=version, year=year
                )
                yield dict(row, room=line[3], **timing)


def parse(html, venue, day, today):
    doc = BeautifulSoup(html, "html.parser")
    for node in doc.select("style, script, noscript, template"):
        node.decompose()
    _, city, code, _, street, slug = _VENUES[venue]
    canonical = _one(doc.select('link[rel="canonical"]')).get("href")
    _require(canonical == _url(venue, day).partition("?")[0])
    address = key(f"{street} {code} {city}")
    _require(f" {address} " in f" {key(text(doc))} ")
    entries = _renoir(doc, venue, day, today) if slug else _albeniz(doc, day, today)
    rows = []
    for row in entries:
        rows.append(row)
        _require(len(rows) <= 500)
    _require(rows)
    return rows


def _prefer_official(rows, local, venue, name):
    """Un subtítulo comercial omitido no autoriza a reutilizar la entrada."""

    def groups(items):
        result = defaultdict(list)
        for r in items:
            if r["cinema_id"] == venue:
                short = key(r["title"].partition(":")[0])
                result[r["date"], r["hour"][:5], short].append(r)
        return result

    before = groups(rows)
    removed = set()
    for pair, refs in groups(local).items():
        old = before.get(pair, [])
        if len(old) != 1 or len(refs) != 1:
            continue
        left, right = old[0], refs[0]
        if (":" in left["title"]) == (":" in right["title"]):
            continue
        version = key(left.get("version", "")).replace("v o s e", "vose")
        if not version or version != key(right["version"]):
            continue
        if any(left.get(k) and right.get(k) and left[k] != right[k] for k in ("room", "year")):
            continue
        removed.add(id(left))
    if removed:
        rows[:] = [r for r in rows if id(r) not in removed]
        rows.notices.append(
            f"Hay diferencias de subtítulo en {name}. Se conservan esos pases del cine sin atribuirles entradas."
        )


def reconcile(rows, cinemas, day, film=""):
    confirmed = False
    target = key(film)
    when = date.fromisoformat(day)
    today = datetime.now(_ZONE).date()
    for venue, (name, *_) in _VENUES.items():
        if not _verified(cinemas, venue):
            continue
        url = _url(venue, when)
        try:
            shows, checked = registro.cached(
                f"autor:{venue}:{day}",
                900,
                lambda url=url, venue=venue: parse(fetch(url), venue, when, today),
                domain=urlsplit(url).hostname,
            )
        except registro.Unavailable:
            rows.notices.append(f"No se pudo comprobar la cartelera de {name} para el {day}. {url}")
            continue
        confirmed = True
        local = []
        for show in shows:
            if target and key(show["title"]) != target:
                continue
            row = dict(show, cinema_id=venue, source_url=url, checked=programacion.checked(checked))
            if cycle := row.get("cycle"):
                rows.notices.append(f"{name} anuncia {row['title']} en el ciclo {cycle}.")
            local.append(row)
        if _VENUES[venue][-1]:
            _prefer_official(rows, local, venue, name)
        programacion.merge(rows, local, venue, rows.notices)
    return confirmed
