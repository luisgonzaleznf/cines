"""Muestra fija de 40 recintos. Los datos de contraste son agregados por sede y día."""

import argparse
import csv
import hashlib
import json
import os
import tempfile
import time
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from cines import cartelera, geografia, precios, programacion, recintos
from cines.coincidencias import key
from cines.plazo import budget

SAMPLE = Path(__file__).resolve().parents[1] / "docs" / "muestra-nacional.csv"
DIGEST = "16ba50d14d6b5ece54c5da8a8528dd88c650e37b7ecf0fdefe03084b64deeedf"
STRATA = ("cadena", "independiente", "pequeno", "municipal")


def sample():
    raw = SAMPLE.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Muestra diferente. Revisa la selección antes de comparar.")
    rows = list(csv.DictReader(raw.decode().splitlines()))
    if Counter(row["estrato"] for row in rows) != {name: 10 for name in STRATA}:
        raise ValueError("Muestra nacional incompleta.")
    for row in rows:
        if not geografia.resolve(row["municipio"]):
            raise ValueError(f"No se puede localizar el municipio {row['municipio']}.")
        ZoneInfo(row["zona"])
    return rows


class Baseline:
    """Una captura por consulta para que los dos lados usen la misma respuesta."""

    def __init__(self, client):
        self.client = client
        self.cache = {}
        self.last = None
        self.failed = False
        self.retries = 0

    def _once(self, token, fetch):
        if token not in self.cache:
            if self.failed:
                raise RuntimeError("Se interrumpió el acceso al proveedor.")
            if self.last is not None:
                time.sleep(max(0, 4.5 - (time.monotonic() - self.last)))
            try:
                try:
                    self.cache[token] = fetch()
                except RuntimeError as err:
                    # Reintentar una vez solo los cortes de transporte. Nunca una
                    # cuota, un error de HTTP o un cambio de esquema.
                    if str(err) not in {
                        "CarteleraCines.es no respondió a tiempo",
                        "error de conexión con CarteleraCines.es",
                    }:
                        raise
                    self.retries += 1
                    time.sleep(8)
                    self.cache[token] = fetch()
            except (OSError, RuntimeError):
                self.failed = True
                raise
            self.last = time.monotonic()
        # La combinación puede completar filas. Mantener intacta la referencia.
        return [r.copy() for r in self.cache[token]]

    def nearby(self, q):
        return self._once(("cines", q["coords"], q["radio"]), lambda: self.client.nearby(q))

    def listings(self, city, day, film="", releases=False):
        return self._once(("pases", city, day), lambda: self.client.listings(city, day))


def _matches(site, rows):
    names = {key(v) for v in [site["recinto"], *site["alias"].split("|")] if v}
    home = geografia.resolve(site["municipio"])
    choices = []
    for row in rows:
        if key(row["nombre"]) not in names or not 0 <= row["distancia_km"] <= 10:
            continue
        try:
            town = geografia.resolve(row["localidad_nombre"])
        except ValueError:
            continue
        if town and town["ine"] == home["ine"]:
            choices.append(row)
    return choices


def _sessions(source, cinemas, day):
    if len(cinemas) != 1:
        return None, []
    cinema = cinemas[0]
    rows = recintos.scoped(source, cinemas).listings(cinema["localidad_nombre"], day)
    slots = Counter(
        (key(row["title"]), row["hour"][:5], key(row.get("version", "")), str(row.get("room") or ""))
        for row in rows
        if row["cinema_id"] == cinema["id"] and row["date"] == day
    )
    return slots, list(getattr(rows, "notices", ()))


def measure(site, baseline, combined, day, only_sites=False):
    town = geografia.resolve(site["municipio"])
    query = {"coords": f"{town['lat']},{town['lng']}", "radio": 10}
    raw = baseline.nearby(query)
    current = combined.nearby(query)
    before = _matches(site, raw)
    after = _matches(site, current)
    result = {
        "id": site["id"],
        "fecha": day,
        "estrato": site["estrato"],
        "sedes_base": len(before),
        "sedes_cines": len(after),
        "truncado": len(raw) >= 50,
        "fuera_radio": sum(not 0 <= c["distancia_km"] <= 10 for c in current),
    }
    if only_sites:
        return result
    old, _ = _sessions(baseline, before, day)
    new, notes = _sessions(combined, after, day)
    if len(after) == 1:
        price = precios.compare(after, day)[0]
        result["tarifa_orientativa"] = "euros_no_festivo" in price
        local = recintos.site_of(after[0])
        try:
            facility = programacion.facilities(local) if local else None
            result["instalaciones"] = bool(facility)
        except (OSError, RuntimeError):
            result["instalaciones"] = None
    if (
        new is not None
        and not new
        and any("no disponible" in m.lower() or "todavía no publica" in m for m in notes)
    ):
        new = None
    result.update(
        pases_base=sum(old.values()) if old is not None else None,
        pases_cines=sum(new.values()) if new is not None else None,
        coincidencias=sum((old & new).values()) if old is not None and new is not None else None,
        posibles_duplicados=sum(new.values()) - len(new) if new is not None else None,
        avisos=notes,
    )
    return result


