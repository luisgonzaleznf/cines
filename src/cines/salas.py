"""Instalaciones publicadas por Renoir, independientes de las sesiones."""

import re
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET

from . import __version__
from .plazo import remaining

_VENUES = {
    16988767: ("Madrid", "Cines Princesa", "cines-princesa"),
    16988768: ("Madrid", "Renoir Plaza de España", "renoir-plaza-de-espana"),
    16988769: ("Madrid", "Renoir Retiro", "renoir-retiro"),
    16750119: ("Barcelona", "Renoir Floridablanca", "renoir-floridablanca"),
}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def open_request(request: Request, timeout: float):
    try:
        return build_opener(_NoRedirect).open(request, timeout=remaining(timeout))
    except HTTPError as error:
        error.close()
        raise


def read_limited(response, limit: int, deadline: float) -> bytes:
    """Limita los bytes y comprueba el plazo aunque el servidor siga enviando datos."""
    body = bytearray()
    while len(body) <= limit:
        remaining(deadline - monotonic())
        chunk = response.read1(min(65536, limit + 1 - len(body)))
        remaining(deadline - monotonic())
        if not chunk:
            break
        body.extend(chunk)
    return bytes(body)


def fetch_page(url: str, *, timeout: int, limit: int) -> str:
    """Lee únicamente la página del origen oficial, con tamaño limitado."""
    request = Request(
        url,
        headers={
            "User-Agent": f"CINES/{__version__} (+https://github.com/mugar123/cines)",
            "Accept": "text/html",
        },
    )
    timeout = remaining(timeout)
    try:
        deadline = monotonic() + timeout
        with open_request(request, timeout=timeout) as response:
            if response.status != 200 or response.headers.get_content_type() != "text/html":
                return ""
            body = read_limited(response, limit, deadline)
            return body.decode() if len(body) <= limit else ""
    except (OSError, HTTPException, UnicodeError):
        remaining()
        return ""


def _parse_rooms(page: str, venue: str) -> list[dict]:
    # El fragmento contiene divs hermanos. Dos salas de Princesa omiten
    # el cierre de un icono decorativo. No se corrigen las tablas rotas.
    page = page.replace('<i class="fa fa-laptop"></td>', "</td>").replace("&nbsp;", " ")
    page = re.sub(r"<(?:br ?/?|/?p)>", " ", page)
    try:
        root = ET.fromstring("<rooms>" + page + "</rooms>")
    except ET.ParseError:
        return []
    result = []
    seen = set()
    for block in root.findall("div"):
        headers, tables = block.findall("h5"), block.findall("div/div/table")
        if len(headers) != 1 or len(tables) != 1:
            return []
        header = headers[0]
        number = re.fullmatch(r"Sala ([1-9][0-9]{0,17})", (header.text or "").strip())
        if not number or (header.findtext("span") or "").strip() != venue:
            return []
        n = int(number[1])
        if n in seen:
            return []
        seen.add(n)
        fields = {}
        for row in tables[0].findall("tbody/tr"):
            cells = row.findall("td")
            if len(cells) != 3 or len(cells[1]) or len(cells[2]):
                return []
            name = (cells[1].text or "").strip()
            if name in fields:
                return []
            fields[name] = " ".join((cells[2].text or "").split())
        capacity = fields.get("Aforo", "")
        mobility = fields.get("Personas con movilidad reducida")
        sound = fields.get("Sonido")
        if not re.fullmatch(r"[1-9][0-9]{0,17}", capacity) or not mobility or not sound:
            return []
        result.append(
            {"numero": n, "aforo": int(capacity), "movilidad_reducida": mobility, "sonido": sound}
        )
    return result


def rooms(cinema: dict, demo: bool = False) -> tuple[list[dict], str]:
    venue = _VENUES.get(cinema["id"])
    if demo or not venue or cinema["localidad_nombre"].strip().casefold() != venue[0].casefold():
        return [], ""
    url = f"https://www.cinesrenoir.com/cine/{venue[2]}/salas/"
    if cinema.get("recinto_id"):
        from . import registro

        def read():
            if details := _parse_rooms(fetch_page(url, timeout=5, limit=128 << 10), venue[1]):
                return details
            raise ValueError("No se pudo confirmar la ficha")

        try:
            rooms, _ = registro.cached(f"salas:{venue[2]}", 30 * 86400, read)
            return rooms, url
        except registro.Unavailable:
            return [], url
    return _parse_rooms(fetch_page(url, timeout=5, limit=128 << 10), venue[1]), url
