"""Consultas públicas de CarteleraCines.es y proveedor local de demostración."""

import hashlib
import html
import json
import re
import threading
import time
from datetime import date, timedelta
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request

from . import __version__, planes
from .errors import SchemaError, UpstreamError
from .plazo import remaining
from .salas import open_request, read_limited, rooms

__all__ = ["Client", "Demo", "rooms", "valid_ticket"]

_ENDPOINT = "https://www.carteleracines.es/mcp_server.php"
_TICKET = re.compile(
    r"https://www\.carteleracines\.es/tickets/click/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*/?"
)
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_MAX_RESPONSE = 32 << 20
_MAX_CACHED = 2 << 20


def valid_ticket(url: str) -> bool:
    """Valida la URL entera antes de ofrecerla o abrirla en el navegador."""
    return isinstance(url, str) and _TICKET.fullmatch(url) is not None


def _object(value) -> dict:
    if not isinstance(value, dict):
        raise SchemaError("formato de cartelera inesperado, falta un objeto")
    return value


def _array(value, name: str) -> list:
    if not isinstance(value, list):
        raise SchemaError(f"respuesta sin lista de {name}")
    return value


def _text(value) -> str:
    if value is None:
        return ""
    if not isinstance(value, str) or re.search(r"[\ud800-\udfff]", value):
        raise SchemaError("formato de cartelera inesperado, se esperaba texto")
    return value


def _clean(value) -> str:
    return _CONTROL.sub(" ", _text(value)).strip()


def _plain(value) -> str:
    text = html.unescape(re.sub(r"<[^>]*>", " ", _text(value)))
    return " ".join(_clean(text).split())


def _identifier(value) -> int:
    if value is None:
        return 0
    if type(value) is not int:
        raise SchemaError("identificador de cartelera no válido")
    return value


def _number(value) -> int:
    # El proveedor alterna enteros con cadenas numéricas en año y duración.
    if value is None or value == "":
        return 0
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]{1,18}", value):
        return int(value)
    raise SchemaError("año o duración de película no válidos")


def _film(data: dict) -> dict:
    minutes = _number(data.get("duracion"))
    release = _clean(data.get("fecha_estreno"))
    year = _number(data.get("ano"))
    if not year and re.match(r"[0-9]{4}", release):
        year = int(release[:4])
    return {
        "film_id": _identifier(data.get("id")),
        "title": _clean(data.get("titulo")),
        "original": _clean(data.get("titulo_original")),
        "year": year,
        "minutes": minutes if 0 < minutes <= 1440 else 0,
        "release": release,
    }


def _matches(title: str, film: dict) -> bool:
    query = planes.key(title)
    return bool(query) and query in (planes.key(film["title"]), planes.key(film["original"]))


def _listing(film: dict, slot: dict, cinema_id: int | None = None) -> dict:
    sid = _identifier(slot.get("id_cine"))
    if cinema_id is None:
        cinema_id = sid
    if cinema_id <= 0 or sid not in (0, cinema_id):
        raise SchemaError("identificadores de cine incoherentes en la cartelera")
    url = _text(slot.get("urlticket"))
    room = slot.get("sala")
    if type(room) is int and 0 < room <= 2**53 - 1:
        room = str(room)
    elif isinstance(room, str) and len(room) <= 32:
        room = _clean(room)
    else:
        room = ""
    return {
        **film,
        **({"room": room} if room else {}),
        "cinema_id": cinema_id,
        "date": _text(slot.get("fecha")),
        "hour": _text(slot.get("hora")),
        "version": _clean(slot.get("version")),
        "url": url if valid_ticket(url) else "",
    }


def _batch(data: dict) -> list[dict]:
    result = []
    for item in _array(data.get("peliculas"), "películas para la localidad"):
        film = _film(_object(item))
        cinemas = item.get("cines")
        # Cuando no hay pases se recibe [] en vez del mapa habitual.
        if cinemas == []:
            continue
        if not isinstance(cinemas, dict):
            raise SchemaError("película sin lista de cines válida")
        for cinema in cinemas.values():
            cinema_id = _identifier(_object(cinema).get("id"))
            for slot in _array(cinema.get("sesiones"), "sesiones del cine"):
                result.append(_listing(film, _object(slot), cinema_id))
    return result


def _nearby(data: list, radius: float) -> list[dict]:
    result = []
    for item in _array(data, "cines cercanos"):
        cinema_id = _identifier(_object(item).get("id"))
        name = _clean(item.get("nombre"))
        city = _clean(item.get("localidad_nombre"))
        km = item.get("distancia_km")
        if km is None or cinema_id <= 0 or not name or not city:
            continue
        if type(km) not in (int, float):
            raise SchemaError("distancia de cine no válida")
        if not 0 <= km <= radius:
            continue
        cinema = {
            "id": cinema_id,
            "nombre": name,
            "direccion": _clean(item.get("direccion")),
            "localidad_nombre": city,
            "distancia_km": km,
        }
        code = item.get("codigo_postal")
        if type(code) is int:
            code = str(code)
        if code := _clean(code):
            cinema["codigo_postal"] = code
        result.append(cinema)
    return result


