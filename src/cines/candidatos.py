"""Bandeja local de propuestas. Nunca alimenta directamente las búsquedas."""

import csv
import hashlib
import io
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path
from threading import Lock
from time import monotonic, time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request

from . import __version__, perfil
from .coincidencias import key
from .errors import SchemaError, UpstreamError, UsageError
from .salas import open_request, read_limited

JUNTA = "https://datosabiertos.jcyl.es/web/jcyl/risp/es/cultura-ocio/infraestructuras_culturales/1284305389968.csv"
LICENSE = "https://creativecommons.org/licenses/by/4.0/deed.es_ES"
_WEEK = 7 * 86400
_LIMIT = 4 << 20
_CATEGORY = "Cines y salas de audiovisuales"
_PROVINCES = {
    "Ávila",
    "Burgos",
    "León",
    "Palencia",
    "Salamanca",
    "Segovia",
    "Soria",
    "Valladolid",
    "Zamora",
}
_STATES = ("regular", "estacional", "ocasional", "sin_confirmar", "cerrado")
_LOCAL_LOCK = Lock()
_USAGE = """cines catalogo proponer NOMBRE MUNICIPIO WEB
cines catalogo listar
cines catalogo revisar ID ESTADO URL_EVIDENCIA
cines catalogo actualizar [--csv RUTA]
cines catalogo activar | desactivar
Estados de revisión: regular, estacional, ocasional, sin_confirmar, cerrado.
Ninguna propuesta se publica automáticamente."""


def parse_jcyl(raw: bytes) -> tuple[str, list[dict]]:
    """Separar las nueve ramas del directorio y descartar campos de contacto."""
    try:
        if len(raw) > _LIMIT:
            raise ValueError
        reader = csv.reader(io.StringIO(raw.decode("latin-1"), newline=""), delimiter=";", strict=True)
        stamp = datetime.strptime(next(reader)[0], "Fichero actualizado a fecha: %Y-%m-%d %H:%M:%S")
        header = next(reader)
        if [header[i] for i in (0, 6, 14, 16, 17, 18)] != [
            "Nombre del Organismo",
            "Localidad",
            "Posicion",
            "Directorio Superior",
            "Identificador Directorio Superior",
            "Identificador",
        ]:
            raise ValueError
        branches, rows = {}, []
        for row in reader:
            if len(row) != len(header):
                raise ValueError
            if row[16] == _CATEGORY:
                branches[row[18]] = row[0]
            else:
                rows.append((row[17], row[18], row[0], row[6], row[14], row[16]))
        if len(branches) != 9 or set(branches.values()) != _PROVINCES:
            raise ValueError
        records = {}
        for parent, uid, name, city, position, province in rows:
            if parent not in branches:
                continue
            if (
                province != branches[parent]
                or not re.fullmatch("[0-9]{1,20}", uid)
                or uid in records
                or not key(name)
                or not key(city)
                or not name.isprintable()
                or not city.isprintable()
            ):
                raise ValueError
            lat, lng = map(float, position.split("#")[:2])
            if not (39 < lat < 44 and -8 < lng < -1):
                raise ValueError
            if city == "Barco de Ávila (El)":
                city = "El Barco de Ávila"
            records[uid] = {
                "id": f"jcyl-{uid}",
                "nombre": name,
                "municipio": city,
                "provincia": province,
                "lat": lat,
                "lng": lng,
                "web": f"https://cultura.jcyl.es/web/jcyl/Cultura/es/Plantilla100Detalle/1284282053297/Directorio/{uid}/DirectorioPadre",
            }
        if {r["provincia"] for r in records.values()} != _PROVINCES:
            raise ValueError
    except (csv.Error, ValueError, IndexError, StopIteration):
        raise SchemaError(
            "Registro de la Junta incompleto o incompatible. Se conserva el corte anterior."
        ) from None
    return stamp.isoformat(), list(records.values())


def _url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme == "https"
            and parsed.hostname
            and "." in parsed.hostname
            and parsed.username is None
            and parsed.port in (None, 443)
            and not parsed.fragment
            and not parsed.query
            and len(value) <= 1024
            and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", parsed.hostname)
            and "\\" not in value
            and not re.search(r"[\x00-\x20\x7f]", value)
        ):
            return value
    except ValueError:
        pass
    raise UsageError("usa una web pública HTTPS sin credenciales, parámetros ni fragmentos")


def _path() -> Path:
    return perfil.home() / "candidatos.sqlite3"


