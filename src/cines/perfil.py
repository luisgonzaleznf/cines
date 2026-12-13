"""Preferencias y entrega de avisos compatibles con el perfil local de CINES."""

import hashlib
import json
import os
import stat
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import letterboxd, planes
from .letterboxd import NoExport, load

if os.name == "nt":
    import msvcrt
else:
    import fcntl

_CONFIG = "config.json"
_HISTORY = "alertas.json"


def home() -> Path:
    if override := os.environ.get("CINES_HOME"):
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        if not base.is_absolute():
            raise ValueError("LOCALAPPDATA debe ser una ruta absoluta")
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        if not base.is_absolute():
            raise ValueError("XDG_CONFIG_HOME debe ser una ruta absoluta")
    return base / "cines"


def _read(name: str) -> dict:
    try:
        value = json.loads((home() / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError):
        raise ValueError(f"{name} no es JSON válido") from None
    if value is None and name != _CONFIG:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{name} no es JSON válido")
    return value


def config() -> dict:
    cfg = _read(_CONFIG)
    place = cfg.setdefault("ubicacion", {})
    aliases = cfg.setdefault("titulos_es", {})
    export = cfg.setdefault("exportacion", "")
    if (
        not isinstance(place, dict)
        or not isinstance(place.get("ciudad", ""), str)
        or not isinstance(place.get("coords", ""), str)
        or type(place.get("radio", 0)) not in (int, float)
        or not -sys.float_info.max <= place.get("radio", 0) <= sys.float_info.max
        or not isinstance(aliases, dict)
        or not all(isinstance(v, str) for v in aliases.values())
        or not isinstance(export, str)
    ):
        raise ValueError(f"{_CONFIG} no es JSON válido")
    return cfg


def _write(name: str, data: dict) -> None:
    directory = home()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".cines-", delete_on_close=False) as out:
        out.write((json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode())
        out.close()
        os.replace(out.name, directory / name)


def _save(cfg: dict) -> None:
    _write(_CONFIG, {k: v for k, v in cfg.items() if v or k not in ("exportacion", "titulos_es")})


@contextmanager
def private_file(path: Path):
    """Crear un archivo regular en el perfil con permisos del usuario."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "nt":
        # Windows hereda los permisos del directorio del perfil local.
        try:
            attributes = path.lstat().st_file_attributes
        except FileNotFoundError:
            pass
        else:
            if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("enlace no permitido en el perfil")
        flags = os.O_BINARY
    else:
        flags = os.O_NOFOLLOW
    fd = os.open(path, os.O_CREAT | os.O_RDWR | flags, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("archivo de perfil no válido")
        if os.name != "nt":
            if info.st_uid != os.getuid():
                raise ValueError("propietario de perfil no válido")
            if stat.S_IMODE(info.st_mode) != 0o600:
                os.fchmod(fd, 0o600)
        yield fd
    finally:
        os.close(fd)


@contextmanager
def lock_file(name: str | Path):
    """Bloquear un archivo auxiliar estable durante la sustitución del JSON."""
    path = Path(name)
    if not path.is_absolute():
        path = home() / path
    with private_file(path) as fd:
        if os.name == "nt":
            # El rango puede extenderse más allá del final del archivo vacío.
            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield


def reset_alerts() -> None:
    with lock_file("alertas.lock"):
        _write(_HISTORY, {})


def _number(value: float) -> str:
    # Para coordenadas y radios válidos, %g de Go usa la representación
    # decimal más corta, sin el .0 de los enteros escritos como float.
    return repr(float(value)).removesuffix(".0")


def deliver(q: dict, result: dict, demo: bool, limit: int, notify=None) -> None:
    coords = q.get("coords", "")
    if coords:
        coords = ",".join(_number(v) for v in planes.coords(coords))
    zone = f"{planes.key(q.get('ciudad', ''))}|{coords}|{_number(q.get('radio', 0))}|"
    name = "alertas-demo.json" if demo else _HISTORY
    fresh, batch = [], set()
    with lock_file("alertas.lock"):
        seen = _read(name)
        if not all(isinstance(value, bool) for value in seen.values()):
            raise ValueError(f"{name} no es JSON válido")
        for session in result["sesiones"]:
            movie = session.get("pelicula_id") or planes.key(session.get("pelicula", ""))
            digest = hashlib.sha256(f"{zone}{movie}".encode()).hexdigest()
            if seen.get(digest) or digest in batch:
                continue
            batch.add(digest)
            if len(fresh) < (limit or 10):
                seen[digest] = True
                fresh.append(session)
        result.update(sesiones=fresh, total_encontrado=len(batch))
        if fresh:
            # La notificación y la escritura forman parte de la misma sección
            # crítica. Si falla la entrega, el siguiente proceso podrá reintentar.
            if notify:
                notify(fresh)
            _write(name, seen)


def _settings(args: list[str], cfg: dict) -> None:
    place = cfg["ubicacion"]
    if not args or args == ["ver"]:
        print(json.dumps(place, ensure_ascii=False, indent=2, sort_keys=True))
        return
    if len(args) != 3 or args[0] != "set":
        raise ValueError("uso: cines config set ciudad|coords|radio VALOR")
    _, key, raw = args
    if key in ("ciudad", "coords"):
        place.pop("coords" if key == "ciudad" else "ciudad", None)
        place[key] = raw
    elif key == "radio":
        try:
            radius = float(raw)
        except ValueError:
            raise ValueError("radio no válido") from None
        if radius <= 0:
            raise ValueError("radio no válido")
        place[key] = int(radius) if radius.is_integer() else radius
    else:
        raise ValueError("ajustes disponibles: ciudad, coords y radio")
    check = place.copy()
    if key == "radio" and not (check.get("ciudad") or check.get("coords")):
        check["ciudad"] = "Madrid"
    try:
        planes.validate_place(check)
    except ValueError as exc:
        raise ValueError(str(exc)) from None
    _save(cfg)
    print("Preferencias guardadas localmente.")


def command(args: list[str]) -> None:
    cfg = config()
    if args[0] == "config":
        _settings(args[1:], cfg)
        return
    usage = "uso: cines letterboxd vincular RUTA | estado | alias ORIGINAL LOCAL | desvincular"
    match args[1:]:
        case ["vincular", path]:
            cfg["exportacion"] = os.path.abspath(path)
        case ["estado"]:
            if not cfg["exportacion"]:
                print("Sin exportación vinculada.")
                return
        case ["desvincular"]:
            cfg.update(exportacion="", titulos_es={})
            _save(cfg)
            print("Referencia y equivalencias eliminadas. Los archivos originales se conservan.")
            return
        case ["alias", original, local] if planes.key(original) and planes.key(local):
            letterboxd.parse_alias(local)
            cfg["titulos_es"][letterboxd.alias_key(original)] = local
            _save(cfg)
            print("Equivalencia local guardada.")
            return
        case _:
            raise ValueError(usage)

    try:
        data = load(cfg)
    except NoExport:
        message = "Carpeta vinculada. Guarda allí un archivo letterboxd-*.zip o watchlist.csv."
    else:
        message = (
            f"Letterboxd · exportación local · {len(data['films'])} pendientes · "
            f"archivo del {planes.stamp(data['updated'])}"
        )
    if args[1] == "vincular":
        _save(cfg)
    print(message)
