"""Proyecciones de la Filmoteca de Zaragoza. El índice también anuncia encuentros."""

import re
from datetime import date

from bs4 import BeautifulSoup

from .. import registro
from ..coincidencias import key
from ..errors import SchemaError
from .util import DAYS, MONTHS, fetch, listing, text

ROOT = "https://filmotecazaragoza.com/"
HOME = ROOT + "programacion/"
NOTICE = (
    "Filmoteca de Zaragoza. Solo proyecciones confirmadas en la programación y la ficha. "
    "Títulos en castellano contrastados con el Ayuntamiento de Zaragoza (19/11/2026)."
)
_PLACE = "palacio de los morlanes plaza san carlos 4 50001 zaragoza"
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Ayuntamiento de Zaragoza, eventos 317269 y 317270, actualizados el 19/11/2026.
# Solo equivalencias de título. Ni el horario ni la duración proceden del ciclo municipal.
_TITLES = {
    ("24297", "scrooged", "scrooged", "richard donner", 1988): "Los fantasmas atacan al jefe",
    ("24305", "edward-scissorhands", "edward scissorhands", "tim burton", 1990): "Eduardo Manostijeras",
}


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo verificar la ficha o la fecha de la Filmoteca de Zaragoza.")


def _one(values):
    _require(len(values) == 1)
    return values[0]


def _document(html, url):
    doc = BeautifulSoup(html, "html.parser")
    for node in doc.select("script, style, svg, template, noscript"):
        node.decompose()
    _require(_one(doc.select('link[rel="canonical"]')).get("href") == url)
    _require(any(key(text(n)) == _PLACE for n in doc.select("span.elementor-icon-list-text")))
    return doc


def _slot(label):
    parts = label.split("|")
    _require(len(parts) == 2)
    m = re.fullmatch(r"([a-z]+) ([0-9]{1,2}) ([a-z]+) ([0-9]{4})", key(parts[0]))
    hour = re.fullmatch(r"((?:[01][0-9]|2[0-3]):[0-5][0-9])\s*h", parts[1].strip())
    _require(m and m[3] in MONTHS and hour)
    try:
        day = date(int(m[4]), MONTHS.index(m[3]) + 1, int(m[2]))
    except ValueError:
        raise SchemaError("Fecha inválida en la Filmoteca de Zaragoza.") from None
    _require(m[1] == DAYS[day.weekday()])
    return day, hour[1]


def _url(slug):
    _require(len(slug) <= 160 and _SLUG.fullmatch(slug) and slug != "programacion")
    return ROOT + slug + "/"


def parse_index(html: str, today: date) -> list[dict]:
    doc = _document(html, HOME)
    _require(key(text(_one(doc.select("title")))) == "toda la programacion de la filmoteca de zaragoza")
    cards = doc.select("article.elementor-post.category-film-actual.status-publish")
    _require(0 < len(cards) <= 150)
    result = {}
    for card in cards:
        classes = card.get("class", [])
        if "category-film-pasado" in classes or "category-ciclo-actual" in classes:
            continue
        image = _one(card.select("a.elementor-post__thumbnail__link"))
        poster = _one(image.select("img"))
        # Estas entradas son conversaciones con fragmentos y comparten el cartel del ciclo.
        if "category-navidades-de-cine" in classes and key(poster.get("alt", "")) == "navidades de cine":
            continue
        post = _one([c[5:] for c in classes if re.fullmatch(r"post-[1-9][0-9]{0,9}", c)])
        link = _one(card.select("h2.elementor-post__title a[href]"))
        title = text(link)
        slug = link["href"].removeprefix(ROOT).removesuffix("/")
        _require(key(title) and len(title) <= 512 and image.get("href") == link["href"] == _url(slug))
        day, hour = _slot(text(_one(card.select(".elementor-post__excerpt > p"))))
        if not 0 <= (day - today).days <= 13:
            continue
        token = post, day, hour
        if token in result:
            _require(result[token]["slug"] == slug)
            result[token]["titles"].append(title)
        else:
            result[token] = dict(post=post, slug=slug, titles=[title], date=day.isoformat(), hour=hour)
    return list(result.values())


def parse_details(html: str, item: dict) -> dict | None:
    url = _url(item["slug"])
    doc = _document(html, url)
    body = _one(doc.select("body"))
    _require([s[7:] for s in body.get("class", []) if s.startswith("postid-")] == [item["post"]])
    title = text(_one(doc.select("h1.elementor-heading-title")))
    _require(key(title) and len(title) <= 512 and key(title) == key(text(_one(doc.select("title")))))
    # No leer los horarios de otras películas que aparecen al pie de cada ficha.
    marker = _one(
        [n for n in doc.select("div.elementor-widget-container") if key(text(n)) == "proximas sesiones"]
    )
    day, hour = _slot(text(marker.find_next("div", class_="elementor-widget-container")))
    meta = _one(doc.select('meta[property="og:description"]')).get("content", "")
    _require(_slot(meta) == (day, hour) and (day.isoformat(), hour) == (item["date"], item["hour"]))
    headings = doc.select("h2.elementor-heading-title")
    if len(headings) != 1:
        return None
    director = re.fullmatch(r"(.{1,160}),\s*([12][0-9]{3})", text(headings[0]))
    if not director or not key(director[1]) or not 1800 <= int(director[2]) <= day.year + 1:
        return None
    description = text(headings[0].find_next("p"))
    duration = re.fullmatch(r"[^0-9]{1,256}\s([1-9][0-9]{0,3}) min\.?", description, re.I)
    if not duration or int(duration[1]) > 1440:
        return None
    year = int(director[2])
    printed = _TITLES.get((item["post"], item["slug"], key(title), key(director[1]), year), title)
    _require(all(key(t) in (key(title), key(printed)) for t in item["titles"]))
    version = "VOSE" if re.search(r"\(VOSE\)", description, re.I) else ""
    row = listing(
        "filmoteca-zaragoza",
        item["post"],
        printed,
        day,
        hour,
        minutes=int(duration[1]),
        year=year,
        version=version,
    )
    return dict(row, original=title if title != printed else "", film_page=url, duration_source=url)


def schedule(today: date, day: date) -> list[dict]:
    # Se comparte el índice entre días y se abre solo la ficha de cada pase solicitado.
    index, _ = registro.cached(
        f"filmoteca-zaragoza:indice:{today}",
        900,
        lambda: parse_index(fetch(HOME), today),
        domain="filmotecazaragoza.com",
    )
    selected = [r for r in index if r["date"] == day.isoformat()]
    _require(len(selected) <= 6)
    result = []
    for item in selected:
        row = parse_details(fetch(_url(item["slug"])), item)
        if row:
            result.append(row)
    return result
