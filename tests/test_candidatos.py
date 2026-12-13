import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from cines import candidatos
from cines.errors import SchemaError, UpstreamError, UsageError
from scripts.auditar_recintos import audit


def fixture(missing=False, rename=False):
    data = io.StringIO()
    out = csv.writer(data, delimiter=";")
    out.writerow(["Fichero actualizado a fecha: 2026-12-13 02:51:53"])
    header = [""] * 21
    header[0], header[6], header[14] = "Nombre del Organismo", "Localidad", "Posicion"
    header[16:19] = ["Directorio Superior", "Identificador Directorio Superior", "Identificador"]
    out.writerow(header)
    for i, province in enumerate(sorted(candidatos._PROVINCES), 1):
        parent = [""] * 21
        parent[0], parent[16], parent[18] = province, "Cines y salas de audiovisuales", str(i)
        out.writerow(parent)
        item = [""] * 21
        item[0], item[6], item[14] = f"Cine {i}", province, "41.5#-4#100"
        item[2] = "PERSONAL"
        item[12] = "dato@privado.invalid"
        item[16:19] = [province, str(i), str(100 + i)]
        out.writerow(item)
        if province == "Ávila" and not missing:
            item[0], item[6], item[18] = "Nuevo" if rename else "Lago", "Barco de Ávila (El)", "999"
            out.writerow(item)
    return data.getvalue().encode("latin-1")


class CandidatesTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CINES_HOME=str(self.home)))
        self.clock = self.enterContext(patch.object(candidatos, "time", return_value=1800000000))
        self.download = self.enterContext(
            patch.object(candidatos, "_download", return_value=(fixture(), "etag", None))
        )

    def cmd(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            candidatos.command(["catalogo", *args])
        return json.loads(out.getvalue())

    def test_snapshot(self):
        result = audit()
        self.assertEqual((result["fichas"], result["municipios"], result["con_presencia"]), (35, 25, 19))
        self.assertEqual(result["revision"]["Zaratán"], "cerrado")
        self.assertEqual(result["revision"]["Baltanás"], "sin_confirmar")
        self.assertEqual(list(result["revision"].values()).count("ocasional"), 4)

    def test_import_offline_privacy(self):
        csv_path = self.home / "fixture.csv"
        csv_path.write_bytes(fixture())
        out = self.cmd("actualizar", "--csv", str(csv_path))
        self.assertEqual(out["total"], 10)
        self.assertIn("El Barco de Ávila", str(out))
        self.assertTrue(all(i["estado"] == "sin_confirmar" for i in out["propuestas"]))
        self.assertFalse(out["actualizacion_semanal"])
        db = self.home / "candidatos.sqlite3"
        if os.name == "posix":
            self.assertEqual(db.stat().st_mode & 0o777, 0o600)
        for text in [b"PERSONAL", b"dato@privado"]:
            self.assertNotIn(text, db.read_bytes())
        self.download.assert_not_called()

    def test_weekly_opt_in_and_concurrency(self):
        self.assertIsNone(candidatos.refresh_if_due())
        self.assertFalse(list(self.home.iterdir()))
        self.cmd("activar")
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: candidatos.refresh_if_due(), range(8)))
        self.download.assert_called_once()
        self.clock.return_value += 604799
        candidatos.refresh_if_due()
        self.download.assert_called_once()
        self.clock.return_value += 1
        self.download.return_value = None
        candidatos.refresh_if_due()
        self.assertEqual(self.download.call_args.args[0]["etag"], "etag")
        self.assertEqual(self.download.call_count, 2)
        self.assertEqual(self.cmd("desactivar")["total"], 10)
        self.clock.return_value += 604800
        candidatos.refresh_if_due()
        self.assertEqual(self.download.call_count, 2)

    def test_failed_or_outdated_import(self):
        self.cmd("activar")
        initial = self.cmd("actualizar")
        self.clock.return_value += 604800
        self.download.side_effect = HTTPError(
            candidatos.JUNTA, 429, "", {"Retry-After": "7200"}, io.BytesIO()
        )
        self.addCleanup(self.download.side_effect.close)
        self.assertIsNotNone(candidatos.refresh_if_due())
        self.clock.return_value += 7199
        with self.assertRaises(UpstreamError):
            candidatos.update()
        self.assertEqual(self.download.call_count, 2)
        self.clock.return_value += 1
        self.download.side_effect = None
        self.download.return_value = (fixture()[:-50], None, None)
        with self.assertRaises(SchemaError):
            candidatos.update()
        self.assertEqual(self.cmd("listar")["propuestas"], initial["propuestas"])
        csv_path = self.home / "old.csv"
        csv_path.write_bytes(fixture().replace(b"2026-", b"2020-"))
        with self.assertRaises(SchemaError):
            candidatos.update(str(csv_path))
        self.assertEqual(self.cmd("listar")["propuestas"], initial["propuestas"])

    def test_review_and_changes(self):
        self.cmd("actualizar")
        self.cmd("revisar", "jcyl-999", "ocasional", "https://municipio.es/cine")
        reviewed = self.cmd("actualizar")["propuestas"][-1]
        self.assertEqual(reviewed["estado"], "ocasional")
        self.assertFalse(reviewed["requiere_revision"])
        self.clock.return_value += 30 * 86400
        self.assertTrue(self.cmd("listar")["propuestas"][-1]["requiere_revision"])
        self.download.return_value = (fixture(missing=True), None, None)
        last = self.cmd("actualizar")["propuestas"][-1]
        self.assertFalse(last["en_corte"])
        self.assertEqual(last["estado"], "ocasional")
        self.download.return_value = (fixture(rename=True), None, None)
        last = self.cmd("actualizar")["propuestas"][-1]
        self.assertTrue(last["en_corte"])
        self.assertEqual(last["estado"], "sin_confirmar")
        self.assertIsNone(last["evidencia"])

    def test_interrupted_write_rolls_back(self):
        before = self.cmd("actualizar")

        def partial_write(db, rows):
            db.execute("UPDATE propuestas SET vigente=0")
            raise ValueError("escritura interrumpida")

        with patch.object(candidatos, "_apply", partial_write), self.assertRaises(ValueError):
            candidatos.update()
        self.assertEqual(self.cmd("listar"), before)

    def test_second_check_preserves_lock_against_external_writer(self):
        code = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], timeout=0.1)
