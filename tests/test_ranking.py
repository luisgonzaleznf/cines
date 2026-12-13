"""Recomendaciones y comparaciones de sesiones, con y sin tiempos de viaje."""

import unittest
from datetime import UTC, datetime
from unittest.mock import Mock, patch

from cines.app import App
from cines.errors import UsageError
from cines.ranking import plan


class Ranking(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("cines.app.config", return_value={}))
        self.app = App(demo=True, now=datetime(2026, 12, 13, 16, tzinfo=UTC))

    def test_preference_before_limit(self):
        result = plan(self.app, {"formato_preferido": "VOSE,IMAX", "limite": 1})
        self.assertEqual(result["total_encontrado"], 4)
        self.assertIn("Mirador", result["recomendacion"])
        self.assertEqual(len(result["sesiones"]), 1)
        best = result["sesiones"][0]
        self.assertEqual(best["cine_id"], 2)
        self.assertTrue(best["cumple_preferencia"])
        self.assertIn("fin_estimado", best)
        for field in ("ida_min", "vuelta_min", "salir", "regreso_estimado", "trayecto_min"):
            self.assertNotIn(field, best)

    def test_preference_is_optional(self):
        result = plan(self.app, {"formato_preferido": "4DX,IMAX"})
        self.assertEqual(len(result["sesiones"]), 3)
        self.assertEqual(result["sesiones"][0]["cine_id"], 1)
        self.assertTrue(all(not s["cumple_preferencia"] for s in result["sesiones"]))
        self.assertIn("Ninguna sesión compatible", result["recomendacion"])
        self.assertEqual(plan(self.app, {"formato": "4DX,IMAX"})["sesiones"], [])

    def test_compare_explicit_zero(self):
        result = plan(
            self.app,
            {
                "cines": [2],
                "peliculas": [10, 11],
                "ida": 0,
                "vuelta": 12,
                "max_ida_min": 0,
                "max_vuelta_min": 12,
                "criterio": "regreso",
            },
            compare=True,
        )
        self.assertNotIn("recomendacion", result)
        self.assertEqual(result["total_encontrado"], 2)
        self.assertEqual([s["pelicula_id"] for s in result["sesiones"]], [10, 11])
        first, second = result["sesiones"]
        self.assertEqual(first["ida_min"], 0)
        self.assertEqual(first["salir"], first["inicio"])
        self.assertEqual(
            second["diferencia_con_primera"],
            {
                "km": 0,
                "inicio_min": 35,
                "fin_min": 19,
                "regreso_min": 19,
                "trayecto_min": 0,
            },
        )

    def test_compare_unknown_trip(self):
        result = plan(self.app, {"peliculas": [10], "criterio": "inicio"}, compare=True)
        self.assertEqual(result["total_encontrado"], 3)
        self.assertEqual(len(result["sesiones"]), 3)
        self.assertEqual(
            result["sesiones"][1]["diferencia_con_primera"],
            {
                "km": 1.6,
                "inicio_min": 135,
                "fin_min": 135,
            },
        )

    def test_partial_trip(self):
        result = plan(self.app, {"ida": 10})
        self.assertTrue(any("Sin tiempo de vuelta" in m for m in result["avisos"]))
        for row in result["sesiones"]:
            self.assertIn("salir", row)
            self.assertNotIn("regreso_estimado", row)
        result = plan(self.app, {"vuelta": 15, "criterio": "regreso"})
        self.assertTrue(any("Sin tiempo de ida" in m for m in result["avisos"]))
        for row in result["sesiones"]:
            self.assertNotIn("salir", row)
            self.assertIn("regreso_estimado", row)
            self.assertNotIn("trayecto_min", row)

    def test_rank_trips_and_time_offsets(self):
        def session(film_id, out, back, hour, arrival=""):
            row = {
                "pelicula_id": film_id,
                "pelicula": "Órbita",
                "cine": "Alameda",
                "km": 1.5,
                "ida_min": out,
                "vuelta_min": back,
                "inicio": f"2026-03-28T{hour}:00:00+01:00",
            }
            if arrival:
                row["regreso_estimado"] = f"2026-03-29T{arrival}"
            return row

        rows = [
            session(1, 11, 1, 19),
            session(2, 1, 16, 20),
            session(3, 10, 15, 21, "01:55:00+01:00"),
            session(4, 2, 8, 22, "03:05:00+02:00"),
        ]
        app = Mock(spec=App)
        app.find.side_effect = lambda *a, **kw: {"avisos": ["Cobertura parcial"], "sesiones": rows}
        query = {"modo": "pie", "max_ida_min": 10, "max_vuelta_min": 15}
        result = plan(app, dict(query, criterio="trayecto", limite=1))
        self.assertEqual(result["total_encontrado"], 2)
        self.assertEqual([s["pelicula_id"] for s in result["sesiones"]], [4])
        self.assertIn("Cobertura parcial", result["avisos"])
        result = plan(app, dict(query, criterio="regreso"), compare=True)
        first, second = result["sesiones"]
        self.assertEqual(first["pelicula_id"], 3)
        self.assertEqual(
            second["diferencia_con_primera"],
            {
                "km": 0,
                "inicio_min": 60,
                "regreso_min": 10,
                "trayecto_min": -15,
            },
        )
        del rows[2]["regreso_estimado"]
        result = plan(app, dict(query, criterio="regreso"), compare=True)
        first, second = result["sesiones"]
        self.assertEqual(first["pelicula_id"], 4)
        self.assertNotIn("regreso_min", second["diferencia_con_primera"])

    def test_validation(self):
        for q in (
            {"limite": 0},
            {"limite": 101},
            {"max_vuelta_min": 1},
            {"max_ida_min": 0},
            {"vuelta": 10, "max_vuelta_min": -1},
            {"criterio": "precio"},
            {"criterio": "trayecto", "ida": 10},
            {"criterio": "regreso"},
            {"formato_preferido": "8D"},
            {"peliculas": [-1]},
            {"cines": [1, 0]},
            {"cines": list(range(1, 102))},
            {"modo": "pie", "ida": 0},
        ):
            with self.subTest(q=q), self.assertRaises(UsageError):
                plan(self.app, q)

    def test_empty(self):
        result = plan(self.app, {"vuelta": 20, "max_vuelta_min": 19})
        self.assertEqual(result["sesiones"], [])
        self.assertEqual(result["total_encontrado"], 0)
        self.assertNotIn("recomendacion", result)