@contextmanager
def _transaction(*, automatic=False):
    # En POSIX, cerrar otro descriptor del mismo archivo puede soltar los
    # bloqueos de SQLite de todo el proceso. Serializar también la comprobación
    # de permisos, antes de que otro hilo abra su conexión.
    timeout = 0.1 if automatic else 10
    if not _LOCAL_LOCK.acquire(timeout=timeout):
        raise sqlite3.OperationalError("hay otra actualización de propuestas en curso")
    try:
        with _connection(timeout) as db:
            yield db
    finally:
        _LOCAL_LOCK.release()


@contextmanager
def _connection(timeout):
    path = _path()
    with perfil.private_file(path):
        db = sqlite3.connect(path, timeout=timeout)
    db.row_factory = sqlite3.Row
    try:
        # Un segundo proceso volverá a comprobar la fecha bajo el mismo bloqueo.
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0] > 1:
            raise RuntimeError("Actualiza CINES para revisar las propuestas de esta versión.")
        db.execute("""CREATE TABLE IF NOT EXISTS fuente (
            id INTEGER PRIMARY KEY CHECK(id=1), activa INTEGER DEFAULT 0, corte TEXT,
            consulta INTEGER, reintento INTEGER DEFAULT 0, fallos INTEGER DEFAULT 0,
            etag TEXT, modificada TEXT)""")
        db.execute("INSERT OR IGNORE INTO fuente(id) VALUES(1)")
        db.execute("""CREATE TABLE IF NOT EXISTS propuestas (
            id TEXT PRIMARY KEY, fuente TEXT NOT NULL, datos TEXT NOT NULL, vigente INTEGER DEFAULT 1,
            estado TEXT DEFAULT 'sin_confirmar', evidencia TEXT, revision INTEGER)""")
        if db.execute("PRAGMA user_version").fetchone()[0] == 0:
            db.execute("PRAGMA user_version=1")
        yield db
        db.commit()
    finally:
        db.close()


def _download(source: sqlite3.Row) -> tuple[bytes, str | None, str | None] | None:
    headers = {"User-Agent": f"CINES/{__version__} (+https://github.com/mugar123/cines)"}
    for key_name, header in [("etag", "If-None-Match"), ("modificada", "If-Modified-Since")]:
        if source[key_name]:
            headers[header] = source[key_name]
    deadline = monotonic() + 8
    try:
        with open_request(Request(JUNTA, headers=headers), 8) as response:
            if response.status != 200:
                raise UpstreamError("No se pudo actualizar el registro de la Junta.")
            data = read_limited(response, _LIMIT, deadline)
            return data, response.headers.get("ETag"), response.headers.get("Last-Modified")
    except HTTPError as exc:
        if exc.code == 304 and (source["etag"] or source["modificada"]):
            return None
        raise


def _retry_at(error: Exception, now: int, failures: int) -> int:
    wait = now + min(86400, 3600 * 2 ** min(failures, 5))
    if isinstance(error, HTTPError) and error.headers:
        value = error.headers.get("Retry-After", "")
        try:
            if value.isascii() and value.isdigit():
                return max(wait, min(now + int(value), 253402300799))
            return max(wait, int(parsedate_to_datetime(value).timestamp()))
        except (ValueError, OverflowError, TypeError):
            pass
    return wait


def _apply(db, rows: list[dict]) -> None:
    # La ausencia de una ficha marca la discrepancia, sin deducir un cierre.
    db.execute("UPDATE propuestas SET vigente=0 WHERE fuente='jcyl'")
    for item in rows:
        data = json.dumps(item, ensure_ascii=False, sort_keys=True)
        db.execute(
            """INSERT INTO propuestas(id,fuente,datos) VALUES(?, 'jcyl', ?)
            ON CONFLICT(id) DO UPDATE SET datos=excluded.datos, vigente=1,
            estado=CASE WHEN datos=excluded.datos THEN estado ELSE 'sin_confirmar' END,
            evidencia=CASE WHEN datos=excluded.datos THEN evidencia END,
            revision=CASE WHEN datos=excluded.datos THEN revision END""",
            (item["id"], data),
        )


