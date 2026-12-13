"""Orígenes públicos, casos de la auditoría y homónimos de distintas provincias."""

import csv
import unittest
from importlib.resources import files
from math import pi
from pathlib import Path
from unittest.mock import patch

from cines.errors import UsageError
from cines.geografia import distance, resolve


class Geography(unittest.TestCase):
    def test_all_official_names_with_province(self):
        path = files("cines").joinpath("datos", "municipios.csv")
        with path.open(encoding="utf-8") as stream:
            self.assertIn("CC-BY 4.0", next(stream))
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 8132)
        self.assertEqual(len({r["ine"] for r in rows}), 8132)
        self.assertEqual({r["ine"][:2] for r in rows}, {f"{i:02}" for i in range(1, 53)})
        for row in rows:
            name = f"{row['nombre']}, {row['provincia']}"
            result = resolve(name)
            self.assertEqual(result["ine"], row["ine"], name)
            self.assertTrue(27 <= result["lat"] <= 44 and -19 <= result["lng"] <= 5, name)

    def test_audit_cyl(self):
        path = Path(__file__).resolve().parents[1] / "docs/auditoria-castilla-leon.csv"
        with path.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 25)
        for row in rows:
            with self.subTest(municipio=row["municipio"]):
                town = resolve(row["municipio"])
                self.assertEqual(town["provincia"], row["provincia"])
                # Cada punto de la auditoría procede de fichas de cines, no del IGN.
                km = distance(
                    town["lat"], town["lng"], float(row["lat_consulta"]), float(row["lon_consulta"])
                )
                self.assertLess(km, float(row["radio_km"]))

    def test_national_sample_origins(self):
        path = Path(__file__).resolve().parents[1] / "docs/muestra-nacional.csv"
        with path.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 40)
        for row in rows:
            with self.subTest(recinto=row["recinto"]):
                origin = resolve(row["municipio"])
                zone = "Atlantic/Canary" if origin["ine"][:2] in {"35", "38"} else "Europe/Madrid"
                self.assertEqual(zone, row["zona"])
                self.assertEqual(origin["lat"] < 31, zone == "Atlantic/Canary")

    def test_offline_bejar(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError):
            town = resolve("   BEJAR  ")
            self.assertEqual(
                town,
                {
                    "nombre": "Béjar",
                    "provincia": "Salamanca",
                    "ine": "37046",
                    "lat": 40.387797,
                    "lng": -5.772811,
                },
            )
            town["nombre"] = "Modificado"
            self.assertEqual(resolve("Be\u0301jar, Salamanca")["nombre"], "Béjar")
            self.assertIsNone(resolve("Béjar, Zamora"))

    def test_ambiguity_and_word_boundaries(self):
        with self.assertRaises(UsageError) as error:
            resolve("Aguilar")
        self.assertIn("Aguilar de Campoo, Palencia", str(error.exception))
        self.assertIn("Aguilar de Campos, Valladolid", str(error.exception))
        self.assertNotIn("Águilas", str(error.exception))
        self.assertEqual(resolve("Aguilar, Palencia")["ine"], "34004")
        self.assertEqual(resolve("AGUILAS")["ine"], "30003")
        for value in (
            "Aguila",
            "Aguilar de Campo",
            "Aguilar de Cam",
            "Béja",
            "ZZZ",
            "",
            "?",
            "Tenerife",
        ):
            self.assertIsNone(resolve(value), value)
        with self.assertRaisesRegex(UsageError, "Cáceres.*Madrid"):
            resolve("Arroyomolinos")
        self.assertEqual(resolve("Arroyomolinos, Caceres")["ine"], "10023")
        self.assertEqual(resolve("Arroyomolinos, Madrid")["ine"], "28015")

    def test_coofficial_and_common_names(self):
        for ine, forms in {
            "01059": ("Vitoria-Gasteiz", "Gasteiz, Araba", "Vitoria, Alava"),
            "03014": ("Alacant", "Alicante", "Alicante/Alacant"),
            "03065": ("Elx, Alicante", "Elche, Alacant"),
            "07026": ("Eivissa", "Ibiza, Baleares"),
            "07032": ("Maó", "Mahón, Illes Balears"),
            "12040": ("Castelló de la Plana", "Castellón de la Plana"),
            "15030": ("A Coruña", "Coruña", "La Coruna", "Coruña, A"),
            "20069": ("Donostia", "San Sebastián", "Donostia, Guipúzcoa", "San Sebastian, Gipuzkoa"),
            "31201": ("Pamplona", "Iruña", "Pamplona/Iruña", "Iruña, Nafarroa"),
            "33024": ("Xixón", "Gijon", "Gijón/Xixón"),
            "46250": ("València", "Valencia"),
            "48020": ("Bilbao, Vizcaya", "Bilbo, Bizkaia"),
        }.items():
            for value in forms:
                self.assertEqual(resolve(value)["ine"], ine, value)

    def test_articles_and_commas(self):
        for value in (
            "El Barco de Ávila",
            "Barco de Ávila",
            "Barco de Avila, El",
            "Barco de Ávila, Ávila",
        ):
            self.assertEqual(resolve(value)["ine"], "05021")
        self.assertEqual(resolve("L’Hospitalet de Llobregat")["ine"], "08101")
        self.assertEqual(resolve("Hospitalet de Llobregat, Barcelona")["ine"], "08101")
        self.assertEqual(resolve("Saus, Camallera i Llampaies, Girona")["ine"], "17187")
        self.assertEqual(resolve("Granada")["ine"], "18087")
        self.assertEqual(resolve("La Granada")["ine"], "08094")
        self.assertEqual(resolve("Granada, Barcelona")["ine"], "08094")

    def test_islands_and_distance(self):
        for name, ine in (
            ("Las Palmas de Gran Canaria", "35016"),
            ("Santa Cruz de Tenerife", "38038"),
            ("La Laguna, Tenerife", "38023"),
            ("Las Palmas", "35016"),
        ):
            town = resolve(name)
            self.assertEqual(town["ine"], ine)
            self.assertLess(town["lat"], 31)
        self.assertEqual(distance(40, -5, 40, -5), 0)
        self.assertAlmostEqual(distance(0, 0, 0, 180), pi * 6371.0088)
        self.assertAlmostEqual(distance(0, 179.5, 0, -179.5), 111.195, places=3)
        self.assertAlmostEqual(distance(40, -5, 42, -4), distance(42, -4, 40, -5))
