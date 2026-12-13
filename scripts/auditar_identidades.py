"""Señala posibles cambios de operador sin alterar el catálogo ni publicar un informe."""

import argparse
import json
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from cines import cartelera, geografia, identidades, registro
from cines.coincidencias import key
from cines.errors import UsageError
from cines.tiempos import day


def compare(rows, listings):
    """Una sesión nueva o una coincidencia de dirección son indicios, nunca una baja."""
    rules = identidades.rules()
    active = {r["cinema_id"] for r in listings}
    inactive = {v["id"] for v in registro.venues()[1].values() if v.get("estado") == "cerrado"}
    addresses, names = defaultdict(set), defaultdict(set)
    flags = []
    for row in rows:
        ident = row["id"]
        rule = rules.get(ident)
        if rule and not identidades.matches(row, rule):
            flags.append({"cine_id": ident, "motivo": "ha cambiado la ficha contrastada"})
        elif ident in inactive or (rule and ("retirada" in rule or "sucesor" in rule)):
            if ident in active:
                flags.append({"cine_id": ident, "motivo": "ficha retirada con pases publicados"})
            continue
        place = key(row["localidad_nombre"])
        if address := key(row.get("direccion", "")):
            addresses[place, row.get("codigo_postal"), address].add(ident)
        names[place, key(row["nombre"])].add(ident)
    for reason, groups in [("misma dirección", addresses), ("mismo nombre y localidad", names)]:
        for ids in groups.values():
            if len(ids) > 1:
                flags.append({"cine_ids": sorted(ids), "motivo": reason})
    return flags


def audit(city, date, client):
    town = geografia.resolve(city)
    if not town:
        raise UsageError("Indica un municipio reconocido de España.")
    canary = town["ine"][:2] in {"35", "38"}
    zone = ZoneInfo("Atlantic/Canary" if canary else "Europe/Madrid")
    when = day(date, zone, datetime.now(zone))
    rows = client.nearby({"coords": f"{town['lat']},{town['lng']}", "radio": 10})
    raw_name = key(town["nombre"])
    cities = {r["localidad_nombre"] for r in rows if key(r["localidad_nombre"]) == raw_name}
    # Si el proveedor usa otro nombre, verificar el ID contra los de la zona
    # sigue siendo imprescindible. Ningún título recibido se guarda.
    query = next(iter(sorted(cities)), town["nombre"])
    shows = client.listings(query, when)
    return {
        "municipio": town["nombre"],
        "fecha": when,
        "fichas_cercanas": len(rows),
        "revisar": compare(rows, shows),
        "alcance": "Proximidad de 10 km. Los pases solo se comprueban para el municipio solicitado.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ciudad", required=True, help="Municipio de España")
    parser.add_argument("--fecha", default="hoy", help="hoy, mañana o YYYY-MM-DD")
    args = parser.parse_args()
    try:
        result = audit(args.ciudad, args.fecha, cartelera.Client())
    except (ValueError, RuntimeError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
