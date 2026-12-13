"""Contraste reproducible de la muestra de Castilla y León. Sin red por defecto."""

import argparse
import csv
import json
import math
import os
import subprocess
import tempfile
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from cines import geografia
from cines.candidatos import parse_jcyl
from cines.coincidencias import key

DOCS = Path(__file__).resolve().parents[1] / "docs"
BEJAR = {
    "municipio": "Béjar",
    "lat_consulta": "40.3849157",
    "lon_consulta": "-5.75652",
    "del_mismo_municipio": "0",
    "radio_km": "10",
    "estado": "control",
}


def _rows(name):
    with (DOCS / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def check_snapshot(jcyl=None):
    points = _rows("auditoria-castilla-leon.csv")
    sites = _rows("revision-cyl.csv")
    groups = defaultdict(list)
    for site in sites:
        groups[site["municipio"]].append(site)
    if (
        len(points) != 25
        or len(groups) != 25
        or len(sites) != 35
        or len({site["id_jcyl"] for site in sites}) != 35
        or len({p["provincia"] for p in points}) != 9
        or sum(int(p["del_mismo_municipio"]) > 0 for p in points) != 19
        or sum(p["estado"] == "revisar" for p in points) != 6
        or BEJAR["municipio"] in groups
    ):
        raise ValueError("Muestra histórica incompleta")
    for p in points:
        rows = groups[p["municipio"]]
        lat, lon = float(p["lat_consulta"]), float(p["lon_consulta"])
        if (
            len(rows) != int(p["fichas_jcyl"])
            or {r["id_jcyl"] for r in rows} != set(p["ids_jcyl"].split("|"))
            or round(sum(float(r["lat"]) for r in rows) / len(rows), 6) != lat
            or round(sum(float(r["lng"]) for r in rows) / len(rows), 6) != lon
            or any(math.hypot(float(r["lat"]) - lat, float(r["lng"]) - lon) * 112 >= 10 for r in rows)
            or any(r["provincia"] != p["provincia"] for r in rows)
        ):
            raise ValueError(f"Punto de consulta incompatible para {p['municipio']}")
    delta = None
    if jcyl:
        with open(jcyl, "rb") as file:
            stamp, current = parse_jcyl(file.read((4 << 20) + 1))
        before = {r["id_jcyl"]: r for r in sites}
        after = {r["id"].removeprefix("jcyl-"): r for r in current}
        delta = {
            "corte": stamp,
            "nuevas": sorted(after.keys() - before.keys()),
            "ausentes": sorted(before.keys() - after.keys()),
            "cambios": sorted(
                i
                for i in before.keys() & after.keys()
                if any(
                    str(after[i][field]) != before[i][field]
                    for field in ("municipio", "provincia", "nombre", "lat", "lng")
                )
            ),
        }
    return points, groups, delta


def check_archived(points, groups, folder):
    """Comprobar el origen de cada recuento sin volver a consultar el servicio."""
    queries = 0
    for p in points:
        city = p["municipio"]
        for by_name in (False, True) if p["estado"] == "revisar" else (False,):
            filename = ("por_nombre_" if by_name else "") + city + ".json"
            response = json.loads((Path(folder) / filename).read_text(encoding="utf-8"))
            q, rows = response["query"], response["data"]
            if not response["ok"] or q["radio_km"] != 10 or q["limit"] != 50 or len(rows) >= 50:
                raise ValueError(f"Consulta no comparable en {city}")
            if by_name:
                towns = "|".join(sorted({r["localidad_nombre"] for r in rows})) or "sin resultados"
                if q["localidad"] != city or towns != p["localidades_al_repetir_por_nombre"]:
                    raise ValueError(f"Consulta por nombre incompatible en {city}")
            else:
                ids = [str(r["id"]) for r in rows if r["localidad_nombre"] == city]
                if (
                    q["lat"] != float(p["lat_consulta"])
                    or q["lng"] != float(p["lon_consulta"])
                    or len(rows) != int(p["resultados_por_coordenadas"])
                    or len(ids) != int(p["del_mismo_municipio"])
                    or any(
                        s["referencia_proveedor"] not in ids
                        for s in groups[city]
                        if s["referencia_proveedor"]
                    )
                ):
                    raise ValueError(f"Consulta por coordenadas incompatible en {city}")
            queries += 1
    return queries


def _query(exe, env, point, by_name):
    origin = (
        [point["municipio"]]
        if by_name
        else ["--coords", f"{point['lat_consulta']},{point['lon_consulta']}"]
    )
    cmd = [exe, "cinemas", *origin, "--radius", point["radio_km"]]
    result = subprocess.run(cmd, env=env, capture_output=True, timeout=45, check=True)
    data = json.loads(result.stdout)
    if not isinstance(data["cines"], list):
        raise ValueError("Respuesta sin lista de cines")
    return data


def _measure(point, sites, result, by_name):
    city = point["municipio"]
    radius = float(point["radio_km"])
    rows = result["cines"]
    local = [r for r in rows if key(r["localidad_nombre"]) == key(city)]
    ids = [str(r["id"]) for r in local]
    # Una localidad vecina es válida dentro del radio. Distinguir los destinos
    # históricamente erróneos incluso si la API da una distancia local ficticia.
    wrong = set(point.get("localidades_al_repetir_por_nombre", "").split("|")) - {
        "sin resultados",
        "no ensayado",
        "",
    }
    invalid = [r for r in rows if not 0 <= r["distancia_km"] <= radius or r["localidad_nombre"] in wrong]
    origin = geografia.resolve(city)
    suspicious = 0
    for row in rows:
        try:
            town = geografia.resolve(row["localidad_nombre"])
        except ValueError:
            town = None
        if origin and town:
            center_gap = geografia.distance(origin["lat"], origin["lng"], town["lat"], town["lng"])
            # Centros municipales distantes justifican revisión, sin convertir
            # su separación en una distancia exacta a la puerta del recinto.
            suspicious += center_gap > radius + 20
    return {
        "municipio": city,
        "consulta": "nombre" if by_name else "coordenadas",
        "antes_locales": None if by_name else int(point["del_mismo_municipio"]),
        "ahora_locales": len(local),
        "otros_municipios": len(rows) - len(local),
        "errores_geograficos": len(invalid),
        "centros_distantes": suspicious,
        "limite": len(rows) >= 50,
        "duplicados": len(ids) - len(set(ids)),
        "parcial": any("Cobertura parcial" in msg for msg in result.get("avisos", [])),
        "por_ficha": {
            s["id_jcyl"]: (s["referencia_proveedor"] in ids if s["referencia_proveedor"] else None)
            for s in sites
        },
    }


def audit(jcyl=None, exe=None, resume=None, archive=None):
    points, groups, delta = check_snapshot(jcyl)
    report = {
        "referencia": points[0]["fecha"],
        "provincias": 9,
        "fichas": 35,
        "municipios": 25,
        "con_presencia": 19,
        "control_adicional": "Béjar",
        "cambios_jcyl": delta,
        "revision": {
            p["municipio"]: groups[p["municipio"]][0]["estado"]
            for p in points
            if p["estado"] == "revisar"
        },
    }
    if archive:
        report["consultas_historicas_comprobadas"] = check_archived(points, groups, archive)
    if not exe:
        return report
    report["fecha"] = datetime.now(UTC).isoformat()
    checks = report["consultas"] = []
    previous = {}
    if resume:
        old = json.loads(Path(resume).read_text(encoding="utf-8"))
        if (
            old.get("referencia") != report["referencia"]
            or old.get("fecha", "")[:10] != report["fecha"][:10]
        ):
            raise ValueError("Solo se pueden reanudar consultas del mismo día y muestra.")
        report["inicio"] = old.get("inicio", old["fecha"])
        previous = {
            (row["municipio"], row["consulta"]): row for row in old["consultas"] if "error" not in row
        }
    with tempfile.TemporaryDirectory() as home:
        env = {k: v for k, v in os.environ.items() if not k.startswith("CINES_")}
        env["CINES_HOME"] = home
        for p in [*points, BEJAR]:
            for by_name in [False, True] if p["estado"] in {"revisar", "control"} else [False]:
                tag = (p["municipio"], "nombre" if by_name else "coordenadas")
                if tag in previous:
                    checks.append(previous[tag])
                    continue
                if checks:
                    time.sleep(4.5)
                try:
                    result = _query(exe, env, p, by_name)
                    checks.append(_measure(p, groups[p["municipio"]], result, by_name))
                except (ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
                    detail = {
                        "municipio": p["municipio"],
                        "consulta": tag[1],
                        "error": type(error).__name__,
                    }
                    if isinstance(error, subprocess.CalledProcessError):
                        detail["salida"] = error.returncode
                        if error.returncode in (2, 5, 7):
                            detail["diagnostico"] = json.loads(error.stderr)["error"]["message"]
                    checks.append(detail)
                    # Un fallo de cuota o de esquema no cuenta como cero cines.
                    report["interrumpida"] = True
                    return report
    report["con_presencia_ahora"] = sum(
        row["consulta"] == "coordenadas" and row["municipio"] != "Béjar" and row["ahora_locales"] > 0
        for row in checks
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jcyl", metavar="CSV", help="comparar otro corte del registro")
    parser.add_argument(
        "--en-vivo", metavar="CINES", help="ejecutable de CINES para 33 consultas públicas"
    )
    parser.add_argument(
        "--reanudar", metavar="JSON", help="aprovechar solo resultados completos del mismo día"
    )
    parser.add_argument(
        "--historico", metavar="CARPETA", help="validar respuestas originales conservadas del proveedor"
    )
    args = parser.parse_args()
    report = audit(args.jcyl, args.en_vivo, args.reanudar, args.historico)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report.get("interrumpida"):
        raise SystemExit(1)
