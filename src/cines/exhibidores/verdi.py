"""Contrasta pases individuales de Verdi Madrid con las fichas del propio cine."""

import re
from collections import Counter
from datetime import date

from bs4 import BeautifulSoup

from .. import registro
from ..coincidencias import key
from ..errors import SchemaError
from ..programacion import checked, merge
from . import infantes
from .util import DAYS, MONTHS, fetch, text

DOMAIN = "madrid.cines-verdi.com"
CINEMA = 16988770
_FILMS = {
    9935: ("La bola negra", 2026, "https://madrid.cines-verdi.com/la-bola-negra"),
    11128: ("Dune: Parte Tres", 2026, "https://madrid.cines-verdi.com/dune-parte-tres"),
}
# La guía no da el año de producción y toma el del estreno. Identidades
# contrastadas también por dirección (Sara G. Cortijo y Damiano Michieletto).
# Los estrenos de Primavera difieren entre la guía y la ficha de esta sala.
_RELEASES = {
    11861: ("Meditar", "meditar", "2026-12-11", "2026-12-11"),
    11672: ("Primavera", "primavera", "2026-06-25", "2026-12-04"),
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


def _correct(rows, day, web=(), target=""):
    applied = False
    for film_id, (title, year, url) in _FILMS.items():
        if target and target not in key(title):
            continue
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
            # Si ya se ha leído la cartelera, aprovechar la misma comprobación.
            events = [item for item in web if item["source_url"] == url]
            if events:
                official = _one(events)
                _require(official["year"] == year and key(official["title"]) == key(title))
                match = {k: official[k] for k in ("hour", "version", "minutes", "checked")}
            else:
                events, when = registro.cached(
                    f"verdi:{film_id}",
                    900,
                    lambda ident=film_id, page=url: parse_film(fetch(page), ident),
                    domain=DOMAIN,
                )
                match = dict(
                    _one([item for item in events if item["date"] == day]), checked=checked(when)
                )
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
        row.update(match, source_url=url, duration_source=url)
        applied = True
    return applied


def _version(label):
    if label == "sin dialogos":
        return "Sin diálogos", ("",)
    if label == "castellano":
        return "Castellano", ("",)
    _require(label in _VERSIONS)
    return _VERSIONS[label], ("castellano",) if label == "v o sub castellano" else ("", "ingles")


_SITE = infantes.Template(
    CINEMA,
    "https://" + DOMAIN,
    "verdi-madrid",
    "cinemes verdi madrid",
    "28015",
    ("madrid",),
    "c bravo murillo 28",
    re.compile(r"https://verdimadrid\.admit-one\.eu/seats/[0-9]{1,14}/"),
    _version,
)
INDEX = _SITE.root + "/cartelera"


def parse_index(html):
    doc = BeautifulSoup(html, "html.parser")
    _require(key(text(doc.title)) == "cartelera cinemes verdi madrid")
    links = doc.select("main ul.collection li article a.group[href]")
    _require(0 < len(links) <= 100)
    items = []
    for link in links:
        slug = link["href"].removeprefix("/")
        infantes.film_url(slug, _SITE)
        title = text(_one(link.select("figcaption h2")))
        _require(0 < len(title) <= 512 and key(title))
        # El índice y el JSON-LD solo nombran el primer corto. La ficha y su
        # encabezado deben acreditar el programa completo antes de publicarlo.
        if (title, slug) == ("El chico", "el-chico-los-naufragos-del-destino"):
            items.append(
                dict(
                    title="El chico + Los náufragos del destino",
                    slug=slug,
                    feature=title,
                    feature_slug="el-chico",
                )
            )
        else:
            items.append(dict(title=title, slug=slug))
    counts = Counter(key(item["title"]) for item in items)
    return [item for item in items if counts[key(item["title"])] == 1]


def _align_year(local, show):
    """Solo equiparar el año de estreno a una producción identificada en ambas fuentes."""
    for row in local:
        identity = _RELEASES.get(row.get("film_id"))
        if not identity:
            continue
        title, slug, release, screened = identity
        if (
            row.get("year") == 2026
            and row.get("release") == release
            and row["date"] == show["date"]
            and row["title"] == show["title"] == show.get("original") == title
            and row.get("original", "") in ("", title)
            and row["hour"][:5] == show["hour"][:5]
            and show["source_url"] == infantes.film_url(slug, _SITE)
            and show["year"] == 2025
            and show.get("release") == screened
        ):
            row["year"] = show["year"]


def reconcile(rows, day, film="", cinemas=()):
    """Con cine o título explícito, comprobar también las películas ya anunciadas."""
    if not applies(cinemas):
        return False
    local = [r for r in rows if r["cinema_id"] == CINEMA and r.get("date") == day]
    target = key(film)
    if target:
        hits = [r for r in local if target in key(r["title"]) or target in key(r.get("original", ""))]
        if hits and all(r.get("source_url", "").startswith(_SITE.root + "/") for r in hits):
            return False
    elif len(cinemas) != 1 and rows:
        return _correct(rows, day)

    extra = []
    partial = False
    try:
        for row in infantes.read_schedule(
            day,
            target,
            set() if target else {key(r["title"]) for r in local},
            site=_SITE,
            index_url=INDEX,
            parser=parse_index,
            exact=bool(target),
        ):
            if row is None:
                partial = True
                continue
            matches = [r for r in local if key(r["title"]) == key(row["title"])]
            ids = {x.get("film_id") for x in matches}
            if len(ids) == 1 and all(not x.get("year") or x["year"] == row["year"] for x in matches):
                ident = ids.pop()
                if type(ident) is int and ident > 0:
                    row["film_id"] = ident
            for ident, (title, year, url) in _FILMS.items():
                if row["source_url"] == url and row["year"] == year and key(row["title"]) == key(title):
                    row["film_id"] = ident
            _align_year(local, row)
            extra.append(row)
    except (registro.Unavailable, OSError, RuntimeError, ValueError):
        partial = True
    if partial:
        rows.notices.append(f"Cobertura parcial de Verdi Madrid. Comprueba los pases en {INDEX}")
    applied = _correct(rows, day, extra, target)
    if extra:
        merge(rows, extra, CINEMA, rows.notices)

        # La ficha verificó la sesión y su duración. Marcar la fuente después
        # del cruce para que prevalezca sobre la duración general de la obra.
        def proof(row):
            return row.get("source_url"), row["hour"][:5], row.get("minutes")

        sources = {proof(r) for r in extra if r.get("minutes")}
        for row in rows:
            if row["cinema_id"] == CINEMA and row.get("date") == day and proof(row) in sources:
                row["duration_source"] = row["source_url"]
        rows.notices.append("Pases publicados por Verdi Madrid. Confirma su disponibilidad con el cine.")
    return bool(extra) or applied
