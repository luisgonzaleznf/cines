"""HTML sintético. No se distribuyen páginas ni sinopsis de los exhibidores."""

import io
import unittest
from collections import Counter
from datetime import date
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError

from cines.errors import SchemaError, UpstreamError
from cines.exhibidores import bejar, broadway, ocine, util

TODAY = date(2026, 12, 13)
TUESDAY = date(2026, 12, 15)


def canonical(url):
    return f'<link rel="canonical" href="{url}">'


def bejar_page(films):
    blocks = []
    for slug, shows in films.items():
        tickets = "".join(
            f'<div class="box_ticket"><div class="date_schedule">{day}</div>'
            f'<div class="hour_schedule">{hour}h</div><div class="box_vertical">Pase</div></div>'
            for day, hour in shows
        )
        blocks.append(f'<div class="row"><a href="/pelicula/{slug}"><h3>{slug}</h3></a>{tickets}</div>')
    return (
        canonical(bejar.HOME)
        + '<title>Multicines Béjar | Cartelera</title><div id="cartelera"><section id="schedules_home">'
        + "".join(blocks)
        + "</section></div>"
    )


GENERAL = "Viernes, sábados, domingos ,lunes , miércoles, jueves y festivos"
BEJAR_RATES = (
    canonical(bejar.PRICES)
    + f"""
<h1 class="page-title">Precios en Multicines Béjar</h1>
<div class="page-description">
<p>{GENERAL}&nbsp; 8€</p>
<p>Precio reducido día del espectador (martes) 5€</p>
<p>Sesiones 3D : las sesiones en 3D tendran un incremento de 1€ por las gafas.</p>
</div>"""
)


class BejarTest(unittest.TestCase):
    def test_week_and_simultaneous_titles(self):
        sun, tue, thu = ("dom | 13 dic", "20:00"), ("mar | 15 dic", "20:30"), ("jue | 17 dic", "20:30")
        fri, sat = ("vie | 18 dic", "20:00"), ("sáb | 19 dic", "20:00")
        films = {
            "uno": [("dom | 13 dic", "17:30"), sun, tue],
            "dos": [sun, tue, thu],
            "tres": [sun, tue, thu],
            "cuatro": [("jue | 17 dic", "20:00"), fri, sat],
            "cinco": [fri, sat],
            "seis": [sun, tue, thu],
        }
        html = (
            bejar_page(films) + '<section id="guijuelo"><div class="box_ticket">Guijuelo</div></section>'
        )
        rows = bejar.parse_schedule(html, TODAY)
        self.assertEqual(len(rows), 17)
        self.assertEqual(len({r["film_id"] for r in rows}), 6)
        counts = Counter(r["date"] for r in rows)
        self.assertEqual([counts[f"2026-12-{n}"] for n in range(13, 20)], [5, 0, 4, 0, 4, 2, 2])
        at = [r for r in rows if r["date"] == "2026-12-15" and r["hour"] == "20:30:00"]
        self.assertEqual(len({r["title"] for r in at}), 4)
        self.assertFalse(any(r["version"] or r["url"] or r["minutes"] or r["year"] for r in rows))

    def test_new_year_and_duplicates(self):
        first, second = ("jue | 31 dic", "21:15"), ("vie | 1 ene", "00:20")
        page = bejar_page({"uno": [first, second, second]})
        for today in (date(2026, 12, 31), date(2027, 1, 1)):
            self.assertEqual(
                [r["date"] for r in bejar.parse_schedule(page, today)], ["2026-12-31", "2027-01-01"]
            )

    def test_stale_malformed_or_other_venue(self):
        page = bejar_page({"uno": [("mar | 15 dic", "20:30")]})
        for before, after in (
            (bejar.HOME, bejar.HOME + "cartelera-cine-guijuelo"),
            ("mar", "mié"),
            ("15 dic", "15 dic 2027"),
            ("15 dic", "31 feb"),
            ("20:30h", "25:30h"),
            ("date_schedule", "dia"),
            ("Pase", "Cancelado"),
            ("/pelicula/uno", "/pelicula/../uno"),
        ):
            with self.subTest(change=before), self.assertRaises(SchemaError):
                bejar.parse_schedule(page.replace(before, after), TODAY)
        with self.assertRaises(SchemaError):
            bejar.parse_schedule(bejar_page({}), TODAY)
        with self.assertRaises(SchemaError):
            bejar.parse_schedule(page, date(2027, 5, 1))
        for d, clock in ((date(2026, 3, 29), "dom | 29 mar"), (date(2026, 10, 25), "dom | 25 oct")):
            with self.assertRaises(SchemaError):
                bejar.parse_schedule(bejar_page({"uno": [(clock, "02:30")]}), d)

    @patch("cines.exhibidores.bejar.fetch")
    def test_details_without_guessed_year(self, fetch):
        fetch.return_value = (
            canonical(bejar.HOME + "pelicula/uno")
            + """<ul class="details">
          <li><strong>Estreno:</strong> 4 de diciembre</li><li><strong>Duración:</strong> 119 min</li></ul>"""
        )
        self.assertEqual(bejar.details("uno"), {"year": 0, "minutes": 119, "original": ""})
        fetch.return_value = fetch.return_value.replace("119 min", "pendiente")
        self.assertEqual(bejar.duration("uno"), 0)
        fetch.reset_mock()
        for bad in ("../uno", "uno/venta", "uno?a=5", "https://otro.invalid/"):
            with self.assertRaises(SchemaError):
                bejar.details(bad)
        fetch.assert_not_called()

    def test_rates_and_facilities(self):
        prices = bejar.parse_price(BEJAR_RATES, TUESDAY)
        self.assertEqual(
            (prices["euros_no_festivo"], prices["euros_festivo"], prices["suplemento_gafas_3d_euros"]),
            (5, 8, 1),
        )
        self.assertIn("martes es festivo", prices["condiciones"])
        self.assertEqual(bejar.parse_price(BEJAR_RATES, TODAY)["euros_no_festivo"], 8)
        self.assertEqual(
            bejar.parse_price(BEJAR_RATES.replace("5€", "5,50€"), TUESDAY)["euros_no_festivo"], 5.5
        )
        for before, after in (("martes", "jueves"), ("gafas", "butacas"), ("8€", "desde 8€")):
            with self.assertRaises(SchemaError):
                bejar.parse_price(BEJAR_RATES.replace(before, after), TUESDAY)
        contact = (
            canonical(bejar.CONTACT)
            + """
        <div class="page-description">Calle Obispo Zarranz 5 <br>Béjar 37700<br>Salamanca</div>
        <footer>4 Salas de cine, sistema digital y 3D</footer>"""
        )
        self.assertEqual(bejar.parse_facility(contact)["numero_salas"], 4)
        with self.assertRaises(SchemaError):
            bejar.parse_facility(contact.replace("37700", "37701"))