def update(csv_file: str | None = None, *, automatic=False) -> None:
    with _transaction(automatic=automatic) as db:
        source = db.execute("SELECT * FROM fuente").fetchone()
        now = int(time())
        if automatic and (
            not source["activa"] or (source["consulta"] is not None and now - source["consulta"] < _WEEK)
        ):
            return
        if csv_file is None and now < source["reintento"]:
            raise UpstreamError("La Junta está en espera para reintentar la descarga.")
        try:
            if csv_file is not None:
                with open(csv_file, "rb") as file:
                    response = (file.read(_LIMIT + 1), None, None)
            else:
                response = _download(source)
            if response is not None:
                data, etag, modified = response
                stamp, rows = parse_jcyl(data)
                if source["corte"] and source["corte"] > stamp:
                    raise SchemaError("El corte es anterior al guardado. Se conserva el más reciente.")
        except (OSError, HTTPException, ValueError, SchemaError, UpstreamError) as error:
            if csv_file is None:
                db.execute(
                    "UPDATE fuente SET fallos=fallos+1,reintento=?",
                    (_retry_at(error, now, source["fallos"]),),
                )
                db.commit()
            if isinstance(error, SchemaError):
                raise
            raise UpstreamError(
                "No se pudo leer el registro de la Junta. Se conserva el corte anterior."
            ) from None
        # Si la escritura se interrumpe, cerrar la transacción revierte todo
        # el lote. El registro de reintentos solo se aplica a la descarga.
        if response is not None:
            _apply(db, rows)
            db.execute("UPDATE fuente SET corte=?,etag=?,modificada=?", (stamp, etag, modified))
        db.execute("UPDATE fuente SET consulta=?", (now,))
        if csv_file is None:
            db.execute("UPDATE fuente SET fallos=0,reintento=0")


def refresh_if_due() -> str | None:
    """No abrir una base nueva ni escribir en stdout desde una búsqueda."""
    try:
        if _path().exists():
            update(automatic=True)
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        return "Revisión de propuestas pendiente. Consulta la antigüedad con cines catalogo listar."
    return None


def _date(value: int | None):
    return datetime.fromtimestamp(value, UTC).isoformat() if value else None


def snapshot() -> dict:
    with _transaction() as db:
        source = db.execute("SELECT * FROM fuente").fetchone()
        items = []
        for row in db.execute("SELECT * FROM propuestas ORDER BY id"):
            items.append(
                {
                    **json.loads(row["datos"]),
                    "fuente": row["fuente"],
                    "estado": row["estado"],
                    "en_corte": bool(row["vigente"]) if row["fuente"] == "jcyl" else None,
                    "evidencia": row["evidencia"],
                    "revisada": _date(row["revision"]),
                    "requiere_revision": (
                        not row["vigente"]
                        or row["revision"] is None
                        or (
                            row["estado"] in ("ocasional", "sin_confirmar", "estacional")
                            and int(time()) - row["revision"] >= 30 * 86400
                        )
                    ),
                }
            )
    return {
        "fuente": "Junta de Castilla y León · Registro de infraestructuras culturales",
        "url": JUNTA,
        "licencia": LICENSE,
        "actualizacion_semanal": bool(source["activa"]),
        "corte_jcyl": source["corte"],
        "consulta": _date(source["consulta"]),
        "reintento": _date(source["reintento"]),
        "total": len(items),
        "propuestas": items,
    }


def command(args: list[str]) -> None:
    match args[1:]:
        case [] | ["--help"] | ["-h"]:
            print(_USAGE)
            return
        case ["listar"]:
            pass
        case ["activar"] | ["desactivar"]:
            with _transaction() as db:
                db.execute("UPDATE fuente SET activa=?", (args[1] == "activar",))
        case ["actualizar"]:
            update()
        case ["actualizar", "--csv", path]:
            update(path)
        case ["proponer", name, city, web]:
            if any(not key(s) or len(s) > 160 or not s.isprintable() for s in (name, city)):
                raise UsageError("indica el nombre y el municipio del cine")
            web = _url(web)
            material = json.dumps([key(name), key(city), web]).encode()
            uid = "local-" + hashlib.sha256(material).hexdigest()[:20]
            data = {"id": uid, "nombre": name.strip(), "municipio": city.strip(), "web": web}
            with _transaction() as db:
                db.execute(
                    "INSERT OR IGNORE INTO propuestas(id,fuente,datos) VALUES(?,'manual',?)",
                    (uid, json.dumps(data, ensure_ascii=False)),
                )
        case ["revisar", uid, state, link] if state in _STATES:
            with _transaction() as db:
                row = db.execute(
                    "UPDATE propuestas SET estado=?, evidencia=?, revision=? WHERE id=?",
                    (state, _url(link), int(time()), uid),
                )
                if not row.rowcount:
                    raise UsageError("propuesta desconocida")
        case _:
            raise UsageError(_USAGE)
    print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
