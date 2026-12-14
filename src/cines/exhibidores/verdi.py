"""Contrasta pases individuales de Verdi Madrid con las fichas del propio cine."""

import re
from datetime import date

from bs4 import BeautifulSoup

from .. import registro
from ..coincidencias import key
from ..errors import SchemaError
from ..programacion import checked
from .util import DAYS, MONTHS, fetch, text

DOMAIN = "madrid.cines-verdi.com"
CINEMA = 16988770
_FILMS = {
    9935: ("La bola negra", 2026, "https://madrid.cines-verdi.com/la-bola-negra"),
    11128: ("Dune: Parte Tres", 2026, "https://madrid.cines-verdi.com/dune-parte-tres"),
}
_MONTHS = [m[:3] for m in MONTHS]
_VERSIONS = {"v o sub castellano": "V.O.S.E.", "v o sub ingles": "V.O. SUB. INGLÉS"}


def applies(cinemas):
    matches = [c for c in cinemas if c["id"] == CINEMA]
    if len(matches) != 1:
        return False
    cinema = matches[0]
    return (
        cinema.get("codigo_postal") == "28015"
        and key(cinema.get("nombre", "")) == "cines verdi madrid"
        and key(cinema.get("direccion", "")) == "bravo murillo 28"
        and key(cinema.get("localidad_nombre", "")) == "madrid"
    )


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo confirmar la programación de Verdi Madrid.")


def _one(nodes):
    _require(len(nodes) == 1)
    return nodes[0]


def _field(doc, label):
    dt = _one([node for node in doc.find_all("dt") if text(node) == label])
    dd = dt.find_next_sibling()
    _require(dd and dd.name == "dd")
    return text(dd)


def _day(header):
    time = _one(header.find_all("time", recursive=False))
    when = text(_one(time.find_all("strong")))
    year = text(_one(time.find_all("small")))
    parts = re.fullmatch(r"([0-9]{1,2}) ([A-Za-z]{3})", when)
    _require(parts and re.fullmatch(r"[0-9]{4}", year))
    try:
        day = date(int(year), _MONTHS.index(key(parts[2])) + 1, int(parts[1]))
    except ValueError as exc:
        raise SchemaError("Fecha de Verdi Madrid incoherente.") from exc
    _require(key(text(_one(time.find_all("span")))) == DAYS[day.weekday()])
    return day


def parse_film(html, film_id):
    """Conservar solo datos públicos comprobados, sin seguir ni guardar enlaces de venta."""
    title, year, url = _FILMS[film_id]
    doc = BeautifulSoup(html, "html.parser")
    _require(_one(doc.select('meta[property="og:site_name"]')).get("content") == "Cinemes Verdi Madrid")
    _require(_one(doc.select('meta[property="og:url"]')).get("content") == url)
    _require(key(text(_one(doc.find_all("h1")))) == key(title) and _field(doc, "Año") == str(year))
    length = re.fullmatch(r"([1-9][0-9]{0,2}) min\.", _field(doc, "Duración"))
    _require(length)
    section = _one(doc.select("section.performances-vert"))
    blocks = section.find_all(recursive=False)
    _require(blocks and len(blocks) % 2 == 0 and all(node.name == "div" for node in blocks))
    events = []
    for header, group in zip(blocks[::2], blocks[1::2], strict=True):
        day = _day(header)
        anchors = group.find_all(recursive=False)
        _require(anchors)
        for node in anchors:
            _require(
                node.name == "a"
                and re.fullmatch(
                    r"https://verdimadrid\.admit-one\.eu/seats/[0-9]+/", node.get("href", "")
                )
            )
            hour = text(_one(node.find_all("time")))
            _require(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", hour))
            stamp = day.strftime("%Y%m%d") + hour.replace(":", "") + "00"
            _require(node.get("x-show") == f"!isPast('{stamp}')")
            label = key(text(_one(node.find_all("small"))))
            _require(label in _VERSIONS)
            events.append(
                dict(
                    date=day.isoformat(),
                    hour=hour + ":00",
                    minutes=int(length[1]),
                    version=_VERSIONS[label],
                )
            )
    _require(len(events) == len(section.find_all("a")))
    return events


def reconcile(rows, day):
    for film_id, (title, year, url) in _FILMS.items():
        candidates = [
            row
            for row in rows
            if row["cinema_id"] == CINEMA
            and row.get("date") == day
            and row.get("film_id") == film_id
            and key(row.get("title", "")) == key(title)
            and row.get("year") == year
        ]
        if len(candidates) != 1:
            continue
        row = candidates[0]
        try:
            events, when = registro.cached(
                f"verdi:{film_id}",
                900,
                lambda ident=film_id, page=url: parse_film(fetch(page), ident),
                domain=DOMAIN,
            )
            match = _one([item for item in events if item["date"] == day])
        except (registro.Unavailable, SchemaError, OSError):
            row.update(unverified=True, url="")
            rows.notices.append(f"Confirma el horario de {title} directamente en Verdi Madrid. {url}")
            continue
        changed = row.get("hour") not in (match["hour"], match["hour"][:5])
        if changed or key(row.get("version", "")) != key(match["version"]):
            row["url"] = ""
            row.pop("room", None)
        if changed:
            rows.notices.append(
                f"Para {title} en Verdi Madrid prevalece la hora publicada por el cine. {url}"
            )
        row.update(match, source_url=url, checked=checked(when))
