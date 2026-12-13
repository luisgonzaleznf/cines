"""Consultas de catálogo sin llamadas a proveedores ni acceso al perfil del usuario."""

import json
import os
import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from cines import cartelera, catalogo
from cines.app import App
from cines.errors import UpstreamError, UsageError

TITLE = "La última órbita"
NOW = datetime(2026, 3, 29, 7, tzinfo=UTC)  # 09:00 tras el cambio de hora en Madrid.


class Catalog(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("cines.app.config", return_value={}))
        self.app = App(demo=True, now=NOW)

    def test_movie_and_disambiguation(self):
        query = {"pelicula": "The Last Orbit", "anio": 2026}
        movie = catalogo.movie(self.app, query)
        self.assertEqual(movie["duracion_min"], 108)
        self.assertEqual(movie["titulo"], TITLE)
        for q in (
            dict(query, anio=2021),
            dict(query, pelicula_id=11),
            dict(query, anio=1799),
            {"pelicula": "  "},
            {"pelicula": "á" * 257},
        ):
            with self.subTest(q=q), self.assertRaises(UsageError):
                catalogo.movie(self.app, q)

    def test_cinema_lookup(self):
        result = catalogo.cinema(self.app, {"cine_id": 2})
        self.assertEqual(result["sesiones_publicadas"], 2)
        self.assertEqual(result["versiones_publicadas"], ["Doblada · 4DX", "VOSE · IMAX"])
        self.assertEqual(result["fecha"], "2026-03-30")
        self.assertNotIn("salas", result)
        result = catalogo.cinema(self.app, {"cine": "alameda"})
        self.assertEqual([c["nombre"] for c in result["cines"]], ["Cine Alameda"])
        self.assertEqual(catalogo.cinema(self.app, {"cine_id": 249})["cines"], [])
        for q in ({}, {"cine_id": -1}, {"cine_id": 1, "cine": "!!"}):
            with self.subTest(q=q), self.assertRaises(UsageError):
                catalogo.cinema(self.app, q)

    def test_cinema_unknown_schedule_vs_no_sessions(self):
        source = Mock(wraps=cartelera.Demo())
        app = App(demo=True, now=NOW, source=source)
        self.assertEqual(len(catalogo.cinema(app, {"cine": "a"})["cines"]), 2)
        source.listings.assert_not_called()
        source.listings.return_value = []
        self.assertEqual(catalogo.cinema(app, {"cine_id": 1})["sesiones_publicadas"], 0)
        source.listings.side_effect = UpstreamError("caída")
        result = catalogo.cinema(app, {"cine_id": 1})
        self.assertNotIn("sesiones_publicadas", result)
        self.assertIn("No se pudo confirmar la programación de ese día.", result["avisos"])

    def test_demo_releases(self):
        result = catalogo.releases(self.app, {"fecha": "mañana", "dias": 2, "solo_proximos": True})
        self.assertEqual(result["peliculas"][0]["sesiones"], 6)
        for q in ({"dias": 15}, {"dias": 0}, {"limite": 101}, {"fecha": "2026-03-28"}):
            with self.subTest(q=q), self.assertRaises(UsageError):
                catalogo.releases(self.app, q)

    def test_release_window(self):
        source = Mock(wraps=cartelera.Demo())
        app = App(demo=True, now=NOW, source=source)
        row = dict(
            film_id=10,
            cinema_id=1,
            title="Estreno",
            date="2026-03-29",
            hour="12:00",
            release="2026-04-04",
        )
        source.releases.return_value = [
            row,
            row,
            dict(row, hour="08:30"),
            dict(row, cinema_id=2),
            dict(row, hour="01:30", date="2026-03-30"),
            dict(row, date="2026-03-31"),
            dict(row, film_id=11, release="2026-03-24"),
        ]
        q = {"fecha": "hoy", "dias": 2, "radio": 1}
        result = catalogo.releases(app, dict(q, solo_proximos=True))
        source.releases.assert_called_once_with("Madrid", "2026-03-29", "2026-03-30")
        self.assertEqual(result["total_encontrado"], 1)
        self.assertEqual(
            result["peliculas"],
            [
                {
                    "pelicula_id": 10,
                    "titulo": "Estreno",
                    "fecha_estreno": "2026-04-04",
                    "estado": "proximo",
                    "primera_sesion": "2026-03-29T12:00:00+02:00",
                    "sesiones": 2,
                    "cines": [1],
                }
            ],
        )
        result = catalogo.releases(app, dict(q, limite=1))
        self.assertEqual(result["total_encontrado"], 2)
        self.assertEqual(len(result["peliculas"]), 1)

    def test_prices(self):
        for q in ({"fecha": "2026-02-29"}, {"cine": "!!"}, {"cines": [1, -2]}):
            with self.subTest(q=q), self.assertRaises(UsageError):
                catalogo.prices(self.app, q)
        self.assertEqual(catalogo.prices(self.app, {})["fecha"], "2026-03-29")
        query = {"fecha": "2027-01-03", "cine": "MIRADÓR", "cines": [2]}
        result = catalogo.prices(self.app, query)
        self.assertEqual(result["fecha"], query["fecha"])
        self.assertEqual(result["moneda"], "EUR")
        self.assertEqual([r["cine_id"] for r in result["precios"]], [2])
        self.assertIn("ficticia", result["precios"][0]["condiciones"])
        self.assertEqual(catalogo.prices(self.app, dict(query, cines=[1]))["precios"], [])

    def test_ticket_filters(self):
        for filters, status in (
            ({}, "varias_sesiones"),
            ({"hora": "20:30", "cine_id": 2}, "sin_enlace"),
            ({"cine_id": 2, "pelicula_id": 11}, "sin_sesiones"),
        ):
            result = catalogo.ticket(self.app, dict(filters, pelicula=TITLE))
            self.assertEqual(result["estado"], status)
        for q in ({"hora": "99:00"}, {"hora": "9:04"}, {"cine": "!"}, {"pelicula_id": -1}):
            with self.subTest(q=q), self.assertRaises(UsageError):
                catalogo.ticket(self.app, dict(q, pelicula=TITLE))

    def test_ticket_link_only_for_a_single_valid_session(self):
        valid = "https://www.carteleracines.es/tickets/click/h/x/s/mcp/l/madrid/"
        rows = [
            {"pelicula_id": 1, "cine_id": 1, "entrada": valid},
            {"pelicula_id": 1, "cine_id": 2, "entrada": "https://example.org/"},
        ]
        app = Mock(spec=App)
        app.find.return_value = {"fuente": "Prueba", "sesiones": rows}
        for cid, expected in enumerate(("varias_sesiones", "disponible", "sin_enlace", "sin_sesiones")):
            with self.subTest(cid=cid):
                result = catalogo.ticket(app, {"pelicula": TITLE, "cine_id": cid})
                self.assertEqual(result["estado"], expected)
                self.assertEqual(result.get("entrada"), valid if cid == 1 else None)
                self.assertTrue(all("entrada" not in s for s in result["sesiones"]))
        app.find.return_value["sesiones"] = rows * 6
        result = catalogo.ticket(app, {"pelicula": TITLE})
        self.assertEqual(result["total_encontrado"], 12)
        self.assertEqual(len(result["sesiones"]), 10)
        self.assertNotIn("entrada", result)


