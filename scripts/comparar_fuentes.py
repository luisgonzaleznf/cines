"""Contrasta dos semanas de CSV autorizados con la referencia oficial. Sin consultas de red."""

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from cines.tiempos import parse_local, rfc3339

if __package__:
    from .auditar_muestra import DIGEST, sample
else:
    from auditar_muestra import DIGEST, sample

DAYS = 14
SOURCES = ("referencia", "base", "candidata")
SESSION = ("pelicula_id", "hora", "sala", "version")
OPERATIONS = ("coste_eur", "latencia_ms", "fuera_radio", "avisos_duplicados")
COLUMNS = ("id", "fecha", "estado", "corte", *SESSION, *OPERATIONS)
VALID = {"ok", "sin_pases", "sin_recinto"}
STATES = VALID | {"sin_publicar", "fallo", "cuota"}


@dataclass
class Observation:
    status: str
    cutoff: datetime
    metrics: dict
    shows: Counter = field(default_factory=Counter)


def _metrics(row):
    result = {}
    for name in OPERATIONS:
        value = row[name]
        if not value:
            result[name] = None
        elif name == "coste_eur" and re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,8})?", value):
            result[name] = Decimal(value)
        elif name != "coste_eur" and re.fullmatch(r"[0-9]{1,10}", value):
            result[name] = int(value)
        else:
            raise ValueError(f"{name} inválido")
    return result


def _session(row, zone):
    movie, hour = row["pelicula_id"], row["hora"]
    if not movie or len(movie) > 160 or len(hour) != 5:
        raise ValueError("el pase necesita un ID común y una hora local HH:MM")
    parse_local(row["fecha"], hour, zone)
    room, version = (
        unicodedata.normalize("NFC", " ".join(row[k].casefold().split())) for k in ("sala", "version")
    )
    return movie, hour, room, version


def read_csv(path, source, zones, days):
    data = {}
    with Path(path).open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        if sorted(reader.fieldnames or []) != sorted(COLUMNS):
            raise ValueError(f"{source} tiene una cabecera incompatible")
        for raw in reader:
            try:
                if None in raw or None in raw.values():
                    raise ValueError("número de celdas incorrecto")
                row = {k: v.strip() for k, v in raw.items()}
                venue, day, status = row["id"], row["fecha"], row["estado"]
                token = venue, day
                if venue not in zones or day not in days:
                    raise ValueError("recinto o fecha fuera de la muestra")
                if status == "pase":
                    if token not in data or data[token].status != "ok":
                        raise ValueError("pase sin una observación ok previa")
                    if any(row[k] for k in ("corte", *OPERATIONS)):
                        raise ValueError("el pase no debe repetir datos de la observación")
                    data[token].shows[_session(row, zones[venue])] += 1
                    continue
                if status not in STATES or (status == "sin_recinto" and source == "referencia"):
                    raise ValueError("estado no reconocido")
                if token in data or any(row[k] for k in SESSION):
                    raise ValueError("observación duplicada o con datos de pase")
                cutoff = rfc3339(row["corte"]).astimezone(UTC)
                local_day = cutoff.astimezone(zones[venue]).date()
                if (date.fromisoformat(day) - local_day).days not in (0, 1):
                    raise ValueError("el corte debe corresponder al día local o a su víspera")
                data[token] = Observation(status, cutoff, _metrics(row))
            except (ValueError, OverflowError) as exc:
                raise ValueError(
                    f"{source}, fila {reader.line_num}. {exc or 'Corte inválido'}"
                ) from None
    if any(v.status == "ok" and not v.shows for v in data.values()):
        raise ValueError(f"{source} contiene una observación ok sin pases. Declara sin_pases si procede")
    return data


def _score(total, returned, correct):
    return {
        "devueltos": returned,
        "correctos": correct,
        "no_confirmados": returned - correct,
        "omitidos": total - correct,
        "cobertura": correct / total if total else None,
        "precision": correct / returned if returned else None,
    }


def _compare(reference, base, candidate):
    truth = set(reference.shows)
    before, after = truth.intersection(base.shows), truth.intersection(candidate.shows)
    return {
        "oficiales": len(truth),
        "base": _score(len(truth), base.shows.total(), len(before)),
        "candidata": _score(len(truth), candidate.shows.total(), len(after)),
        "solapados_correctos": len(before & after),
        "solapados_totales": len(set(base.shows).intersection(candidate.shows)),
        "ganados": len(after - before),
        "perdidos": len(before - after),
        "recinto_ganado": base.status == "sin_recinto" and candidate.status != "sin_recinto",
        "recinto_perdido": base.status != "sin_recinto" and candidate.status == "sin_recinto",
    }


def _aggregate(comparisons):
    total = sum(v["oficiales"] for v in comparisons)
    result = {"observaciones_comparables": len(comparisons), "oficiales": total}
    for name in SOURCES[1:]:
        returned = sum(v[name]["devueltos"] for v in comparisons)
        correct = sum(v[name]["correctos"] for v in comparisons)
        result[name] = _score(total, returned, correct)
    for name in ("solapados_correctos", "solapados_totales", "ganados", "perdidos"):
        result[name] = sum(v[name] for v in comparisons)
    return result