def _movie(title: str, data: dict) -> dict:
    film = _film(data)
    if not _matches(title, film):
        raise RuntimeError(
            "la ficha devuelta no coincide. Prueba con el título completo en castellano o en versión original"
        )
    if film["film_id"] <= 0 or not planes.key(film["title"]):
        raise SchemaError("ficha sin identificar")
    age = data.get("calificacion")
    if type(age) is int and age >= 0:
        age = str(age)
    movie = {
        "fuente": planes.SOURCE_NAME,
        "pelicula_id": film["film_id"],
        "titulo": film["title"],
        "titulo_original": film["original"],
        "anio": film["year"],
        "duracion_min": film["minutes"],
        "pais": _plain(data.get("pais")),
        "sinopsis": _plain(data.get("sinopsis")),
        "direccion": _plain(data.get("directores_texto")),
        "reparto": _plain(data.get("actores_texto")),
        "generos": _plain(data.get("generos_texto")),
        "calificacion": _plain(age) if isinstance(age, str) else "",
    }
    try:
        if date.fromisoformat(film["release"]).isoformat() == film["release"]:
            movie["fecha_estreno"] = film["release"]
    except ValueError:
        pass
    return {k: v for k, v in movie.items() if v}


def _json(raw: str) -> dict:
    try:
        return _object(json.loads(raw))
    except (ValueError, RecursionError) as error:
        raise SchemaError("formato de cartelera inesperado, JSON no válido") from error