def audit(rows, day=None, only_sites=False):
    now = datetime.now(UTC)
    results = []
    report = {"muestra": DIGEST, "consulta": now.isoformat(), "resultados": results}
    baseline = Baseline(cartelera.Client())
    combined = recintos.Combined(baseline)
    with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"CINES_HOME": home}):
        for site in rows:
            start = time.monotonic()
            target = day or (now.astimezone(ZoneInfo(site["zona"])).date() + timedelta(days=1))
            try:
                with budget(70):
                    record = measure(site, baseline, combined, target.isoformat(), only_sites)
            except (OSError, RuntimeError, ValueError) as exc:
                record = {
                    "id": site["id"],
                    "estrato": site["estrato"],
                    "fecha": target.isoformat(),
                    "error": type(exc).__name__,
                }
                if baseline.failed:
                    record["diagnostico"] = str(exc)
            record["segundos"] = round(time.monotonic() - start, 3)
            results.append(record)
            if baseline.failed:
                report["interrumpida"] = True
                break
    report["reintentos"] = baseline.retries
    report["consultas_proveedor_completadas"] = len(baseline.cache)
    report["resumen"] = summarize(results)
    return report


def summarize(rows):
    complete = [r for r in rows if "error" not in r]
    return {
        "mediciones": len(complete),
        "errores": len(rows) - len(complete),
        "localizadas_base": sum(r["sedes_base"] == 1 for r in complete),
        "localizadas_cines": sum(r["sedes_cines"] == 1 for r in complete),
        "ganadas": sum(r["sedes_base"] == 0 and r["sedes_cines"] == 1 for r in complete),
        "perdidas": sum(r["sedes_base"] == 1 and r["sedes_cines"] != 1 for r in complete),
        "fuera_radio": sum(r["fuera_radio"] for r in complete),
        "posibles_duplicados": sum(r.get("posibles_duplicados") or 0 for r in complete),
        "ambiguas": sum(r["sedes_cines"] > 1 for r in complete),
        "truncadas": sum(r["truncado"] for r in complete),
        "tarifas_orientativas": sum(bool(r.get("tarifa_orientativa")) for r in complete),
        "instalaciones": sum(bool(r.get("instalaciones")) for r in complete),
        "dias_con_comparacion_de_pases": sum(r.get("coincidencias") is not None for r in complete),
        "pases_base": sum(r.get("pases_base") or 0 for r in complete),
        "pases_cines": sum(r.get("pases_cines") or 0 for r in complete),
        "coincidencias": sum(r.get("coincidencias") or 0 for r in complete),
    }


def aggregate(paths):
    rows, seen = [], set()
    for path in paths:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
        if report["muestra"] != DIGEST:
            raise ValueError("Huella de muestra incompatible.")
        for row in report["resultados"]:
            token = row["id"], row["fecha"]
            if token in seen:
                raise ValueError("Hay mediciones repetidas de una misma sede y fecha.")
            seen.add(token)
            rows.append(row)
    return {
        "muestra": DIGEST,
        "dias": len({r["fecha"] for r in rows}),
        "resumen": summarize(rows),
        "por_estrato": {
            name: summarize([r for r in rows if r.get("estrato") == name]) for name in STRATA
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--en-vivo", action="store_true", help="comparar el proveedor público y CINES")
    mode.add_argument(
        "--resumir", nargs="+", metavar="JSON", help="agrupar observaciones diarias existentes"
    )
    parser.add_argument(
        "--fecha", type=date.fromisoformat, help="fecha local seguida, por defecto mañana"
    )
    parser.add_argument("--solo-recintos", action="store_true", help="omitir consultas de sesiones")
    parser.add_argument("--desde", type=int, choices=range(1, 41), metavar="N", default=1)
    parser.add_argument("--limite", type=int, choices=range(1, 41), metavar="N", default=40)
    args = parser.parse_args()
    rows = sample()
    if args.en_vivo:
        report = audit(
            rows[args.desde - 1 : args.desde - 1 + args.limite], args.fecha, args.solo_recintos
        )
    elif args.resumir:
        report = aggregate(args.resumir)
    else:
        report = {
            "muestra": DIGEST,
            "recintos": len(rows),
            "estratos": Counter(r["estrato"] for r in rows),
            "zonas": Counter(r["zona"] for r in rows),
            "evidencias": Counter(r["evidencia"] for r in rows),
        }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report.get("interrumpida"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