def _operations(data):
    metrics = [v.metrics for v in data.values()]
    costs = [v["coste_eur"] for v in metrics if v["coste_eur"] is not None]
    latency = sorted(v["latencia_ms"] for v in metrics if v["latencia_ms"] is not None)
    return {
        "estados": dict(sorted(Counter(v.status for v in data.values()).items())),
        "duplicados": sum(v.shows.total() - len(v.shows) for v in data.values()),
        "fuera_radio": sum(v["fuera_radio"] or 0 for v in metrics),
        "avisos_duplicados": sum(v["avisos_duplicados"] or 0 for v in metrics),
        "coste_eur_observado": format(sum(costs), "f") if costs else None,
        "latencia_p95_ms": latency[(95 * len(latency) - 1) // 100] if latency else None,
        "sin_medicion": {k: sum(v[k] is None for v in metrics) for k in OPERATIONS},
    }


def compare(start, reference, base, candidate, *, now=None):
    """Los tres CSV deben describir exactamente el mismo corte por cine y día."""
    now = now or datetime.now(UTC)
    zones = {r["id"]: ZoneInfo(r["zona"]) for r in sample()}
    days = [(start + timedelta(days=i)).isoformat() for i in range(DAYS)]
    files = (reference, base, candidate)
    sources = {
        name: read_csv(path, name, zones, days) for name, path in zip(SOURCES, files, strict=True)
    }
    operations = {name: _operations(data) for name, data in sources.items()}
    incomplete = []
    comparisons = []
    daily = []
    venue_metrics = {}
    per_day = {day: [] for day in days}
    gained, lost = set(), set()
    for venue, zone in zones.items():
        subset = []
        observed_dates = set()
        for day in days:
            readings = {k: v.get((venue, day)) for k, v in sources.items()}
            status = {k: v.status if v else "sin_observar" for k, v in readings.items()}
            record = {
                "id": venue,
                "fecha": day,
                "estados": status,
                "duplicados": {k: v.shows.total() - len(v.shows) for k, v in readings.items() if v},
            }
            daily.append(record)
            if any(state not in VALID for state in status.values()):
                continue
            cutoffs = {v.cutoff for v in readings.values()}
            if len(cutoffs) != 1 or max(cutoffs) > now:
                record["incidencia"] = "cortes distintos o futuros"
                continue
            cutoff = cutoffs.pop()
            record["corte"] = cutoff.isoformat()
            observed_dates.add(cutoff.astimezone(zone).date())
            values = _compare(readings["referencia"], readings["base"], readings["candidata"])
            record["comparacion"] = values
            subset.append(values)
            comparisons.append(values)
            per_day[day].append(values)
            if values["recinto_ganado"]:
                gained.add(venue)
            if values["recinto_perdido"]:
                lost.add(venue)
        venue_metrics[venue] = _aggregate(subset)
        if len(observed_dates) != DAYS or (max(observed_dates) - min(observed_dates)).days != DAYS - 1:
            incomplete.append(venue)
    totals = _aggregate(comparisons)
    after = totals["candidata"]
    issues = []
    if incomplete:
        issues.append("serie_incompleta")
    if operations["referencia"]["duplicados"]:
        issues.append("referencia_duplicada")
    if any(any(operations[name]["sin_medicion"].values()) for name in SOURCES[1:]):
        issues.append("mediciones_incompletas")
    if not totals["oficiales"] or 100 * after["correctos"] < 95 * totals["oficiales"]:
        issues.append("cobertura_insuficiente")
    if not after["devueltos"] or 100 * after["correctos"] < 99 * after["devueltos"]:
        issues.append("precision_insuficiente")
    for metric in ("duplicados", "fuera_radio", "avisos_duplicados"):
        if operations["candidata"][metric]:
            issues.append(metric)
    if lost or totals["perdidos"]:
        issues.append("regresion")
    if not gained and not totals["ganados"]:
        issues.append("sin_mejora")
    return {
        "muestra_sha256": DIGEST,
        "desde": days[0],
        "hasta": days[-1],
        "observaciones_esperadas": len(zones) * len(days),
        "recintos_sin_serie_completa": incomplete,
        "estado": "no_apto" if issues else "revisar",
        "motivos": issues,
        "avisos": [
            "Revisar permisos, cuotas, coste y mantenimiento antes de activar el lote.",
            "Muestra dirigida. No acredita cobertura nacional.",
        ],
        "resumen": totals,
        "operacion": operations,
        "recintos_ganados": sorted(gained),
        "recintos_perdidos": sorted(lost),
        "por_recinto": venue_metrics,
        "por_dia": {day: _aggregate(rows) for day, rows in per_day.items()},
        "por_recinto_y_dia": daily,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desde", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD")
    for name in SOURCES:
        parser.add_argument("--" + name, required=True, type=Path, metavar="CSV")
    args = parser.parse_args()
    try:
        report = compare(args.desde, args.referencia, args.base, args.candidata)
    except (OSError, csv.Error, ValueError, OverflowError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    return int(bool(report["motivos"]))


if __name__ == "__main__":
    raise SystemExit(main())
