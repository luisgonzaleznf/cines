"""Cartelera y enlaces ficticios. Las pruebas no acceden a la red."""

import json
import os
import unittest
from datetime import UTC, datetime
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from cines import catalogo, recintos, registro
from cines.app import App
from cines.errors import SchemaError
from cines.exhibidores import infantes as cine
from cines.exhibidores.util import RetryLater

PLACE = dict(ciudad="Logroño", fecha="2026-12-15", cine="7 Infantes")
SITE = dict(
    id=cine.CINEMA,
    nombre="Cines 7 infantes",
    localidad_nombre="Logroño",
    codigo_postal="26007",
    direccion="Calle Siete Infantes de Lara, 19",
    distancia_km=2,
)
FIRST = ("El tren del norte", "el-tren-del-norte")
SECOND = ("Una isla", "una-isla")
TICKET = "https://www.carteleracines.es/tickets/click/h/fake/p/1/"
ROW = dict(
    film_id=87,
    title=FIRST[0],
    date=PLACE["fecha"],
    hour="19:15:00",
    cinema_id=cine.CINEMA,
    version="VOSE",
    minutes=99,
    year=2026,
    url=TICKET,
    room="9",
)


def graph(node):
    venue = {
        "@type": "MovieTheater",
        "@id": cine.ROOT + "#cinema",
        "name": "Cines 7infantes",
        "address": {
            "postalCode": "26007",
            "streetAddress": "C. Siete Infantes de Lara, 19",
            "addressLocality": "La Rioja",
        },
    }
    data = json.dumps({"@graph": [venue, node]})
    return f'<script type="application/ld+json">{data}</script>'


def film(title, slug):
    return {"@type": "Movie", "@id": cine.INDEX + slug, "url": cine.INDEX + slug, "name": title}


def index(*films):
    collection = [{"@type": "ListItem", "item": film(*f)} for f in films]
    cards = "".join(
        f"""<a class="movie" href="/{slug}" title="{title}" data-vose="1"
         x-show="!filtering &amp;&amp; isVisible('2026-12-15',showcase,coming_soon,vose)">
         <figcaption><h2>{title}</h2></figcaption></a>"""
        for title, slug in films
    )
    return (
        "<title>Cines 7infantes</title>"
        + graph({"@type": "ItemList", "itemListElement": collection})
        + f'<main><div class="main-grid-posters">{cards}</div></main>'
    )


def page(pair=FIRST, slots=(("19:15", "DOBLADA"), ("19:15", "VOSE (Inglés)"))):
    title, slug = pair
    movie = film(title, slug)
    events = []
    links = []
    for num, (time, label) in enumerate(slots):
        url = f"https://cines7infantes.admit-one.eu/?p=tickets&perfCode={num}&lang=ESP"
        event = {
            "@type": "ScreeningEvent",
            "startDate": f"2026-12-15T{time}:00+01:00",
            "location": {"@id": cine.ROOT + "#cinema"},
            "workPresented": {"@id": movie["url"]},
            "offers": {"url": url, "availability": "https://schema.org/InStock"},
        }
        if "VOSE" in label:
            event["subtitleLanguage"] = "Castellano"
        events.insert(0, event)
        links.append(
            f"""<a href="{url}" x-show="!isPast('20261215{time.replace(":", "")}00')">
            <time>{time}</time><small>{label}</small></a>"""
        )
    movie.update(event=events, datePublished="2026-12-18", duration="PT117M")
    return (
        graph(movie)
        + f"""
        <meta property="og:url" content="{movie["url"]}"><h1>{title}</h1>
        <dl><dt>Año</dt><dd>2026</dd><dt>Duración</dt><dd>117 min.</dd>
        <dt>Título original</dt><dd>North train</dd></dl>
        <section class="performances-vert"><div><time>martes 15 DIC 2026</time></div>
        <div>{"".join(links)}</div></section>"""
    )