def broadway_page(*films):
    rows = ""
    for title, *lines in films:
        fields = "".join(f"<div>{line}</div>" for line in lines)
        rows += f"<tr><td>País: España Año: 2026 Duración: 100 min.</td><td><div><b>{title}</b></div>{fields}</td></tr>"
    return f"""<title>Broadway - Cines Broadway</title>
        <table><tr><td>Programación del 11 al 17 de diciembre</td></tr></table>
        <table>{rows}</table><footer>47006 Valladolid</footer>"""


class BroadwayTest(unittest.TestCase):
    def test_weekday_special_hours_only_flag_unconfirmed_times_for_that_film(self):
        day = "2026-12-17"
        row = dict(cinema_id=610, date=day, title="El faro", hour="16:40:00", url="venta")
        web = dict(row, hour="20:40:00", url="")
        rows = [
            row,
            dict(row, hour="20:40:00"),
            dict(row, title="La casa"),
            dict(row, cinema_id=7),
            dict(row, date="2026-12-14"),
        ]
        notes = []
        broadway.check_times(rows, [web], day, notes)
        self.assertTrue(row["unverified"])
        self.assertEqual(row["url"], "")
        self.assertEqual([x["url"] for x in rows[1:]], ["venta"] * 4)
        self.assertEqual(len(notes), 1)
        self.assertIn("16:40", notes[0])

    def test_simultaneous_versions_on_regular_and_exception_days(self):
        page = broadway_page(
            (
                "Primera",
                "Sesiones: 18:00",
                "Sesiones VOSE: 18:00",
                "Martes: 22:00",
                "Martes VOSE: 22:00",
                "Martes VOSE: 22:00",
            )
        )
        rows = broadway.parse_schedule(page, TODAY)
        self.assertEqual(len(rows), 14)
        for day, hour in (("2026-12-14", "18:00:00"), ("2026-12-15", "22:00:00")):
            self.assertCountEqual(
                [(r["hour"], r["version"]) for r in rows if r["date"] == day],
                [(hour, ""), (hour, "VOSE")],
            )

    def test_day_overrides_and_release(self):
        html = broadway_page(
            (
                "Primera",
                "Sesiones: 16:00 - 17:00",
                "Sábado y domingo: 17:00",
                "<span>Lunes y j</span><span>ueves VOSE: 21:00</span>",
            ),
            ("Segunda", "Sesiones: 16:30", "(excepto martes)"),
            ("Tercera", "Estreno 17 de diciembre", "Sesiones: 17:00"),
            ("Cuarta", "Todos los lunes de diciembre", "Sesiones: 21:00", "(excepto festivos)"),
        )
        rows = broadway.parse_schedule(html, TODAY)
        self.assertEqual(Counter(r["title"] for r in rows), {"Primera": 10, "Segunda": 6, "Tercera": 1})
        self.assertEqual(
            [r["date"] for r in rows if r["version"] == "VOSE"], ["2026-12-14", "2026-12-17"]
        )
        self.assertEqual([r["release"] for r in rows if r["title"] == "Tercera"], ["2026-12-17"])
        self.assertFalse(any(r["title"] == "Segunda" and r["date"] == "2026-12-15" for r in rows))

    def test_refuse_unknown_conditions_and_manhattan(self):
        html = broadway_page(("Primera", "Sesiones: 18:00"))
        for before, after in (
            ("Sesiones", "Festivos"),
            ("17 de diciembre", "24 de diciembre"),
            ("Broadway -", "Manhattan -"),
            ("18:00", "26:10"),
            ("18:00", "18:00 salvo eventos"),
            ("17 de diciembre", "17 de diciembre de 2027"),
        ):
            with self.subTest(change=before), self.assertRaises(SchemaError):
                broadway.parse_schedule(html.replace(before, after), TODAY)

    def test_non_member_rate(self):
        html = (
            broadway_page()
            + """<table><tr><td>PRECIOS Y PROMOCIONES</td></tr>
          <tr><td><div>General: 8,50€</div><div>Miércoles Locos: 6,50€</div>
          <div>Sesión Afterwork: 2x13€</div><div>Gafas 3D: 1€</div>
          Promociones no válidas en festivos.</td></tr></table>"""
        )
        prices = broadway.parse_price(html, date(2026, 12, 16))
        self.assertEqual((prices["euros_no_festivo"], prices["euros_festivo"]), (6.5, 8.5))
        self.assertEqual(broadway.parse_price(html, TUESDAY)["euros_no_festivo"], 8.5)
        with self.assertRaises(SchemaError):
            broadway.parse_price(html.replace("General", "Socios"), TODAY)


