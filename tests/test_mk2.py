"""Suministro sintético sin acceso a las webs del exhibidor o la taquilla."""

import unittest
from datetime import date
from unittest.mock import patch

from cines.errors import SchemaError, UpstreamError
from cines.exhibidores import mk2

TODAY = date(2026, 12, 30)
VENUE = mk2.SLUGS[0]


def identity(slug):
    return f'<select><option selected data-url="es/{slug}">Sede de prueba</option></select>'


def group(slug, n, label):
    return f"""
    <div class="rotulo_dia" data-num="{n}">{label}</div>
    <div class="contenedor_cines cines-{n}"><div class="horarios">
      <div class="peli">
        <p><a href="{mk2.HOME}es/{slug}/luna"><b>Luna</b></a></p><p>103 minutos</p>
      </div>
      <div class="horas-cine">
        <a data-ho="1" href="https://example.invalid/">17:30</a>
        <a data-ho="2"><span>VOSE</span>22:10</a>
      </div>
    </div></div>"""


class Mk2Test(unittest.TestCase):
    @patch("cines.exhibidores.util.open_request", side_effect=AssertionError)
    def test_no_active_download(self, request):
        for fn, args in (
            (mk2.schedule, (TODAY, VENUE)),
            (mk2.price, (TODAY, VENUE)),
            (mk2.facility, (VENUE,)),
        ):
            with self.assertRaises(UpstreamError):
                fn(*args)
        request.assert_not_called()

    def test_day_groups_and_no_ticket(self):
        for slug in mk2.SLUGS:
            html = (
                identity(slug)
                + group(slug, 0, "Hoy")
                + group(slug, 1, "Mañana")
                + group(slug, 2, "Martes 05/01")
            )
            rows = mk2.schedule(TODAY, slug, html=html)
            self.assertEqual(len(rows), 6)
            self.assertEqual([r["date"] for r in rows[::2]], ["2026-12-30", "2026-12-31", "2027-01-05"])
            self.assertEqual([r["version"] for r in rows[:2]], ["", "VOSE"])
            self.assertTrue(all(not r["url"] and r["minutes"] == 103 and r["year"] == 0 for r in rows))

    def test_foreign_page_or_damaged_dates(self):
        base = identity(VENUE) + group(VENUE, 0, "Martes 05/01")
        for before, after in (
            ("Martes", "Lunes"),
            ("cines-0", "cines-8"),
            ("17:30", "25:30"),
            ("VOSE", "desconocido"),
            (VENUE + "/luna", "otro/luna"),
            ("data-ho", "otro"),
        ):
            with self.subTest(field=before), self.assertRaises(SchemaError):
                mk2.parse_schedule(base.replace(before, after), TODAY, VENUE)
        for slug in ("../otra", mk2.SLUGS[1], "https://example.invalid/"):
            with self.assertRaises(SchemaError):
                mk2.parse_schedule(base, TODAY, slug)

    def test_price_and_facility(self):
        html = (
            identity(VENUE)
            + """
        <div class="cine-precios"><table>
        <tr><td></td><td>Entrada</td><td>Con Tarjeta mk2</td></tr>
        <tr><td>Normal</td><td>9 €</td><td>1 €</td></tr>
        <tr><td>Miércoles*</td><td>6,40 €</td><td>1 €</td></tr>
        </table><p>Precio miércoles no válido para festivos.</p></div>
        <div class="cine-acceso"><p>Calle de la Luna 2</p></div>
        <div class="cine-servicios"><p>Tecnología 3D</p><p>Bar</p></div>"""
        )
        prices = mk2.price(TODAY, VENUE, html=html)
        self.assertEqual((prices["euros_no_festivo"], prices["euros_festivo"]), (6.4, 9))
        self.assertEqual(mk2.facility(VENUE, html=html)["equipamiento"], ["Tecnología 3D"])
        self.assertEqual(prices["fuente"], mk2.HOME)
        with self.assertRaises(SchemaError):
            mk2.parse_price(html.replace("no válido", "válido"), TODAY, VENUE)
