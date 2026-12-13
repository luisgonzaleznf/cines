import io
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cines import letterboxd, perfil, planes


class LetterboxdTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CINES_HOME=str(self.root / "profile")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.directory = self.root / "exports"
        self.directory.mkdir()

    def export(self, suffix, title):
        path = self.directory / f"letterboxd-{suffix}.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(
                "watchlist.csv",
                f'\ufeffDate,Name,Year,Letterboxd URI\n2026-01-03,"{title}",2026,https://boxd.it/demo\n',
            )
            archive.writestr("lists/watchlist.csv", "Name,Year\nNo incluir,2001\n")
            archive.writestr("../malicioso.txt", "never extract")
            archive.writestr("reviews.csv", "contenido privado")
        os.utime(path, (1234567890, 1234567890))
        return path

    def test_link_refresh_and_isolation(self):
        perfil.command(["letterboxd", "vincular", str(self.directory)])
        self.assertIn("Carpeta vinculada", self.out.getvalue())
        with self.assertRaises(perfil.NoExport):
            perfil.load(perfil.config())
        self.export("a", "Un día, en casa")
        self.assertEqual(
            perfil.load(perfil.config())["films"], [{"name": "Un día, en casa", "year": 2026}]
        )
        self.export("b", "The Odyssey")
        perfil.command(["letterboxd", "alias", "The Odyssey", "La odisea"])
        perfil.command(["letterboxd", "estado"])
        self.assertEqual(perfil.load(perfil.config())["films"][0]["name"], "La odisea")
        self.assertNotIn("The Odyssey", self.out.getvalue())
        self.assertEqual(len(list(self.directory.iterdir())), 2)
        self.assertFalse((self.root / "malicioso.txt").exists())
        (self.directory / "letterboxd-z.zip").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            perfil.load(perfil.config())
        perfil.command(["letterboxd", "desvincular"])
        self.assertFalse(perfil.config()["titulos_es"])
        self.assertFalse(perfil.config()["exportacion"])
        self.assertEqual(len(list(self.directory.iterdir())), 3)

    def test_reject_invalid_files(self):
        for data in (
            "",
            "Title,Year\na,2000",
            "Name,Year\na,xxx",
            "Name,Year\na",
            "Name,Year,Review\na,2000,secret",
        ):
            with self.assertRaises(ValueError):
                letterboxd.parse_csv(data.encode(), {})
        path = self.directory / "letterboxd-test.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("letterboxd-t/WATCHLIST.CSV", "Name,Year\nA,2023")
        cfg = {"exportacion": str(path)}
        self.assertEqual(perfil.load(cfg)["films"][0]["year"], 2023)
        with patch.object(letterboxd, "MAX_CSV", 5), self.assertRaises(ValueError):
            perfil.load(cfg)
        with zipfile.ZipFile(path, "a") as archive:
            archive.writestr("watchlist.csv", "Name,Year\nB,2024")
        with self.assertRaisesRegex(ValueError, "más de un"):
            perfil.load(cfg)

    def test_alias_validation(self):
        for target in [
            "",
            "!",
            "cartelera:",
            "cartelera:0",
            "Cartelera:-1",
            "cartelera:+2",
            "cartelera:1.2",
            "cartelera:a",
            "cartelera:" + "9" * 24,
        ]:
            with self.assertRaises(ValueError):
                letterboxd.parse_alias(target)
        with self.assertRaises(ValueError):
            letterboxd.parse_csv(b"Name,Year\nFoo,2022", {"foo": "cartelera:bad"})

    def test_watchlist_local_matches(self):
        data = """Name,Year
Cold Harbour,2025
The Return,1950
The Return,2023
Drácula 2000,2000
Drácula,2000
The Island,2004
Autumn,
Winter,
Home,2000
Home,2000
Blade Runner 2049,2017
青い空,2011
"""
        aliases = {
            "Cold Harbour (2025)": "Puerto frío (2026)",
            "The Return": "El regreso",
            "The Return (2023)": "La vuelta",
            "Drácula (2000)": "Conde",
            "Drácula 2000": "Vampiro",
            "The Island (2004)": "cartelera:1234",
            "Autumn": "Otoño (2012)",
            "Winter": "cartelera:2222",
        }
        films = letterboxd.parse_csv(
            data.encode(), {letterboxd.alias_key(k): v for k, v in aliases.items()}
        )
        self.assertEqual(len(films), 12)
        match = planes.match_listings({"films": films})
        for title, year, movie, expected in [
            ("Puerto frío", 2026, 1, True),
            ("Puerto frío", 2025, 1, False),
            ("Cold Harbour", 2025, 1, True),
            ("Cold Harbour", 2026, 1, False),
            ("The Return", 1950, 2, True),
            ("El regreso", 1950, 2, False),
            ("La vuelta", 2023, 3, True),
            ("La vuelta", 1950, 3, False),
            ("Conde", 2000, 4, True),
            ("Vampiro", 2000, 5, True),
            ("Isla", 0, 1234, True),
            ("The Island", 2004, 18, False),
            ("Otoño", 2012, 29, True),
            ("Invierno", 0, 2222, True),
            ("Home", 2000, 30, False),
            ("Blade Runner 2049", 2017, 31, True),
            ("青い空", 2011, 11, True),
        ]:
            with self.subTest(title=title, year=year):
                self.assertEqual(match({"title": title, "year": year, "film_id": movie}), expected)
