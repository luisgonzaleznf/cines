"""Cartelera pública de Axion. Los datos de venta solo validan los pases visibles."""

import json
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .. import programacion, registro
from ..coincidencias import key
from ..errors import SchemaError, UpstreamError
from .util import duration_for, fetch, listing, text

_SITES = {
    # El identificador de recinto de Axion es distinto del de la guía.
    706: ("Córdoba", "Avenida Arcángel S/N", "14010", "cordoba.cinesaxion.com", "175"),
}
_CODE = re.compile(r"[1-9][0-9]{0,11}")
_TIME = re.compile(r"((?:[01][0-9]|2[0-3]):[0-5][0-9])h(?: \((VOSE|VO|3D)\))?")
_DATA = re.compile(r"\s*addToJSON\('s',\s*(\{.*\})\)\s*;?\s*", re.S)


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo validar la programación de Cines Axion.")


def _one(items):
    _require(len(items) == 1)
    return items[0]


def _sessions(parent):
    # JSON estricto. No se interpreta el resto de los scripts de la página.
    matches = [
        m[1]
        for node in parent.find_all("script", recursive=False)
        if (m := _DATA.fullmatch(node.string or ""))
    ]
    try:
        data = json.loads(_one(matches))
    except (ValueError, RecursionError):
        raise SchemaError("Datos de sesión de Axion inválidos.") from None
    _require(isinstance(data, dict) and all(isinstance(s, dict) for s in data.values()))
    return data