class PublicPagesTest(unittest.TestCase):
    @patch("cines.exhibidores.util.open_request")
    def test_limit_no_credentials_and_failures(self, request):
        def stream(body):
            result = io.BytesIO(body)
            result.status = 200
            result.headers = Message()
            result.headers["Content-Type"] = "text/html"
            return result

        request.side_effect = [
            self.enterContext(HTTPError(bejar.HOME, 429, "", {"Retry-After": "120"}, None)),
            stream(b"x" * (512 * 1024 + 1)),
            TimeoutError(),
            stream(b"test"),
        ]
        with self.assertRaises(util.RetryLater) as exc:
            util.fetch(bejar.HOME)
        self.assertEqual(exc.exception.retry_after, 120)
        with self.assertRaises(SchemaError):
            util.fetch(bejar.HOME)
        with self.assertRaises(UpstreamError):
            util.fetch(bejar.HOME)
        self.assertEqual(util.fetch(bejar.HOME), "test")
        sent = request.call_args.args[0]
        self.assertEqual(sent.full_url, bejar.HOME)
        self.assertEqual(sent.get_method(), "GET")
        self.assertEqual(set(sent.headers), {"User-agent", "Accept"})

    @patch("cines.exhibidores.util.open_request", side_effect=AssertionError)
    def test_ocine_link_only(self, request):
        row = ocine.price(TODAY)
        self.assertEqual(row["fuente"], "https://ocinerioshopping.es/precios-y-promociones")
        self.assertNotIn("euros_no_festivo", row)
        self.assertNotIn("euros_festivo", row)
