"""Programación semanal y tarifas de Broadway, Valladolid (sin mezclar Manhattan)."""

import re
from datetime import date, timedelta

from bs4 import BeautifulSoup

from ..errors import SchemaError
from ..planes import key
from .util import DAYS, EUROS, MONTHS, amount, dated, euros, fetch, listing, text

HOME = PRICES = "https://cbroadway.net/broadway.html"
NOTICE = "Broadway publica su programación por semanas. Se omiten los ciclos que dependen de festivos."
_WEEK = re.compile(
    r"programacion del ([0-9]{1,2})(?: de ([a-z]+))? al ([0-9]{1,2}) de ([a-z]+)(?: de ([0-9]{4}))?"
)
_TIMES = re.compile(r"([^:]+):\s*([0-9]{2}:[0-9]{2}(?:\s*-\s*[0-9]{2}:[0-9]{2})*)")
_METADATA = re.compile(r"País: .+ Año: ([0-9]{4}) Duración: ([0-9]{1,4}) min\.")


def _page(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    if key(text(soup.title)) != "broadway cines broadway" or "47006 valladolid" not in key(text(soup)):
        raise SchemaError("La web no identifica al cine Broadway de Valladolid.")
    return soup


def _week(soup: BeautifulSoup, today: date) -> list[date]:
    headings = [m for td in soup.select("td") if (m := _WEEK.fullmatch(key(text(td))))]
    if len(headings) != 1:
        raise SchemaError("No se reconoce la semana publicada de Broadway.")
    m = headings[0]
    try:
        start_month, end_month = MONTHS.index(m[2] or m[4]) + 1, MONTHS.index(m[4]) + 1
    except ValueError:
        raise SchemaError("Mes de Broadway no reconocido.") from None
    start = dated(today, int(m[1]), start_month, past=14, future=14)
    end = dated(today, int(m[3]), end_month, past=0, future=21)
    if not 0 <= (end - start).days < 7 or (m[5] and int(m[5]) != end.year):
        raise SchemaError("Periodo de Broadway incoherente.")
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


def _weekdays(label: str) -> set[int]:
    parts = label.replace(" y ", " ").split()
    if not parts or not all(p in DAYS for p in parts):
        raise SchemaError("Restricción horaria de Broadway no reconocida.")
    return {DAYS.index(p) for p in parts}


def _film(cell, week: list[date], year: int, minutes: int) -> list[dict]:
    # Algunos días están partidos en spans consecutivos dentro del mismo div.
    lines = [
        " ".join(d.get_text().split())
        for d in cell.select("div")
        if not d.find("div") and d.get_text(strip=True)
    ]
    titles = [text(b) for b in cell.select("b") if text(b)]
    if not lines or len(titles) != 1 or lines[0] != titles[0] or not key(lines[0]):
        raise SchemaError("Película de Broadway sin identificar.")
    title = lines.pop(0)
    if "(excepto festivos)" in lines:
        # No conocemos el calendario local. No convertir un ciclo en un pase diario.
        return []
    # El segundo renglón sin etiqueta puede ser subtítulo o título original.
    # No atribuirle ninguno de esos significados ni confundirlo con una excepción.
    if (
        len(lines) > 1
        and not re.search(r"[0-9]:[0-9]", lines[0])
        and not lines[0].lower().startswith("estreno ")
    ):
        if re.search(
            r"\b(?:excepto|solo|todos|desde|hasta|lunes|martes|miércoles|jueves|viernes|sábado|domingo)\b",
            lines[0],
            re.I,
        ):
            raise SchemaError("Condición semanal de Broadway no reconocida.")
        lines.pop(0)
    release = None
    if lines and (m := re.fullmatch(r"estreno ([0-9]{1,2}) de ([a-z]+)", key(lines[0]))):
        lines.pop(0)
        release = next((d for d in week if d.day == int(m[1]) and MONTHS[d.month - 1] == m[2]), None)
        if not release:
            raise SchemaError("Estreno sin fecha verificable en la semana de Broadway.")
    default = []
    exceptions = {}
    excluded = set()
    for line in lines:
        if m := re.fullmatch(r"\(excepto (.+)\)", line, re.I):
            excluded.update(_weekdays(key(m[1])))
            continue
        m = _TIMES.fullmatch(line)
        if not m:
            raise SchemaError("Formato de horarios de Broadway no reconocido.")
        label = key(m[1])
        version = "VOSE" if label.endswith(" vose") else ""
        label = label.removesuffix(" vose")
        showtimes = [(t.strip(), version) for t in m[2].split("-")]
        if label == "sesiones":
            default.extend(showtimes)
        else:
            for weekday in _weekdays(label):
                exceptions.setdefault(weekday, []).extend(showtimes)
    if not default and not exceptions:
        raise SchemaError("Película sin horarios en Broadway.")
    # Los horarios de un día concreto sustituyen al general, incluso si hay menos pases.
    return [
        listing(
            "broadway",
            f"{key(title)}:{year}",
            title,
            day,
            hour,
            year=year,
            minutes=minutes,
            version=version,
            release=release.isoformat() if release else "",
        )
        for day in week
        if day.weekday() not in excluded and (not release or day >= release)
        for hour, version in exceptions.get(day.weekday(), default)
    ]


def check_times(rows, official, day, notices):
    """No vender un horario general que falta en el desglose de ese día."""
    times = {}
    for item in official:
        if item["date"] == day:
            times.setdefault(key(item["title"]), set()).add(item["hour"][:5])
    for row in rows:
        if row["cinema_id"] != 610 or row["date"] != day:
            continue
        listed = times.get(key(row["title"]))
        hour = row["hour"][:5]
        if listed and hour not in listed:
            row.update(unverified=True, url="")
            warning = f"Broadway no confirma {row['title']} a las {hour} en su horario del día. {HOME}"
            if warning not in notices:
                notices.append(warning)


def parse_schedule(html: str, today: date) -> list[dict]:
    soup = _page(html)
    week = _week(soup, today)
    films = [table for table in soup.select("table") if "Duración:" in text(table)]
    if len(films) != 1:
        raise SchemaError("Tabla semanal de Broadway no identificada.")
    result = {}
    for row in films[0].select("tr"):
        cells = [cell for cell in row.find_all("td", recursive=False) if text(cell)]
        if not cells:
            continue
        if len(cells) != 2 or not (m := _METADATA.fullmatch(text(cells[0]))):
            raise SchemaError("Fila de Broadway no reconocida.")
        year, minutes = int(m[1]), int(m[2])
        if not 1800 <= year <= today.year + 1 or not 1 <= minutes <= 1440:
            raise SchemaError("Año o duración de Broadway no válidos.")
        for item in _film(cells[1], week, year, minutes):
            result[item["film_id"], item["date"], item["hour"], item["version"]] = item
    if not result:
        raise SchemaError("Sin pases verificables en Broadway.")
    return list(result.values())


def schedule(today: date) -> list[dict]:
    return parse_schedule(fetch(HOME), today)


def parse_price(html: str, day: date) -> dict:
    soup = _page(html)
    tables = [t for t in soup.select("table") if "PRECIOS Y PROMOCIONES" in text(t)]
    if len(tables) != 1 or "Promociones no válidas en festivos." not in text(tables[0]):
        raise SchemaError("Las condiciones de Broadway requieren revisión.")
    lines = [text(d) for d in tables[0].select("div") if not d.find("div")]
    rates = []
    for label in ("General", "Miércoles Locos", "Gafas 3D"):
        prices = [amount(m[1]) for line in lines if (m := re.fullmatch(rf"{label}:\s*{EUROS}", line))]
        if len(prices) != 1:
            raise SchemaError("Tarifa de Broadway no identificada.")
        rates.append(prices[0])
    general, wednesday, glasses = rates
    return {
        "euros_no_festivo": wednesday if day.weekday() == 2 else general,
        "euros_festivo": general,
        "suplemento_gafas_3d_euros": glasses,
        "condiciones": f"Entrada general {euros(general)}. Miércoles no festivos {euros(wednesday)}. "
        f"Gafas 3D aparte ({euros(glasses)}). No incluye bonos ni promociones de grupo.",
        "fuente": PRICES,
    }


def price(day: date) -> dict:
    return parse_price(fetch(PRICES), day)
