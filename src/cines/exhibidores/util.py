"""Límites y validaciones comunes a las fuentes HTML de los exhibidores."""

import hashlib
import math
import re
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request
from zoneinfo import ZoneInfo

from .. import __version__, planes
from ..errors import SchemaError, UpstreamError
from ..plazo import remaining
from ..salas import open_request, read_limited

MONTHS = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
)
DAYS = "lunes martes miercoles jueves viernes sabado domingo".split()
EUROS = r"([1-9][0-9]?(?:[,.][0-9]{1,2})?)\s*€"
_LIMIT = 512 << 10


class RetryLater(UpstreamError):
    def __init__(self, status: int, header: str = ""):
        super().__init__(f"La web del cine devolvió HTTP {status}. Vuelve a intentarlo más tarde.")
        self.retry_after = 60
        try:
            if re.fullmatch(r"[0-9]{1,10}", header):
                self.retry_after = int(header)
            else:
                delta = parsedate_to_datetime(header) - datetime.now(UTC)
                self.retry_after = max(0, math.ceil(delta.total_seconds()))
        except (ValueError, TypeError, OverflowError):
            pass


def fetch(url: str) -> str:
    """Solo para URLs oficiales definidas por los conectores, sin redirecciones."""
    headers = {
        "User-Agent": f"CINES/{__version__} (+https://github.com/mugar123/cines)",
        "Accept": "text/html",
    }
    timeout = remaining(8)
    deadline = monotonic() + timeout
    try:
        with open_request(Request(url, headers=headers), timeout=timeout) as response:
            if response.status != 200 or response.headers.get_content_type() != "text/html":
                raise SchemaError("El cine no devolvió una página HTML.")
            body = read_limited(response, _LIMIT, deadline)
    except HTTPError as exc:
        remaining()
        retry = (exc.headers or {}).get("Retry-After", "")
        if exc.code in (429, 503) or retry:
            raise RetryLater(exc.code, retry) from None
        raise UpstreamError(f"La web del cine devolvió HTTP {exc.code}.") from None
    except (OSError, HTTPException):
        remaining()
        raise UpstreamError("No se pudo consultar la web del cine.") from None
    if len(body) > _LIMIT:
        raise SchemaError("La página del cine supera el tamaño previsto.")
    try:
        return body.decode("utf-8-sig")
    except UnicodeError:
        raise SchemaError("Codificación inesperada en la web del cine.") from None


def text(node) -> str:
    if node is None:
        return ""
    clean = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", node.get_text(" "))
    return " ".join(clean.split())


def dated(today: date, day: int, month: int, *, past: int = 14, future: int = 90) -> date:
    """No reutilizar una fecha sin año que queda fuera de la ventana publicada."""
    for year in (today.year, today.year + 1, today.year - 1):
        try:
            value = date(year, month, day)
        except ValueError:
            continue
        if -past <= (value - today).days <= future:
            return value
    raise SchemaError("Fecha de cartelera inválida o fuera del periodo esperado.")


def listing(
    source: str,
    identity: str,
    title: str,
    day: date,
    hour: str,
    *,
    year: int = 0,
    minutes: int = 0,
    version: str = "",
    release: str = "",
) -> dict:
    if len(title) > 512:
        raise SchemaError("Título demasiado largo en la cartelera.")
    try:
        start = planes.parse_local(day.isoformat(), hour, ZoneInfo("Europe/Madrid"))
    except ValueError:
        raise SchemaError("Hora local no válida en la cartelera del cine.") from None
    # Espacio separado de los IDs externos y dentro del rango de enteros exactos de JSON en JS.
    digest = hashlib.sha256(f"{source}:{identity}".encode()).digest()
    film_id = 8_000_000_000_000_000 + int.from_bytes(digest[:6])
    return {
        "film_id": film_id,
        "title": title,
        "original": "",
        "year": year,
        "minutes": minutes,
        "date": day.isoformat(),
        "hour": start.strftime("%H:%M:%S"),
        "version": version,
        "url": "",
        "release": release,
    }


def amount(value: str) -> float:
    return float(value.replace(",", "."))


def euros(value: float) -> str:
    return f"{value:.2f} €".replace(".00 €", " €").replace(".", ",")
