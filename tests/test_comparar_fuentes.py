"""Contraste offline con recintos de control y pases íntegramente ficticios."""

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from scripts import comparar_fuentes as compare

START = date(2026, 1, 1)
NOW = datetime(2026, 2, 1, tzinfo=UTC)


def observation(venue, day, status):
    return {
        "id": venue,
        "fecha": day,
        "estado": status,
        "corte": day + "T09:00:00Z",
        "coste_eur": "0.01",
        "latencia_ms": "150",
        "fuera_radio": "0",
        "avisos_duplicados": "0",
    }


def slot(venue, day, movie):
    return {
        "id": venue,
        "fecha": day,
        "estado": "pase",
        "pelicula_id": movie,
        "hora": "20:30",
        "sala": "1",
        "version": "VOSE",
    }


def series(venues, count):
    for venue in venues:
        for i in range(count):
            day = (START + timedelta(days=i)).isoformat()
            yield observation(venue, day, "ok")
            yield slot(venue, day, "ficcion-a")
            yield slot(venue, day, "ficcion-b")


class CompareTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.paths = [root / (key + ".csv") for key in compare.SOURCES]
        self.enterContext(
            patch.object(
                compare,
                "sample",
                return_value=[
                    {"id": "01", "zona": "Europe/Madrid"},
                    {"id": "06", "zona": "Atlantic/Canary"},
                ],
            )
        )
        self.rows = list(series(["01", "06"], 14))
        self.base = self.rows[:2] + self.rows[3:]

    def measure(self, *, rows=None, base=None, candidate=None, now=NOW):
        for path, observations in zip(
            self.paths,
            (
                self.rows if rows is None else rows,
                self.base if base is None else base,
                self.rows if candidate is None else candidate,
            ),
            strict=True,
        ):
            with path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=compare.COLUMNS)
                writer.writeheader()
                writer.writerows(observations)
        return compare.compare(START, *self.paths, now=now)

    def test_complete_comparison_is_only_for_review(self):
        report = self.measure()
        self.assertEqual(report["estado"], "revisar")
        self.assertEqual(report["motivos"], [])
        self.assertEqual(report["resumen"]["ganados"], 1)
        self.assertEqual(report["resumen"]["solapados_correctos"], 55)
        self.assertEqual(report["resumen"]["candidata"]["precision"], 1)
        self.assertEqual(len(report["por_recinto_y_dia"]), 28)
        self.assertEqual(report["por_recinto"]["06"]["oficiales"], 28)
        op = report["operacion"]["candidata"]
        self.assertEqual(op["coste_eur_observado"], "0.28")
        self.assertEqual(op["latencia_p95_ms"], 150)
        self.assertNotIn("ficcion", json.dumps(report))

    def test_incomplete_or_unaligned_data(self):
        for change in (
            None,
            {"estado": "sin_publicar"},
            {"estado": "cuota"},
            {"estado": "fallo"},
            {"corte": "2026-01-01T10:00:00Z"},
        ):
            edited = self.rows[3:] if change is None else [self.rows[0] | change, *self.rows[3:]]
            if change and "corte" in change:
                edited = [self.rows[0] | change, *self.rows[1:]]
            with self.subTest(change=change):
                report = self.measure(candidate=edited)
                self.assertIn("serie_incompleta", report["motivos"])
                self.assertEqual(report["recintos_sin_serie_completa"], ["01"])
                self.assertEqual(report["resumen"]["oficiales"], 54)
        self.assertIn("serie_incompleta", self.measure(now=datetime(2026, 1, 13, tzinfo=UTC))["motivos"])

    def test_repeated_cutoff_is_not_two_days(self):
        modified = self.rows.copy()
        modified[3] = modified[3] | {"corte": self.rows[0]["corte"]}
        report = self.measure(rows=modified, base=modified, candidate=modified)
        self.assertIn("serie_incompleta", report["motivos"])

    def test_silent_days_and_verified_venue_gain(self):
        ref = [self.rows[0] | {"estado": "sin_pases"}, *self.rows[3:]]
        base = [self.rows[0] | {"estado": "sin_recinto"}, *self.rows[3:]]
        report = self.measure(rows=ref, base=base, candidate=ref)
        self.assertEqual(report["motivos"], [])
        self.assertEqual(report["recintos_ganados"], ["01"])
        self.assertIsNone(report["por_recinto_y_dia"][0]["comparacion"]["base"]["precision"])
        lost = self.measure(rows=ref, base=ref, candidate=base)
        self.assertIn("regresion", lost["motivos"])

    def test_no_gain_regression_and_false_positives(self):
        self.assertIn("sin_mejora", self.measure(base=self.rows)["motivos"])
        for attr in (
            {"version": "Doblada"},
            {"sala": "2"},
            {"hora": "20:31"},
            {"pelicula_id": "ficcion-c"},
        ):
            candidate = self.rows.copy()
            candidate[1] = candidate[1] | attr
            with self.subTest(change=attr):
                report = self.measure(candidate=candidate)
                self.assertIn("regresion", report["motivos"])
                self.assertIn("precision_insuficiente", report["motivos"])
                self.assertEqual(report["resumen"]["perdidos"], 1)

    def test_duplicate_rows_and_operational_failures(self):
        extra = [*self.rows, self.rows[1] | {"version": " vose "}]
        report = self.measure(candidate=extra)
        self.assertIn("duplicados", report["motivos"])
        self.assertEqual(report["resumen"]["candidata"]["correctos"], 56)
        self.assertEqual(report["resumen"]["candidata"]["devueltos"], 57)
        self.assertIn("referencia_duplicada", self.measure(rows=extra)["motivos"])
        for field in ("avisos_duplicados", "fuera_radio"):
            report = self.measure(candidate=[self.rows[0] | {field: "1"}, *self.rows[1:]])
            self.assertIn(field, report["motivos"])
        report = self.measure(candidate=[self.rows[0] | {"coste_eur": ""}, *self.rows[1:]])
        self.assertIn("mediciones_incompletas", report["motivos"])

    def test_thresholds_are_inclusive_without_rounding(self):
        day = START.isoformat()
        header = [r | {"estado": "sin_pases"} for r in self.rows if r["estado"] == "ok"]
        ref = [self.rows[0], *header[1:]] + [slot("01", day, str(i)) for i in range(100)]
        for returned, extra, issue in (
            (95, 0, None),
            (94, 0, "cobertura_insuficiente"),
            (99, 1, None),
            (98, 1, "precision_insuficiente"),
        ):
            candidate = ref[: len(header) + returned] + [slot("01", day, "extra")] * extra
            with self.subTest(returned=returned):
                reports = self.measure(rows=ref, base=header, candidate=candidate)
                self.assertEqual(reports["motivos"], [issue] if issue else [])

    def test_empty_series_does_not_pass(self):
        report = self.measure(rows=[], base=[], candidate=[])
        self.assertEqual(report["estado"], "no_apto")
        self.assertIsNone(report["resumen"]["candidata"]["cobertura"])

    def test_invalid_csv(self):
        for bad in (
            {"id": "99"},
            {"fecha": "2025-01-01"},
            {"corte": "12:30"},
            {"latencia_ms": "nan"},
            {"coste_eur": "-2"},
            {"avisos_duplicados": "1.0"},
            {"estado": "sin_pases"},
        ):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                self.measure(candidate=[self.rows[0] | bad, *self.rows[1:]])
        with self.assertRaises(ValueError):
            self.measure(candidate=self.rows + [self.rows[0]])
        with self.assertRaises(ValueError):
            self.measure(candidate=[self.rows[0], self.rows[1] | {"hora": "24:22"}])

    def test_cli_json_and_status(self):
        self.measure()
        args = ["comparar_fuentes.py", "--desde", START.isoformat()]
        for role, path in zip(compare.SOURCES, self.paths, strict=True):
            args.extend(["--" + role, str(path)])
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(compare.main(), 0)
            self.assertEqual(json.loads(out.getvalue())["estado"], "revisar")
            self.measure(candidate=[])
            self.assertEqual(compare.main(), 1)
            self.paths[0].write_text("otra,cabecera\n", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(compare.main(), 2)
                self.assertIn("error", json.loads(err.getvalue()))


class NationalSampleTest(unittest.TestCase):
    def test_fixed_sample_and_full_window(self):
        rows = list(series([r["id"] for r in compare.sample()], 14))
        with tempfile.TemporaryDirectory() as home:
            paths = []
            for name in compare.SOURCES:
                path = Path(home) / (name + ".csv")
                with path.open("w", encoding="utf-8", newline="") as file:
                    writer = csv.DictWriter(file, fieldnames=compare.COLUMNS)
                    writer.writeheader()
                    writer.writerows(rows[:2] + rows[3:] if name == "base" else rows)
                paths.append(path)
            report = compare.compare(START, *paths, now=NOW)
            self.assertEqual(report["estado"], "revisar")
            self.assertEqual(report["observaciones_esperadas"], 560)
            self.assertEqual(len(report["por_recinto_y_dia"]), 560)
            self.assertEqual(len(report["por_dia"]), 14)
            self.assertTrue(
                all(r["observaciones_comparables"] == 40 for r in report["por_dia"].values())
            )
