"""Catálogo versionado y caché de hechos públicos. Nunca guarda la consulta del usuario."""

import hashlib
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from functools import lru_cache
from importlib.resources import files
from threading import Lock
from uuid import uuid4

from . import perfil
from .errors import UpstreamError
from .plazo import remaining

_LOCAL_LOCK = Lock()


@lru_cache(maxsize=1)
def venues():
    raw = files("cines").joinpath("datos/recintos.json").read_bytes()
    records = json.loads(raw)
    if len({v["recinto_id"] for v in records}) != len(records) or len({v["id"] for v in records}) != len(
        records
    ):
        raise ValueError("Identificadores de recinto repetidos")
    return hashlib.sha256(raw).hexdigest(), {v["recinto_id"]: v for v in records}


@contextmanager
def connection():
    # En POSIX, cerrar otro descriptor del mismo proceso puede liberar los
    # bloqueos de SQLite. No abrir el archivo de nuevo durante la transacción.
    # Las llamadas de red se realizan con la conexión cerrada.
    if not _LOCAL_LOCK.acquire(timeout=remaining(4)):
        raise sqlite3.OperationalError("El catálogo está ocupado")
    try:
        with _connection() as db:
            yield db
    finally:
        _LOCAL_LOCK.release()


@contextmanager
def _connection():
    directory = perfil.home()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = directory / "recintos.sqlite3"
    if file.is_symlink():
        raise OSError("El catálogo local debe ser un archivo normal")
    with perfil.private_file(file):
        pass
    with closing(sqlite3.connect(file, timeout=remaining(4))) as con, con:
        con.execute("PRAGMA trusted_schema = OFF")
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version > 1:
            raise RuntimeError("Actualiza CINES para leer esta versión del catálogo.")
        if version == 0:
            con.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS metadata (digest TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS recintos (
              recinto_id TEXT PRIMARY KEY, cine_id INTEGER UNIQUE NOT NULL, origen TEXT NOT NULL,
              verificado TEXT NOT NULL, estado TEXT NOT NULL, ficha TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS cache (
              clave TEXT PRIMARY KEY, datos TEXT, comprobado REAL DEFAULT 0, vence REAL DEFAULT 0,
              reintento REAL DEFAULT 0, errores INTEGER DEFAULT 0, propietario TEXT, bloqueo REAL DEFAULT 0);
            PRAGMA user_version=1;
            COMMIT;
            """)
        yield con


def inventory():
    digest, records = venues()
    try:
        with connection() as con:
            if not con.execute("SELECT 1 FROM metadata WHERE digest=?", (digest,)).fetchone():
                con.execute("DELETE FROM recintos")
                con.executemany(
                    "INSERT INTO recintos VALUES (?,?,?,?,?,?)",
                    [
                        (
                            rid,
                            v["id"],
                            v["url_cartelera"],
                            v["verificado"],
                            v.get("estado", "activo"),
                            json.dumps(v, ensure_ascii=False),
                        )
                        for rid, v in records.items()
                    ],
                )
                con.execute("DELETE FROM metadata")
                con.execute("INSERT INTO metadata VALUES (?)", (digest,))
            # El contenido ejecutable (URLs, adaptadores) queda fijado por el paquete.
            rows = con.execute("SELECT recinto_id FROM recintos WHERE estado='activo'").fetchall()
            return [records[r] for (r,) in rows if r in records]
    except (OSError, sqlite3.Error):
        # Un perfil de solo lectura aún puede consultar los recintos del paquete.
        return [v for v in records.values() if v.get("estado", "activo") == "activo"]


class Unavailable(UpstreamError):
    def __init__(self, last=0):
        self.last = datetime.fromtimestamp(last, UTC).isoformat(timespec="seconds") if last else ""
        super().__init__("Fuente no disponible" + (f". Última comprobación {self.last}" if last else ""))


def cached(key, valid_for, fetch, *, clock=time.time, domain=""):
    """Una reserva por clave en SQLite evita descargas simultáneas sin bloquear otras sedes."""
    owner = uuid4().hex
    start = time.monotonic()
    while True:
        remaining()
        try:
            with connection() as db:
                db.execute("INSERT OR IGNORE INTO cache(clave) VALUES (?)", (key,))
                data, checked, expiry, retry, errors, lease = db.execute(
                    "SELECT datos,comprobado,vence,reintento,errores,bloqueo FROM cache WHERE clave=?",
                    (key,),
                ).fetchone()
                now = clock()
                if data is not None and checked <= now < expiry:
                    try:
                        return json.loads(data), checked
                    except ValueError:
                        pass
                if (
                    domain
                    and db.execute(
                        "SELECT 1 FROM cache WHERE clave=? AND reintento>?", ("pausa:" + domain, now)
                    ).fetchone()
                ):
                    raise Unavailable(checked)
                if now < retry:
                    raise Unavailable(checked)
                if lease <= now or lease > now + 90:
                    db.execute(
                        "UPDATE cache SET propietario=?,bloqueo=? WHERE clave=?", (owner, now + 90, key)
                    )
                    break
        except (sqlite3.Error, OSError):
            # No guardar contenido ni identificadores personales en otras carpetas.
            try:
                return fetch(), clock()
            except Exception as exc:
                raise Unavailable() from exc
        if time.monotonic() - start >= 8:
            raise Unavailable(checked)
        time.sleep(remaining(0.08))
    try:
        result = fetch()
        remaining()
        raw = json.dumps(result, ensure_ascii=False, allow_nan=False)
    except Exception as exc:
        wait = max(min(1800, 30 * 2 ** min(errors, 6)), int(getattr(exc, "retry_after", 0) or 0))
        with connection() as db:
            if domain and hasattr(exc, "retry_after"):
                db.execute(
                    """INSERT INTO cache(clave,reintento) VALUES (?,?) ON CONFLICT(clave)
                    DO UPDATE SET reintento=max(reintento,excluded.reintento)""",
                    ("pausa:" + domain, clock() + wait),
                )
            db.execute(
                "UPDATE cache SET propietario=NULL,bloqueo=0,errores=errores+1,reintento=? WHERE clave=? AND propietario=?",
                (clock() + wait, key, owner),
            )
        raise Unavailable(checked) from exc
    checked = clock()
    with connection() as db:
        db.execute(
            """UPDATE cache SET datos=?,comprobado=?,vence=?,propietario=NULL,bloqueo=0,
                      reintento=0,errores=0 WHERE clave=? AND propietario=?""",
            (raw, checked, checked + valid_for, key, owner),
        )
        db.execute(
            "DELETE FROM cache WHERE vence<? AND reintento<? AND bloqueo=0 AND clave!=?",
            (checked - 31 * 86400, checked, key),
        )
    return result, checked
