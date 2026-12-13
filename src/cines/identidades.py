"""Correcciones del directorio aplicadas solo a la ficha comprobada."""

import json
from functools import lru_cache
from importlib.resources import files

from . import cadenas
from .coincidencias import key


@lru_cache(maxsize=1)
def rules():
    data = files("cines").joinpath("datos/identidades.json").read_bytes()
    return {int(i): item for i, item in json.loads(data).items()}


def verified_address(row, rule):
    return cadenas._address(row.get("codigo_postal") or "", row.get("direccion") or "") == rule["huella"]


def matches(row, rule):
    return (
        key(row["nombre"]) == key(rule["nombre"])
        and key(row["localidad_nombre"]) == key(rule["localidad"])
        and verified_address(row, rule)
    )


def apply(rows, notices):
    """Una baja o un relevo no se deducen de la ausencia de horarios.

    La ficha del sucesor conserva sus propios ID, enlaces, distancia y pases.
    Nunca se transfieren las entradas o las horas del negocio anterior.
    """
    for row in rows:
        rule = rules().get(row["id"])
        if not rule or not matches(row, rule):
            yield cadenas.enriquecer(row)
            continue
        if rule.get("retirada") or rule.get("sucesor"):
            message = "Se han omitido fichas antiguas por cierre o cambio de operador confirmado."
            if message not in notices:
                notices.append(message)
            continue
        updated = cadenas.enriquecer(row)
        updated["nombre"] = rule["actual"]
        if "municipio" in rule:
            updated["localidad_nombre"] = rule["municipio"]
        if "url_cartelera" in rule:
            updated["url_cartelera"] = rule["url_cartelera"]
        yield updated


def alias(name, cinema):
    """Solo acepta el nombre anterior completo y en el recinto actual."""
    actual = rules().get(cinema["id"])
    if not actual or "actual" not in actual:
        return False
    if key(cinema["nombre"]) != key(actual["actual"]) or key(cinema["localidad_nombre"]) != key(
        actual.get("municipio", actual["localidad"])
    ):
        return False
    return any(
        name == key(rule["nombre"]) and rule.get("sucesor", ident) == cinema["id"]
        for ident, rule in rules().items()
    )
