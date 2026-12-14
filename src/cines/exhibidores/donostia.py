"""Cine en el Teatro Principal de Donostia, según la agenda pública de Kulturklik."""

import re
from datetime import date
from html import unescape

from ..coincidencias import key
from ..errors import SchemaError, UpstreamError
from .util import fetch, listing

HOME = "https://www.donostiakultura.eus/es/visitanos/teatros-salas/teatro-principal"
API = "https://api.euskadi.eus/culture/events/v1.0/events/"
NOTICE = (
    f"Agenda Kulturklik del Gobierno Vasco (Open Data Euskadi, {API}). "
    "CINES selecciona proyecciones por sala, día y hora. Cada programa doble cuenta como una sesión."
)
_PLACE = "teatro principal de donostia antzoki zaharra"
_LIMIT = 4
_SIZE = 20
_EVENT = re.compile(r"https://www\.donostiakultura\.eus/es/agenda/[a-z0-9]+(?:-[a-z0-9]+)*/?")
_CANCELLED = re.compile(r"\b(?:cancelad[ao]|aplazad[ao]|suspendid[ao]|anulad[ao]|bertan behera)\b")


def _require(ok):
    if not ok:
        raise SchemaError("La agenda de Kulturklik no coincide con la página solicitada.")


def _url(day, page):
    _require(1 <= page <= _LIMIT)
    path = f"byDate/{day.year}/{day.month}/{day.day}/byMunicipality/20/82"
    return API + path + (f"?_page={page}" if page > 1 else "")


def _field(event, field):
    value = event.get(field)
    return value if isinstance(value, str) else ""


def _screening(event, day):
    stamp = f"{day}T00:00:00Z"
    hour = _field(event, "openingHoursEs")
    link = _field(event, "sourceUrlEs")
    event_id = _field(event, "id")
    if (
        event.get("type") != 9
        or key(_field(event, "typeEs")) != "cine y audiovisuales"
        or event.get("provinceNoraCode") != "20"
        or event.get("municipalityNoraCode") != "82"
        or key(_field(event, "municipalityEs")) != "donostia san sebastian"
        or key(_field(event, "establishmentEs")) != _PLACE
        or ("urlNameEs" in event and key(_field(event, "urlNameEs")) != _PLACE)
        or event.get("urlEventEs") != HOME
        or key(_field(event, "sourceNameEs")) != "donostia kultura"
        or len(link) > 240
        or not _EVENT.fullmatch(link)
        or not re.fullmatch(r"[0-9]{16}", event_id)
        or event.get("startDate") != stamp
        or event.get("endDate") != stamp
        or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", hour)
        or ("openingHoursEu" in event and event["openingHoursEu"] != hour)
    ):
        return None
    title = " ".join(unescape(_field(event, "nameEs")).split())
    if (
        not key(title)
        or len(title) > 512
        or re.search(r"[<>\x00-\x1f\x7f]", title)
        or _CANCELLED.search(key(title))
        or _CANCELLED.search(key(_field(event, "nameEu")))
    ):
        return None
    # Las horas se refieren al acto. El campo language tampoco describe la versión de la película.
    # La URL de compra puede repetir la ficha informativa del organizador.
    row = listing("donostia-principal", event_id, title, day, hour)
    return dict(row, film_page=link)


def parse_page(data, day, page, expected=None):
    """Validar la secuencia completa de la API antes de incorporar una página."""
    _require(isinstance(data, dict))
    count, pages, current = (data.get(k) for k in ("totalItems", "totalPages", "currentPage"))
    items = data.get("items")
    _require(
        all(type(n) is int for n in (count, pages, current))
        and 0 <= count <= 2**53 - 1
        and (pages == (count + _SIZE - 1) // _SIZE or (not count and pages == 1))
        and 1 <= current == page <= max(1, pages)
        and (expected is None or expected == (count, pages))
        and isinstance(items, list)
        and len(items) == min(_SIZE, count - (page - 1) * _SIZE)
        and all(isinstance(item, dict) for item in items)
    )
    return (count, pages), [row for item in items if (row := _screening(item, day))]


def schedule_result(today: date, day: date) -> dict:
    _require(0 <= (day - today).days <= 13)
    expected = None
    rows = {}
    conflicts = set()
    notices = []
    for page in range(1, _LIMIT + 1):
        try:
            data = fetch(_url(day, page), json_data=True)
            expected, current = parse_page(data, day, page, expected)
        except (SchemaError, UpstreamError, OSError):
            if page == 1:
                raise
            notices.append(
                f"Agenda incompleta del Teatro Principal de Donostia. No se pudo verificar "
                f"la página {page} de Kulturklik. {_url(day, 1)}"
            )
            break
        for row in current:
            token = row["film_id"]
            if token in rows and row != rows[token]:
                conflicts.add(token)
            rows[token] = row
        if page >= expected[1]:
            break
    else:
        notices.append(
            f"Agenda incompleta del Teatro Principal de Donostia. Se han comprobado "
            f"{_LIMIT} de {expected[1]} páginas de Kulturklik. {_url(day, 1)}"
        )
    if conflicts:
        notices.append("Se omitieron eventos contradictorios del Teatro Principal de Donostia.")
    return {"rows": [r for k, r in rows.items() if k not in conflicts], "notices": notices}


def schedule(today: date, day: date) -> list[dict]:
    return schedule_result(today, day)["rows"]
