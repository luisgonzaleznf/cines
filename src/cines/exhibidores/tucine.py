"""Sesiones de recintos contrastados de Tu Cine. El exhibidor gestiona la venta."""

import json
import re
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..coincidencias import key
from ..errors import SchemaError
from ..plazo import remaining
from .util import fetch, listing, text

FILMS = "https://tucine.app/pelicula/"
_SLUG = r"[1-9][0-9]{0,9}-[a-z0-9]+(?:-[a-z0-9]+)*"
_ZONE = ZoneInfo("Europe/Madrid")

# El expediente del ICAA confirma el título de distribución en España,
# el año de producción y la duración de la misma obra.
# https://sede.mcu.gob.es/CatalogoICAA/Peliculas/Detalle?pelicula=227326
TITLES = {
    "3893-a-mouse-hunt-for-christmas": {
        "title": "Ratones al ataque: Operación Navidad",
        "original": "A Mouse Hunt for Christmas",
        "year": 2025,
        "minutes": 80,
    }
}


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo verificar la ficha o el horario en Tu Cine.")


def _page(html, canonical, kind):
    soup = BeautifulSoup(html, "html.parser")
    links = soup.select('link[rel="canonical"]')
    _require(len(links) == 1 and links[0].get("href") == canonical)
    entries = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except (ValueError, RecursionError):
            raise SchemaError("Datos de Tu Cine incompletos.") from None
        _require(isinstance(data, dict) and isinstance(data.get("@graph"), list))
        entries.extend(
            item for item in data["@graph"] if isinstance(item, dict) and item.get("@type") == kind
        )
    _require(len(entries) == 1 and entries[0].get("url") == canonical)
    return soup, entries[0]


def parse_schedule(html: str, today: date, site: dict) -> list[dict]:
    url = site["fuente_pases"]
    soup, venue = _page(html, url, "MovieTheater")
    address = venue.get("address")
    _require(
        venue.get("@id") == url + "#theater"
        and key(str(venue.get("name"))) == key(site["nombre"])
        and key(text(soup.select_one("h1 .page__title-em"))) == key(site["nombre"])
        and isinstance(address, dict)
        and address.get("addressCountry") == "ES"
        and key(str(address.get("addressLocality"))) == key(site["localidad_nombre"])
        and key(site["referencia_pases"]) in key(str(address.get("streetAddress")))
    )
    # El grafo solo incluye los primeros eventos. Los paneles visibles
    # de la semana tienen una fecha ISO y un instante por botón.
    rows = {}
    seen = set()
    count = 0
    for panel in soup.select(".day-panel"):
        iso = panel.get("data-day-panel", "")
        try:
            day = date.fromisoformat(iso)
        except ValueError:
            raise SchemaError("Fecha sin identificar en Tu Cine.") from None
        _require(
            iso == day.isoformat()
            and iso not in seen
            and -14 <= (day - today).days <= 90
            and text(panel.select_one(".day-panel__heading")).endswith(day.strftime("%d/%m/%Y"))
        )
        seen.add(iso)
        for block in panel.select("article.show-block"):
            titles = block.select(".show-block__title a[href]")
            _require(len(titles) == 1)
            title = text(titles[0])
            match = re.fullmatch(rf"/pelicula/({_SLUG})/", titles[0]["href"])
            _require(match and len(match[1]) <= 200 and key(title))
            slug = match[1]
            for group in block.select(".show-variant"):
                version = text(group.select_one(".show-variant__label"))
                _require(len(version) <= 64)
                for button in group.select(".show-times button.time-chip"):
                    count += 1
                    hour = text(button)
                    try:
                        moment = datetime.fromisoformat(button.get("datetime", ""))
                    except ValueError:
                        raise SchemaError("Horario incompleto en Tu Cine.") from None
                    _require(
                        moment.tzinfo
                        and moment.date() == day
                        and moment.second == moment.microsecond == 0
                        and moment.strftime("%H:%M") == hour
                        and moment.astimezone(_ZONE).isoformat() == moment.isoformat()
                    )
                    show = listing("tucine", slug, title, day, hour, version=version)
                    rows[iso, slug, hour, version] = dict(show, slug=slug)
    _require(rows and count == len(soup.select(".day-panel .time-chip")))
    return list(rows.values())


class Guide:
    def __init__(self, site):
        self.site = site
        self.next_request = 0
        self.NOTICE = (
            f"Horarios de {site['nombre']} según Tu Cine. Confirma la sesión y la disponibilidad en "
            + site["url_cartelera"]
        )

    def schedule(self, today):
        url = self.site["fuente_pases"]
        _require(re.fullmatch(rf"https://tucine\.app/cine/{_SLUG}/", url))
        self.next_request = time.monotonic() + 1
        return parse_schedule(fetch(url), today, self.site)

    @staticmethod
    def normalize(row):
        film = TITLES.get(row.get("slug"))
        if film and key(row["title"]) in {key(film["original"]), key(film["title"])}:
            row.update(film)
        if key(row.get("version", "")) == "sesiones":
            row["version"] = ""

    def details(self, slug):
        pause = self.next_request - time.monotonic()
        if pause > 0:
            time.sleep(remaining(pause))
        self.next_request = time.monotonic() + 1
        return details(slug)


def details(slug):
    _require(len(slug) <= 200 and re.fullmatch(_SLUG, slug))
    url = FILMS + slug + "/"
    _, movie = _page(fetch(url), url, "Movie")
    _require(movie.get("@id") == url + "#movie")
    duration = re.fullmatch(r"PT([1-9][0-9]{0,3})M", str(movie.get("duration", "")))
    original = movie.get("alternateName")
    return {
        "minutes": int(duration[1]) if duration and int(duration[1]) <= 1440 else 0,
        "original": original if isinstance(original, str) and len(original) <= 512 else "",
    }