try:
    db.execute("BEGIN IMMEDIATE")
except sqlite3.OperationalError as exc:
    if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
        raise
    print("locked")
else:
    print("open")
finally:
    db.close()
"""

        def check():
            return subprocess.check_output(
                [sys.executable, "-c", code, str(candidatos._path())], timeout=10
            ).strip()

        with candidatos._transaction():
            self.assertIsNotNone(candidatos.refresh_if_due())
            self.assertEqual(check(), b"locked")
        self.assertEqual(check(), b"open")

    def test_hardlinked_db_refused(self):
        target = self.home / "target"
        target.write_bytes(b"datos ajenos")
        db = self.home / "candidatos.sqlite3"
        db.hardlink_to(target)
        self.assertIsNotNone(candidatos.refresh_if_due())
        self.assertEqual(target.read_bytes(), b"datos ajenos")
        self.download.assert_not_called()

    def test_symlink_refused(self):
        target = self.home / "target"
        target.write_text("datos ajenos")
        db = self.home / "candidatos.sqlite3"
        try:
            db.symlink_to(target)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows requiere privilegios para crear enlaces simbólicos")
            raise
        self.assertIsNotNone(candidatos.refresh_if_due())
        self.assertEqual(target.read_text(), "datos ajenos")
        self.download.assert_not_called()

    def test_incompatible_schema(self):
        import sqlite3

        db = self.home / "candidatos.sqlite3"
        test = sqlite3.connect(db)
        try:
            test.execute("PRAGMA user_version=99")
        finally:
            test.close()
        with self.assertRaises(RuntimeError):
            self.cmd("actualizar")
        self.download.assert_not_called()

    def test_propose_no_fetch(self):
        web = "https://cine.example/cartelera"
        self.cmd("proponer", "Mi Cine", "Telde", web)
        out = self.cmd("proponer", "Mi Cine", "Telde", web)
        self.assertEqual(out["total"], 1)
        self.assertEqual(out["propuestas"][0]["estado"], "sin_confirmar")
        for value in [
            "javascript:x",
            "https://usuario:clave@cine.com/",
            "file:///data",
            "https://cine.example/x?token=privado",
            "https://127.0.0.1/",
        ]:
            with self.assertRaises(UsageError):
                self.cmd("proponer", "Mi Cine", "Telde", value)
        self.download.assert_not_called()
        self.assertFalse((self.home / "recintos.sqlite3").exists())


class AuditTests(unittest.TestCase):
    def test_published_reports_match_samples(self):
        from scripts.auditar_muestra import aggregate, sample
        from scripts.auditar_recintos import DOCS, check_snapshot

        regional = json.loads((DOCS / "medicion-cyl-20261213.json").read_text(encoding="utf-8"))
        points, groups, _ = check_snapshot()
        coords = {
            r["municipio"]: r
            for r in regional["consultas"]
            if r["consulta"] == "coordenadas" and r["municipio"] != "Béjar"
        }
        self.assertEqual(len(regional["consultas"]), 33)
        self.assertEqual(set(coords), set(groups))
        for point in points:
            row = coords[point["municipio"]]
            self.assertEqual(row["antes_locales"], int(point["del_mismo_municipio"]))
            self.assertEqual(set(row["por_ficha"]), set(point["ids_jcyl"].split("|")))
        self.assertEqual(
            sum(row["ahora_locales"] > 0 for row in coords.values()), regional["con_presencia_ahora"]
        )

        path = DOCS / "medicion-nacional-20261215.json"
        national = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(aggregate([path])["resumen"], national["resumen"])
        self.assertEqual(
            [(row["id"], row["estrato"]) for row in national["resultados"]],
            [(row["id"], row["estrato"]) for row in sample()],
        )
        self.assertEqual({row["fecha"] for row in national["resultados"]}, {"2026-12-15"})

    def test_control_neighbor_not_far_false_match(self):
        from scripts.auditar_recintos import _measure

        row = {
            "municipio": "Zaratán",
            "radio_km": 10,
            "del_mismo_municipio": 0,
            "localidades_al_repetir_por_nombre": "Caspe|Zaragoza",
        }
        result = {
            "cines": [
                {"id": 1, "localidad_nombre": "Valladolid", "distancia_km": 5},
                {"id": 2, "localidad_nombre": "Zaragoza", "distancia_km": 5},
            ]
        }
        measured = _measure(row, [], result, True)
        self.assertEqual(measured["otros_municipios"], 2)
        self.assertEqual(measured["ahora_locales"], 0)
        self.assertEqual(measured["errores_geograficos"], 1)
        self.assertEqual(measured["centros_distantes"], 1)

    def test_national_sample_and_shared_capture(self):
        from unittest.mock import Mock

        from cines import recintos
        from scripts.auditar_muestra import Baseline, measure, sample

        rows = sample()
        self.assertEqual(len(rows), 40)
        self.assertEqual(sum(r["zona"] == "Atlantic/Canary" for r in rows), 2)
        site = next(r for r in rows if r["municipio"] == "València")
        fake = Mock()
        fake.nearby.return_value = [
            {
                "nombre": "Cines Babel",
                "distancia_km": 3,
                "localidad_nombre": "Valencia",
                "id": 123,
                "direccion": "Calle A",
            },
            {
                "nombre": "Cines Babel",
                "distancia_km": 4,
                "localidad_nombre": "Madrid",
                "id": 456,
                "direccion": "Calle B",
            },
        ]
        slot = {"title": "Ficticia", "cinema_id": 123, "date": "2026-12-15", "hour": "18:00"}
        fake.listings.return_value = [slot, dict(slot, cinema_id=456)]
        baseline = Baseline(fake)
        with (
            tempfile.TemporaryDirectory() as home,
            patch.dict(os.environ, CINES_HOME=home),
            patch("scripts.auditar_muestra.time.sleep"),
        ):
            result = measure(site, baseline, recintos.Combined(baseline), "2026-12-15")
        self.assertEqual(result["coincidencias"], 1)
        self.assertEqual(result["sedes_cines"], 1)
        self.assertEqual(result["sedes_base"], 1)
        fake.nearby.assert_called_once()
        fake.listings.assert_called_once()
        self.assertEqual(fake.listings.return_value[0], slot)

    def test_aggregate_rejects_repeated_day(self):
        from scripts.auditar_muestra import DIGEST, aggregate

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "one.json"
            path.write_text(
                json.dumps(
                    {
                        "muestra": DIGEST,
                        "resultados": [{"id": "05", "fecha": "2026-12-19", "error": "Red"}],
                    }
                )
            )
            self.assertEqual(aggregate([path])["resumen"]["errores"], 1)
            with self.assertRaises(ValueError):
                aggregate([path, path])