def _post(payload: bytes) -> dict:
    request = Request(
        _ENDPOINT,
        data=payload,
        headers={
            "User-Agent": f"cines-cli/{__version__}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
    )
    timeout = remaining(15)
    try:
        deadline = time.monotonic() + timeout
        with open_request(request, timeout=timeout) as response:
            if response.status != 200:
                raise UpstreamError(f"CarteleraCines.es devolvió HTTP {response.status}")
            body = read_limited(response, _MAX_RESPONSE, deadline)
    except HTTPError as error:
        raise UpstreamError(f"CarteleraCines.es devolvió HTTP {error.code}") from error
    except TimeoutError as error:
        remaining()
        raise UpstreamError("CarteleraCines.es no respondió a tiempo") from error
    except (OSError, HTTPException) as error:
        remaining()
        raise UpstreamError("error de conexión con CarteleraCines.es") from error
    if len(body) > _MAX_RESPONSE:
        raise SchemaError("respuesta de cartelera demasiado grande")
    try:
        raw = body.decode("utf-8-sig").strip()
    except UnicodeError as error:
        raise SchemaError("codificación de cartelera no válida") from error
    if raw.startswith(("event:", "data:", ":")):
        raw = "\n".join(line[5:].lstrip() for line in raw.splitlines() if line.startswith("data:"))
    rpc = _json(raw)
    if rpc.get("error") is not None:
        raise UpstreamError("CarteleraCines.es no pudo resolver la petición")
    if rpc.get("jsonrpc") != "2.0" or rpc.get("id") != 1:
        raise SchemaError("respuesta JSON-RPC sin identificar")
    return _object(rpc.get("result"))


class Client:
    """Una caché en memoria por cliente, exclusivamente para lecturas públicas."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cache: dict[bytes, tuple[float, bytes]] = {}

    def _call(self, name: str, args: dict, decode):
        payload = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": args},
            },
            sort_keys=True,
        ).encode()
        key = hashlib.sha256(payload).digest()
        remaining()
        with self._lock:
            remaining()
            now = time.monotonic()
            self._cache = {k: reply for k, reply in self._cache.items() if now < reply[0]}
            if key in self._cache:
                return json.loads(self._cache[key][1])
            result = _post(payload)
            if result.get("isError") or result.get("content") == []:
                raise UpstreamError(
                    f"CarteleraCines.es no pudo resolver {name}. Revisa la localidad, el título y la fecha"
                )
            content = _array(result.get("content"), "contenidos")
            first = _object(content[0])
            if first.get("type") != "text" or not isinstance(first.get("text"), str):
                raise SchemaError(f"respuesta sin texto de {name}")
            text = _text(first["text"])
            envelope = _json(text)
            if envelope.get("ok") is not True or envelope.get("data") is None:
                raise UpstreamError(
                    f"sin respuesta válida para {name}. Comprueba la localidad y el título"
                )
            decoded = decode(envelope["data"])
            # La respuesta original repite los argumentos en "query". Solo se
            # guardan campos públicos validados, sin coordenadas ni filtros.
            if len(content) == 1 and len(text.encode()) <= _MAX_CACHED:
                cached = json.dumps(decoded, ensure_ascii=False, separators=(",", ":")).encode()
                if len(cached) <= _MAX_CACHED:
                    if len(self._cache) >= 12:
                        self._cache.clear()
                    self._cache[key] = (time.monotonic() + 30, cached)
            return decoded

    def nearby(self, q: dict) -> list[dict]:
        radius = q.get("radio") or 10
        args = {"radio_km": radius, "limit": 50}
        if q.get("coords"):
            args["lat"], args["lng"] = planes.coords(q["coords"])
        else:
            args["localidad"] = q["ciudad"]
        return self._call("find_nearby_cines", args, lambda data: _nearby(data, radius))

    def listings(self, city: str, day: str, film: str = "", releases: bool = False) -> list[dict]:
        if not film:
            return self._local(city, day, day, releases)

        def by_title(data):
            slots = _array(_object(data).get("sesiones"), "sesiones para el título")
            if not slots:
                return []
            movie = _film(_object(data.get("pelicula")))
            if not _matches(film, movie):
                raise RuntimeError(
                    "el título devuelto no coincide con la búsqueda. Prueba con el título completo o consulta la cartelera"
                )
            return [_listing(movie, _object(slot)) for slot in slots]

        args = {"localidad": city, "fecha_inicio": day, "fecha_fin": day, "pelicula": film}
        return self._call("find_movie_showtimes", args, by_title)

    def releases(self, city: str, first: str, last: str) -> list[dict]:
        return self._local(city, first, last, True)

    def _local(self, city: str, first: str, last: str, releases: bool) -> list[dict]:
        args = {"localidad": city, "fecha_inicio": first, "fecha_fin": last}
        if releases:
            args["solo_estrenos"] = True
        return self._call("get_cartelera_localidad", args, lambda data: _batch(_object(data)))

    def movie(self, title: str) -> dict:
        return self._call(
            "get_movie_details", {"pelicula": title}, lambda data: _movie(title, _object(data))
        )


class Demo:
    """Datos ficticios sin conexión, con los mismos campos que la fuente pública."""

    _films = {
        10: {
            "titulo": "La última órbita",
            "titulo_original": "The Last Orbit",
            "duracion_min": 108,
            "sinopsis": "Una tripulación tiene una noche para volver a la Tierra.",
            "direccion": "Inés Vela",
            "reparto": "Álex Sol, Noa Mar",
            "generos": "Ciencia ficción",
        },
        11: {
            "titulo": "Hotel Bruma",
            "duracion_min": 92,
            "sinopsis": "Dos viajeros investigan una desaparición en un hotel.",
            "generos": "Misterio",
        },
    }

    def nearby(self, q: dict) -> list[dict]:
        return [
            {
                "id": 1,
                "nombre": "Cine Alameda",
                "direccion": "Plaza del Bosque, 2",
                "codigo_postal": "28001",
                "localidad_nombre": "Madrid",
                "distancia_km": 0.8,
            },
            {
                "id": 2,
                "nombre": "Salas Mirador",
                "direccion": "Calle del Viento, 3",
                "codigo_postal": "28002",
                "localidad_nombre": "Madrid",
                "distancia_km": 2.4,
            },
        ]

    def listings(self, city: str, day: str, film: str = "", releases: bool = False) -> list[dict]:
        result = []
        for film_id, cinema_id, hour, version in (
            (10, 1, "18:15:00", "VOSE · Dolby Atmos"),
            (10, 2, "20:30:00", "VOSE · IMAX"),
            (11, 2, "21:05:00", "Doblada · 4DX"),
            (10, 1, "22:40:00", "VOSE"),
        ):
            data = self._films[film_id]
            row = {
                "film_id": film_id,
                "cinema_id": cinema_id,
                "date": day,
                "hour": hour,
                "version": version,
                "title": data["titulo"],
                "original": data.get("titulo_original", ""),
                "year": 2026,
                "minutes": data["duracion_min"],
                "url": "",
                "release": "",
            }
            if (not releases or film_id == 10) and (not film or _matches(film, row)):
                result.append(row)
        return result

    def movie(self, title: str) -> dict:
        for film_id, data in self._films.items():
            if planes.key(title) in (
                planes.key(data["titulo"]),
                planes.key(data.get("titulo_original", data["titulo"])),
            ):
                return {"fuente": planes.DEMO_SOURCE, "pelicula_id": film_id, "anio": 2026, **data}
        raise RuntimeError("película no incluida en la demostración")

    def releases(self, city: str, first: str, last: str) -> list[dict]:
        start, end = date.fromisoformat(first), date.fromisoformat(last)
        return [
            dict(row, release=first)
            for i in range((end - start).days + 1)
            for row in self.listings(city, (start + timedelta(days=i)).isoformat(), releases=True)
        ]