def _date(label):
    _require(re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", label))
    try:
        return date.fromisoformat("-".join(reversed(label.split("/"))))
    except ValueError:
        raise SchemaError("Fecha de Axion inválida.") from None


def _card(card, host, venue, seen, films):
    heading = _one(card.select(".cartelera-titulo .ver-ficha"))
    title = text(heading)
    code = heading.get("id-ficha", "")
    link = _one(card.select(".cartelera-imagen a")).get("href", "")
    _require(key(title) and _CODE.fullmatch(code) and code not in films)
    films.add(code)
    poster = _one(card.select(".cartelera-imagen a img"))
    _require(poster.get("id-ficha") == code)
    timing = duration_for(link, title, "poster", [poster.get("src")])
    _require(
        re.fullmatch(rf"https://{re.escape(host)}/index\?pag=ficha&evento=[1-9][0-9]{{0,11}}", link)
    )
    grid = _one(card.select(".lista-sesiones"))
    parts = grid.find_all("div", recursive=False)
    _require(parts and len(parts) % 2 == 0)
    # Cada ficha resume un pase de cada día. No usarlo para inventar horarios
    # si falta alguno de los bloques visibles de esa película.
    summary = _sessions(card)
    _require(len(summary) == len(parts) // 2)
    days = set()
    for label, group in zip(parts[::2], parts[1::2]):
        _require("fch-format" in label.get("class", []) and "sesiones-dia" in group.get("class", []))
        value = text(label)
        day = _date(value)
        _require(day not in days)
        days.add(day)
        data = _sessions(group)
        sample = _one([k for k in data if k in summary])
        _require(
            all(
                summary[sample].get(field) == data[sample].get(field)
                for field in ("Id", "IdRecinto", "FechaSesion", "Horatxt", "NombreEvento")
            )
        )
        buttons = group.find_all("div", recursive=False)
        _require(len(buttons) == len(data))
        for button in buttons:
            number = button.get("id-ses", "")
            slot = _TIME.fullmatch(text(button))
            _require("cont-ses" in button.get("class", []) and _CODE.fullmatch(number) and slot)
            _require(number not in seen and len(seen) < 500)
            seen.add(number)
            hour, version = slot[1], slot[2] or ""
            item = data.get(f"{venue}-{number}", {})
            room = item.get("Sala")
            _require(
                item.get("IdRecinto") == venue
                and item.get("Id") == int(number)
                and item.get("Fecha") == item.get("FechaSesion") == value
                and item.get("Horatxt") == hour
                and item.get("Formato") == (f"({version})" if version else "")
                and isinstance(item.get("Hora"), str)
                and item["Hora"].strip() == f"{item['Formato']} {hour}".strip()
                and item.get("PasePrivado") == 0
                and isinstance(item.get("NombreEvento"), str)
                and key(item["NombreEvento"]) == key(title)
                and isinstance(room, str)
                and re.fullmatch(r"[1-9][0-9]?", room)
                and item.get("IdSala") == int(room)
            )
            yield dict(
                listing(f"axion-{venue}", code, title, day, hour, version=version), room=room, **timing
            )


def parse_schedule(cinema_id, html):
    city, _, _, host, venue = _SITES[cinema_id]
    doc = BeautifulSoup(html, "html.parser")
    for node in doc.select("template, noscript, style"):
        node.decompose()
    _require(key(text(_one(doc.select("title")))) == key(f"{city} | Cines Axion"))
    _require(_one(doc.select("input#idRecinto")).get("value") == venue)
    _require(_one(doc.select("input#idPag")).get("value") == "cartelera")
    cards = doc.select("div.cartelera.columna2:not(.to-delete)")
    _require(0 < len(cards) <= 100 and len(cards) == len(doc.select(".lista-sesiones")))
    seen, films = set(), set()
    rows = [row for card in cards for row in _card(card, host, venue, seen, films)]
    # El carrusel puede repetir películas. Nunca aporta sesiones por sí solo.
    _require(all(n.get("id-ficha") in films for n in doc.select(".titulo-slider .ver-ficha")))
    _require(rows and len(seen) == len(doc.select(".cont-ses")))
    _require(len(seen) == len(doc.select("[id-ses]")))
    _require(len({(r["date"], r["hour"], r["room"]) for r in rows}) == len(rows))
    return rows


def _applies(cinemas, cinema_id):
    sites = [c for c in cinemas if c["id"] == cinema_id]
    if len(sites) != 1:
        return False
    site = sites[0]
    city, address, postcode, *_ = _SITES[cinema_id]
    return (
        site.get("recinto_id", f"cc-{cinema_id}") == f"cc-{cinema_id}"
        and site.get("codigo_postal") == postcode
        and key(site.get("nombre") or "") == key("Cines Axion " + city)
        and key(site.get("localidad_nombre") or "") == key(city)
        and key(site.get("direccion") or "") == key(address)
    )


def _merge(rows, current, cinema_id, day, name, url, target):
    def selected(row):
        return row["cinema_id"] == cinema_id and row["date"] == day

    original = [dict(r) for r in rows if selected(r)]
    old = {r["hour"][:5] for r in original}
    new = {r["hour"][:5] for r in current}
    # Una preventa o una portada recortada no basta para retirar pases de la guía.
    # Exigir al menos tantos pares de título y hora y como máximo una hora ausente.
    common = len(old & new)
    before = {(key(r["title"]), r["hour"][:5]) for r in original}
    after = {(key(r["title"]), r["hour"][:5]) for r in current}
    complete = (
        not target
        and len(before & after) >= 8
        and 10 * common >= 9 * max(len(old), len(new))
        and len(after) >= len(before)
        and len(old - new) <= 1
    )
    programacion.merge(original, current, cinema_id, rows.notices)
    official = [r for r in original if r.get("source_url") == url]
    if len(official) < len(original):
        if complete and len(official) == len(current):
            original = official
            rows.notices.append(f"Hay discrepancias con la guía. Se usa la cartelera de {name}. {url}")
        else:
            rows.notices.append(f"Hay pases del proveedor sin confirmar en la web de {name}. {url}")
    rows[:] = [r for r in rows if not selected(r)] + original


def reconcile(rows, cinemas, day, film=""):
    confirmed = False
    target = key(film or "")
    for cinema_id, (city, _, _, host, _) in _SITES.items():
        if not _applies(cinemas, cinema_id):
            continue
        url = f"https://{host}/index?pag=cartelera"
        name = f"Cines Axion {city}"
        today = datetime.now(ZoneInfo("Europe/Madrid")).date()
        try:
            schedule, when = registro.cached(
                f"axion:{cinema_id}:{today}",
                1800,
                lambda cid=cinema_id, source=url: parse_schedule(cid, fetch(source)),
                domain=host,
            )
        except (OSError, SchemaError, UpstreamError) as exc:
            reason = (
                "La página no permite validar todos los pases."
                if isinstance(exc.__cause__ or exc, SchemaError)
                else "La fuente no está disponible."
            )
            rows.notices.append(f"No se pudo contrastar la cartelera de {name}. {reason} {url}")
            continue
        current = [
            dict(r, cinema_id=cinema_id, source_url=url, checked=programacion.checked(when))
            for r in schedule
            if r["date"] == day and (not target or target == key(r["title"]))
        ]
        if not current:
            rows.notices.append(f"Sin horarios confirmados de {name} para el {day}. {url}")
            continue
        _merge(rows, current, cinema_id, day, name, url, target)
        confirmed = True
    return confirmed