class Watchlist(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"CINES_HOME": str(self.home)}))
        self.config = self.home / "config.json"
        self.csv = self.home / "watchlist.csv"

    def test_page_and_privacy(self):
        self.config.write_text(
            json.dumps(
                {
                    "exportacion": str(self.csv),
                    "titulos_es": {"orbita": "Título traducido"},
                }
            ),
            encoding="utf-8",
        )
        self.csv.write_text(
            "Name,Year,Letterboxd URI\nÓrbita,2023,privado\nOtra,2020,privado\nMi órbita,,privado\n",
            encoding="utf-8",
        )
        q = {"titulo": "ORBITA", "limite": 1}
        first = catalogo.watchlist(q)
        self.assertEqual(
            first,
            {
                "inicio": 0,
                "limite": 1,
                "total": 2,
                "hay_mas": True,
                "peliculas": [{"titulo": "Órbita", "anio": 2023}],
            },
        )
        self.assertNotIn("privado", json.dumps(first))
        self.assertNotIn(str(self.csv), json.dumps(first))
        page = catalogo.watchlist(dict(q, inicio=1))
        self.assertFalse(page["hay_mas"])
        self.assertEqual(page["peliculas"], [{"titulo": "Mi órbita"}])
        self.assertEqual(
            catalogo.watchlist({"titulo": "inexistente"}),
            {
                "inicio": 0,
                "limite": 20,
                "total": 0,
                "hay_mas": False,
                "peliculas": [],
            },
        )
        for q in ({"limite": 0}, {"limite": -1}, {"limite": 101}, {"inicio": -1}, {"titulo": "!!"}):
            with self.subTest(q=q), self.assertRaises(UsageError):
                catalogo.watchlist(q)

    def test_safe_errors(self):
        def check(message):
            with self.assertRaisesRegex(RuntimeError, message) as caught:
                catalogo.watchlist({})
            self.assertNotIn(str(self.home), str(caught.exception))
            self.assertNotIn("Secreto", str(caught.exception))

        check("no hay una exportación")
        self.config.write_text(json.dumps({"exportacion": str(self.home)}), encoding="utf-8")
        check("aún no contiene")
        self.csv.write_text("Name,Year\nSecreto,error\n", encoding="utf-8")
        check("no se pudo leer la exportación")
        self.config.write_text("{", encoding="utf-8")
        check("no se pudo leer el perfil")
