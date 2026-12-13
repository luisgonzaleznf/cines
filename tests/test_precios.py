import io
import unittest
from email.message import Message
from unittest.mock import patch

from cines import precios
from cines.cartelera import Demo

TABLE = """<h5>Precios para no socios</h5><table><tbody>
<tr><td></td><td>NOMBRE</td><td>VALIDEZ</td><td>TAQUILLA</td><td>PILLALAS.COM</td></tr>
<tr><td><br></td><td>Laboral<br></td><td>Martes y Jueves. No festivos<br></td><td>6.25 €</td><td>4.00 €</td></tr>
<tr><td></td><td>Fin de semana y festivos<br></td><td>Viernes, Sábado, Domingo y festivos</td><td>11.30 €</td><td>9.20 €</td></tr>
<tr><td></td><td>Día del espectador</td><td>Lunes y Miércoles no festivos</td><td>4.80 €</td><td>4.60 €</td></tr>
<tr><td><span class="badge">Grupo</span></td><td>Otra</td><td>Siempre</td><td>1.00 €</td><td>2.00 €</td></tr>
</tbody></table>"""

LIST = """<h2 class="title">Precio ordinario</h2><dl>
<div><dt>Lunes</dt><dd>6,10€</dd></div>
<div><dt>Martes a viernes</dt><dd>7,30€<span>*</span></dd><dd>4,00€ con carné</dd></div>
<div><dt>Sábados, domingos y festivos</dt><dd>12,10€<span>*</span></dd></div>
<div><dt>Matinales</dt><dd>3,10€</dd><dd>excepto los lunes</dd></div>
</dl>"""


def cinema(cid, city="Madrid"):
    return {"id": cid, "nombre": "Cine", "localidad_nombre": city, "distancia_km": 0.8}


class PricesTest(unittest.TestCase):
    def test_weekday_and_holiday(self):
        for day, expected in enumerate([4.8, 6.25, 4.8, 6.25, 11.3, 11.3, 11.3]):
            self.assertEqual(precios._renoir(TABLE, day)[:2], (expected, 11.3))
        for day, expected in enumerate([6.1, 7.3, 7.3, 7.3, 7.3, 12.1, 12.1]):
            self.assertEqual(precios._verdi(LIST, day)[:2], (expected, 12.1))

    @patch("cines.precios.fetch_page")
    def test_unexpected_terms(self, fetch):
        for before, after in (
            ("no socios", "socios"),
            ("TAQUILLA", "WEB"),
            ("6.25 €", "6.25 USD"),
            ("11.30 €", "desde 11.30 €"),
            ("No festivos", "Solo socios"),
            ("</table>", ""),
            ("<table>", "<h5>Socios</h5><table>"),
        ):
            fetch.return_value = TABLE.replace(before, after)
            self.assertIsNone(precios._fetch(precios._RENOIR_MADRID, 1), before)
        for before, after in (
            ("Precio ordinario", "Infantil"),
            ("7,30€", "0,00€"),
            ("Martes a viernes", "Martes a jueves"),
            ("excepto los lunes", "todos los días"),
        ):
            fetch.return_value = LIST.replace(before, after)
            self.assertIsNone(precios._fetch(precios._VERDI_MADRID, 4), before)

    @patch("cines.precios.fetch_page")
    def test_coverage_and_ordering(self, fetch):
        fetch.side_effect = lambda url, **kwargs: LIST if url == precios._VERDI_MADRID else TABLE
        rows = [
            cinema(16988767, "Barcelona"),
            cinema(999),
            cinema(16988770),
            cinema(16988769),
            cinema(16988767),
            cinema(16988768),
            cinema(16750119, "Barcelona"),
        ]
        result = precios.compare(rows, "2026-12-15")
        self.assertCountEqual(
            [c.args[0] for c in fetch.call_args_list],
            [
                precios._VERDI_MADRID,
                precios._RENOIR_MADRID,
                precios._RENOIR_BARCELONA,
            ],
        )
        self.assertEqual(
            [p["cine_id"] for p in result],
            [
                16988769,
                16988767,
                16988768,
                16750119,
                16988770,
                16988767,
                999,
            ],
        )
        self.assertEqual(result[3]["fuente"], precios._RENOIR_BARCELONA)
        self.assertEqual(result[4]["euros_no_festivo"], 7.3)
        self.assertNotIn("euros_no_festivo", result[5])
        self.assertNotIn("fuente", result[6])

    @patch("cines.salas.open_request", side_effect=AssertionError)
    def test_demo(self, request):
        result = precios.compare(Demo().nearby({}), "2026-12-15", demo=True)
        self.assertEqual([row["euros_no_festivo"] for row in result], [7.5, 8])
        self.assertEqual([row["euros_festivo"] for row in result], [8.5, 9])
        self.assertIn("ficticia", result[0]["condiciones"])

    @patch("cines.salas.open_request")
    def test_failure_cached_per_request(self, request):
        for status in (200, 302, 503):
            stream = io.BytesIO(TABLE.encode() + b"x" * (512 << 10))
            stream.status = status
            stream.headers = Message()
            stream.headers["Content-Type"] = "text/html"
            stream.headers["Location"] = "https://example.invalid/"
            request.return_value = stream
            result = precios.compare([cinema(16988768), cinema(16988769)], "2026-12-15")
            request.assert_called_once()
            self.assertEqual(request.call_args.args[0].full_url, precios._RENOIR_MADRID)
            for price in result:
                self.assertIn("Sin dato", price["condiciones"])
                self.assertNotIn("euros_no_festivo", price)
                self.assertNotIn("euros_festivo", price)
            request.reset_mock()
