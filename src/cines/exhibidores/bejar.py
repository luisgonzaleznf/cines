"""Cartelera de la portada de Multicines Béjar. Guijuelo tiene su propia página."""

import re
from datetime import date

from bs4 import BeautifulSoup

from ..errors import SchemaError
from ..planes import key
from .util import DAYS, EUROS, MONTHS, amount, dated, euros, fetch, listing, text

HOME = "https://www.multicinesbejar.com/"
PRICES = HOME + "precios"
CONTACT = HOME + "contact"
_SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_MONTH = {name[:3]: i for i, name in enumerate(MONTHS, 1)}


def _page(html: str, url: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    canonical = soup.select('link[rel="canonical"]')
    if len(canonical) != 1 or canonical[0].get("href", "").rstrip("/") != url.rstrip("/"):
        raise SchemaError("No se pudo verificar la página de Multicines Béjar.")
    return soup


def _day(label: str, today: date) -> date:
    match = re.fullmatch(r"([a-z]{3}) ([0-9]{1,2}) ([a-z]{3})(?: ([0-9]{4}))?", key(label))
    if not match or match[3] not in _MONTH:
        raise SchemaError("Fecha no reconocida en Multicines Béjar.")
    day = dated(today, int(match[2]), _MONTH[match[3]])
    if DAYS[day.weekday()][:3] != match[1] or (match[4] and day.year != int(match[4])):
        raise SchemaError("Día de la semana o año incoherente en Multicines Béjar.")
    return day


def parse_schedule(html: str, today: date) -> list[dict]:
    soup = _page(html, HOME)
    sections = soup.select("#cartelera > #schedules_home")
    if len(sections) != 1 or not key(text(soup.title)).startswith("multicines bejar "):
        raise SchemaError("Cartelera de Multicines Béjar sin identificar.")
    section = sections[0]
    rows = {}
    count = 0
    for block in section.select(":scope > .row"):
        titles = block.select("a[href] > h3")
        tickets = block.select(".box_ticket")
        if not titles and not tickets and key(text(block)) == "horarios y peliculas":
            continue
        if len(titles) != 1 or not tickets:
            raise SchemaError("Bloque de película incompleto en Multicines Béjar.")
        title = text(titles[0])
        link = re.fullmatch(rf"/pelicula/({_SLUG})", titles[0].parent["href"])
        if not link or not key(title) or len(title) > 512:
            raise SchemaError("Ficha de película no identificada en Multicines Béjar.")
        slug = link[1]
        for ticket in tickets:
            count += 1
            days = ticket.select(".date_schedule")
            hours = ticket.select(".hour_schedule")
            if len(days) != 1 or len(hours) != 1 or text(ticket.select_one(".box_vertical")) != "Pase":
                raise SchemaError("Pase incompleto en Multicines Béjar.")
            day = _day(text(days[0]), today)
            time = re.fullmatch(r"([0-9]{2}:[0-9]{2})\s*h", text(hours[0]))
            if not time:
                raise SchemaError("Horario no reconocido en Multicines Béjar.")
            row = listing("bejar", slug, title, day, time[1])
            rows[slug, day, time[1]] = dict(row, slug=slug)
    if (
        not rows
        or count != len(section.select(".date_schedule"))
        or count != len(section.select(".box_ticket"))
    ):
        raise SchemaError("No se pudo verificar la programación publicada de Multicines Béjar.")
    return list(rows.values())


def schedule(today: date) -> list[dict]:
    return parse_schedule(fetch(HOME), today)


def _film_url(slug: str) -> str:
    if not re.fullmatch(_SLUG, slug) or len(slug) > 512:
        raise SchemaError("Identificador de película no válido para Multicines Béjar.")
    return HOME + "pelicula/" + slug


def parse_details(html: str, slug: str) -> dict:
    soup = _page(html, _film_url(slug))
    fields = {}
    for li in soup.select("ul.details > li"):
        label = li.find("strong")
        if label:
            name = key(text(label))
            if name in fields:
                raise SchemaError("Campos duplicados en la ficha de Multicines Béjar.")
            fields[name] = text(li).removeprefix(text(label)).strip()
    if not fields:
        raise SchemaError("No se pudo identificar la ficha de Multicines Béjar.")
    minutes = re.fullmatch(r"([0-9]{1,4})\s*min\.?", fields.get("duracion", ""))
    year = re.fullmatch(r"[12][0-9]{3}", fields.get("ano", ""))
    return {
        "minutes": int(minutes[1]) if minutes and 0 < int(minutes[1]) <= 1440 else 0,
        "year": int(year[0]) if year and 1800 <= int(year[0]) <= 2999 else 0,
        "original": fields.get("titulo original", ""),
    }


def details(slug: str) -> dict:
    return parse_details(fetch(_film_url(slug)), slug)


def duration(slug: str) -> int:
    return details(slug)["minutes"]


def parse_price(html: str, day: date) -> dict:
    soup = _page(html, PRICES)
    if key(text(soup.select_one("h1.page-title"))) != "precios en multicines bejar":
        raise SchemaError("Tarifas de Multicines Béjar sin identificar.")
    lines = [text(p) for p in soup.select(".page-description > p") if "€" in text(p)]
    if len(lines) != 3:
        raise SchemaError("Han cambiado las tarifas de Multicines Béjar.")
    general = re.fullmatch(
        rf"Viernes\s*,\s*sábados\s*,\s*domingos\s*,\s*lunes\s*,\s*miércoles\s*,\s*jueves y festivos\s+{EUROS}",
        lines[0],
        re.I,
    )
    tuesday = re.fullmatch(rf"Precio reducido día del espectador \(martes\)\s+{EUROS}", lines[1], re.I)
    glasses = re.fullmatch(
        rf"Sesiones 3D\s*:\s*las sesiones en 3D tendr[áa]n un incremento de {EUROS} por las gafas\.?",
        lines[2],
        re.I,
    )
    if not general or not tuesday or not glasses:
        raise SchemaError("Condiciones de las tarifas de Multicines Béjar no reconocidas.")
    normal, reduced, extra = amount(general[1]), amount(tuesday[1]), amount(glasses[1])
    return {
        "euros_no_festivo": reduced if day.weekday() == 1 else normal,
        "euros_festivo": normal,
        "suplemento_gafas_3d_euros": extra,
        "condiciones": f"General y festivos {euros(normal)}. Martes del espectador {euros(reduced)}. "
        "Si el martes es festivo, confirma la tarifa con el cine. "
        f"Las gafas 3D cuestan {euros(extra)} adicionales y no se suman al importe.",
        "fuente": PRICES,
    }


def price(day: date) -> dict:
    return parse_price(fetch(PRICES), day)


def parse_facility(html: str) -> dict:
    soup = _page(html, CONTACT)
    address = "Calle Obispo Zarranz 5"
    if key(address + " Béjar 37700 Salamanca") not in key(text(soup.select_one(".page-description"))):
        raise SchemaError("La dirección publicada de Multicines Béjar requiere revisión.")
    match = re.search(r"\b([1-9][0-9]?) salas de cine sistema digital y 3d\b", key(text(soup.footer)))
    if not match:
        raise SchemaError("Equipamiento no confirmado en Multicines Béjar.")
    return {
        "numero_salas": int(match[1]),
        "equipamiento": ["Digital", "3D"],
        "direccion": address,
        "fuente": CONTACT,
    }


def facility() -> dict:
    return parse_facility(fetch(CONTACT))