class Infantes(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError))
        self.enterContext(patch("time.sleep"))
        self.pages = {
            cine.INDEX: index(FIRST, SECOND),
            cine.INDEX + FIRST[1]: page(),
            cine.INDEX + SECOND[1]: page(SECOND, (("19:15", ""), ("21:45", "DOBLADA"))),
        }
        self.read = self.enterContext(patch.object(cine, "fetch", side_effect=self.pages.__getitem__))
        self.remote = Mock()
        self.remote.nearby.return_value = [SITE]
        self.remote.listings.return_value = [ROW]
        self.source = recintos.Combined(self.remote, [SITE])
        self.app = App(source=self.source, now=datetime(2026, 12, 14, 12, tzinfo=UTC))

    def test_missing_film_and_simultaneous_versions_before_filters(self):
        data = self.app.find(dict(PLACE, limite=1))
        self.assertEqual(data["total_encontrado"], 4)
        shows = self.app.find(PLACE)["sesiones"]
        first = {s["version"]: s for s in shows if s["pelicula"] == FIRST[0]}
        self.assertEqual(set(first), {"VOSE", "Doblada"})
        self.assertEqual(first["VOSE"]["entrada"], TICKET)
        self.assertNotIn("entrada", first["Doblada"])
        self.assertEqual({s["pelicula_id"] for s in first.values()}, {87})
        self.assertEqual({s["duracion_min"] for s in shows}, {117})
        self.assertTrue(
            all(s["fuente_sesion"].startswith(cine.INDEX) and s["comprobado_en"] for s in shows)
        )
        second = [s for s in shows if s["pelicula"] == SECOND[0]]
        self.assertEqual(len(second), 2)
        self.assertEqual(second[0]["version"], "")
        self.assertEqual(second[0]["pelicula_id"], second[1]["pelicula_id"])
        self.assertGreater(second[0]["pelicula_id"], 8_000_000_000_000_000)
        self.assertFalse(any(s.get("entrada") for s in second))
        self.assertEqual(self.app.find(dict(PLACE, formato="VOSE"))["total_encontrado"], 1)
        self.assertEqual(self.app.find(dict(PLACE, formato="doblada"))["total_encontrado"], 2)
        self.assertEqual(self.read.call_count, 3)
        self.assertEqual(ROW["minutes"], 99)
        with registro.connection() as db:
            cached = str(db.execute("SELECT clave, datos FROM cache").fetchall())
        self.assertNotIn("perfCode", cached)
        self.assertNotIn(TICKET, cached)

    def test_specific_title_only_reads_that_film_and_tickets_are_not_shared(self):
        q = dict(PLACE, pelicula=FIRST[0], hora="19:15")
        self.assertEqual(catalogo.ticket(self.app, dict(q, formato="VOSE"))["entrada"], TICKET)
        self.assertEqual(catalogo.ticket(self.app, dict(q, formato="Doblada"))["estado"], "sin_enlace")
        self.assertEqual(self.read.call_count, 2)
        self.assertNotIn(cine.INDEX + SECOND[1], [c.args[0] for c in self.read.call_args_list])

    def test_unidentified_ticket_not_assigned_to_simultaneous_versions(self):
        self.remote.listings.return_value = [dict(ROW, version="")]
        rows = self.source.listings("Logroño", PLACE["fecha"], FIRST[0])
        self.assertEqual({r["version"] for r in rows}, {"VOSE", "Doblada"})
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(not r.get("url") and not r.get("room") for r in rows))

    def test_bad_card_isolated_and_calendar_respected(self):
        self.pages[cine.INDEX + FIRST[1]] = "<html></html>"
        rows = self.source.listings("Logroño", PLACE["fecha"])
        self.assertEqual(len(rows), 3)
        self.assertIn(ROW, rows)
        self.assertTrue(any("parcial" in n for n in rows.notices))
        self.remote.listings.return_value = []
        self.assertEqual(self.source.listings("Logroño", "2026-12-16"), [])
        self.assertEqual(self.read.call_count, 3)

    def test_fallback_when_provider_is_unavailable(self):
        self.remote.listings.side_effect = RuntimeError
        rows = self.source.listings("Logroño", PLACE["fecha"])
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(not r.get("url") for r in rows))
        self.assertTrue(any("fuente general" in n for n in rows.notices))

    def test_weekly_releases_and_unrelated_venues_not_enriched(self):
        for changed in (
            dict(id=29),
            dict(nombre="Otro cine"),
            dict(localidad_nombre="Bilbao"),
            dict(codigo_postal="00000"),
            dict(direccion="Otra calle"),
        ):
            self.assertFalse(cine.applies([dict(SITE, **changed)]))
        self.assertFalse(cine.applies([SITE, SITE]))
        self.assertEqual(self.source.listings("Logroño", PLACE["fecha"], releases=True), [ROW])
        self.read.assert_not_called()

    def test_mismatch_and_unavailable_offers(self):
        item = cine.parse_index(index(FIRST))[0]
        for old, new in (
            ("19:15:00+01:00", "19:15:00+02:00"),
            ("martes", "lunes"),
            ("<time>19:15", "<time>19:30"),
            ("<h1>El tren", "<h1>Otro tren"),
            ("26007", "31000"),
            ("117 min.", "110 min."),
            ("20261215191500", "20261215190000"),
            ("Castellano", "Otro"),
            ("perfCode=1", "perfCode=2"),
            ("admit-one.eu", "example.invalid"),
        ):
            with self.subTest(old=old), self.assertRaises(SchemaError):
                cine.parse_film(page().replace(old, new, 1), item)
        self.assertEqual(cine.parse_film(page().replace("InStock", "SoldOut"), item), [])
        for bad in ("//mal.invalid", "../otra", "slug?test=1", "https://mal.invalid/"):
            with self.assertRaises(SchemaError):
                cine.parse_index(index((FIRST[0], bad)))

    def test_quota_and_repeated_consultation(self):
        self.read.side_effect = RetryLater(429, "900")
        for _ in range(2):
            rows = self.source.listings("Logroño", PLACE["fecha"])
            self.assertEqual(rows, [ROW])
            self.assertTrue(any("parcial" in n for n in rows.notices))
        self.read.assert_called_once_with(cine.INDEX)
