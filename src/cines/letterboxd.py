"""Lectura local de la lista de pendientes. Los ZIP nunca se extraen."""

import csv
import io
import os
import re
import stat
import sys
import zipfile
import zlib
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import planes

MAX_CSV = 12 << 20


class NoExport(ValueError):
    """Una carpeta vacía puede vincularse antes de la primera exportación."""


def latest(path: str) -> Path:
    if not path:
        raise ValueError("vincula tu exportación con cines letterboxd vincular RUTA")
    source = Path(path)
    try:
        mode = source.stat().st_mode
    except (ValueError, OSError):
        raise ValueError("no se pudo acceder a la exportación de Letterboxd") from None
    if stat.S_ISREG(mode):
        return source
    if not stat.S_ISDIR(mode):
        raise ValueError("se requiere un ZIP o CSV normal")

    choices = []
    try:
        for entry in source.iterdir():
            name = entry.name.lower()
            if name != "watchlist.csv" and not (
                name.startswith("letterboxd-") and name.endswith(".zip")
            ):
                continue
            try:
                info = entry.lstat()
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode):
                choices.append((info.st_mtime_ns, entry.name, entry))
    except OSError:
        raise ValueError("no se pudo leer la carpeta de exportaciones") from None
    if not choices:
        raise NoExport("no hay archivos letterboxd-*.zip ni watchlist.csv en la carpeta vinculada")
    return max(choices)[2]


def _read_zip(file) -> bytes:
    try:
        with zipfile.ZipFile(file) as archive:
            target = None
            for entry in archive.infolist():
                name = entry.filename.lower()
                folder, _, child = name.partition("/")
                if name != "watchlist.csv" and not (
                    folder.startswith("letterboxd-") and child == "watchlist.csv"
                ):
                    continue
                if target is not None:
                    raise ValueError("más de un watchlist.csv en el ZIP")
                target = entry
            if target is None:
                raise ValueError("no hay watchlist.csv en el ZIP")
            if target.file_size > MAX_CSV:
                raise ValueError("watchlist.csv excede 12 MiB")
            with archive.open(target) as stream:
                return stream.read(MAX_CSV + 1)
    except (zipfile.BadZipFile, EOFError, zlib.error, UnicodeError):
        raise ValueError("ZIP de Letterboxd no válido") from None
    except (OSError, RuntimeError):
        raise ValueError("no se pudo leer watchlist.csv") from None


def _split_year(title: str) -> tuple[str, int]:
    title = title.strip()
    name, _, suffix = title.rpartition(" (")
    if name and re.fullmatch(r"[0-9]{4}\)", suffix) and 1800 <= int(suffix[:4]) <= 3000:
        return name.strip(), int(suffix[:4])
    return title, 0


def alias_key(source: str) -> str:
    name, year = _split_year(source)
    return planes.key(name) + (f" ({year})" if year else "")


def parse_alias(target: str) -> dict:
    target = target.strip()
    prefix, sep, raw = target.partition(":")
    if sep and prefix.strip().lower() == "cartelera":
        digits = raw.lstrip("0")
        if not re.fullmatch("[0-9]{1,19}", digits) or int(digits) > sys.maxsize:
            raise ValueError("usa cartelera: seguido de un identificador numérico positivo")
        return {"cartelera_id": int(digits)}
    name, year = _split_year(target)
    if not planes.key(name):
        raise ValueError("falta el título de la equivalencia")
    return {"name": name, "year": year}


def _apply_aliases(films: list[dict], aliases: dict[str, str]) -> None:
    # Un título sin año solo es inequívoco si aparece una vez en la lista.
    keys = [planes.key(film["name"]) for film in films]
    counts = Counter(keys)
    for film, key in zip(films, keys):
        target = aliases.get(f"{key} ({film['year']})")
        if not target and counts[key] == 1:
            target = aliases.get(key)
        if not target:
            continue
        alt = parse_alias(target)
        if "cartelera_id" not in alt:
            alt["export_name"] = film["name"]
            alt["export_year"] = film["year"]
            alt["year"] = alt["year"] or film["year"]
        film.update(alt)


def parse_csv(data: bytes, aliases: dict[str, str]) -> list[dict]:
    if len(data) > MAX_CSV:
        raise ValueError("watchlist.csv dañado o superior a 12 MiB")
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        rows = (record for record in reader if record)
        header = next(rows)
    except (UnicodeError, StopIteration, csv.Error):
        raise ValueError("falta la cabecera de watchlist.csv") from None
    columns = {s.strip().lower(): i for i, s in enumerate(header)}
    if columns.keys() & {"review", "rating", "watched date"}:
        raise ValueError("elige watchlist.csv, no el diario ni las reseñas")
    if not {"name", "year"} <= columns.keys():
        raise ValueError("watchlist.csv necesita las columnas Name y Year")

    films = []
    row = 2
    try:
        for values in rows:
            if len(values) != len(header):
                raise csv.Error()
            title, raw = values[columns["name"]].strip(), values[columns["year"]].strip()
            if title:
                year = 0
                if raw:
                    if not re.fullmatch(r"\+?0*[0-9]{4}", raw) or not 1800 <= int(raw[-4:]) <= 3000:
                        raise ValueError(f"año no válido en fila {row}")
                    year = int(raw[-4:])
                films.append({"name": title, "year": year})
            row += 1
    except csv.Error:
        raise ValueError(f"fila {row} no válida en watchlist.csv") from None
    if aliases:
        _apply_aliases(films, aliases)
    return films


def load(cfg: dict) -> dict:
    source = latest(cfg.get("exportacion", ""))
    try:
        with source.open("rb") as file:
            modified = os.fstat(file.fileno()).st_mtime
            if source.suffix.lower() == ".zip":
                data = _read_zip(file)
            elif source.suffix.lower() == ".csv":
                data = file.read(MAX_CSV + 1)
            else:
                raise ValueError(
                    "indica el ZIP de Letterboxd, watchlist.csv o una carpeta de exportaciones"
                )
    except OSError:
        raise ValueError("no se pudo abrir la exportación") from None
    return {
        "updated": datetime.fromtimestamp(modified).astimezone(),
        "films": parse_csv(data, cfg.get("titulos_es", {})),
    }
