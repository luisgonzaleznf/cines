"""Fichas sintéticas. No se consulta el cine ni se abren los enlaces de prueba."""

import os
import unittest
from datetime import UTC, datetime
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from cines import catalogo, recintos, registro
from cines.app import App
from cines.errors import SchemaError
from cines.exhibidores import verdi
from cines.exhibidores.util import RetryLater

DAY = "2026-12-15"
QUERY = dict(ciudad="Madrid", fecha=DAY, cine="Verdi")
SITE = dict(
    id=16988770,
    nombre="Cines Verdi Madrid",
    direccion="Bravo Murillo 28",
    codigo_postal="28015",
    localidad_nombre="Madrid",
    distancia_km=2.2,
)
TICKET = "https://www.carteleracines.es/tickets/click/ensayo/"
ROW = dict(
    cinema_id=SITE["id"],
    film_id=9935,
    title="La bola negra",
    year=2026,
    date=DAY,
    hour="20:20:00",
    minutes=155,
    version="V.O.",
    room="1",
    url=TICKET,
)
DUNE = dict(ROW, film_id=11128, title="Dune: Parte Tres", hour="20:30:00", version="V.O.S.E.")
ROOT = "https://madrid.cines-verdi.com/"


def page(dune=False, duplicate=False):
    movie, slug, hour, version, mins = (
        (DUNE, "dune-parte-tres", "20:30", "CASTELLANO", 150)
        if dune
        else (ROW, "la-bola-negra", "22:20", "INGLÉS", 159)
    )
    stamp = "20261215" + hour.replace(":", "") + "00"
    slot = f"""<a href="https://verdimadrid.admit-one.eu/seats/1/"
        x-show="!isPast(&#039;{stamp}&#039;)"><time>{hour}</time>
        <small>V.O. SUB. {version}</small></a>"""
    return f"""<meta property="og:url" content="{ROOT}{slug}">
        <meta property="og:site_name" content="Cinemes Verdi Madrid">
        <h1>{movie["title"]}</h1><dt>Año</dt><dd>2026</dd>
        <dt>Duración</dt><dd>{mins} min.</dd>
        <section class="performances-vert"><div><time><span>martes</span>
        <strong>15 DIC</strong><small>2026</small></time></div>
        <div>{slot}{slot if duplicate else ""}</div></section>"""


class VerdiMadrid(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError))
        self.fetch = self.enterContext(patch.object(verdi, "fetch", return_value=page()))
        self.remote = Mock()
        self.remote.nearby.return_value = [SITE]
        self.remote.listings.return_value = [ROW]
        self.source = recintos.Combined(self.remote, [SITE])
        self.app = App(source=self.source, now=datetime(2026, 12, 14, 12, tzinfo=UTC))

    def test_corrected_hour_and_version_before_filters(self):
        rows = self.source.listings("Madrid", DAY)
        self.assertEqual(rows[0]["hour"], "22:20:00")
        self.assertNotIn("room", rows[0])
        self.assertFalse(rows[0]["url"])
        self.assertTrue(any("prevalece" in n for n in rows.notices))
        (show,) = self.app.find(dict(QUERY, desde="22:00"))["sesiones"]
        self.assertEqual(show["duracion_min"], 159)
        self.assertEqual(show["version"], "V.O. SUB. INGLÉS")
        self.assertEqual(show["fuente_sesion"], ROOT + "la-bola-negra")
        self.assertTrue(show["comprobado_en"])
        self.assertNotIn("entrada", show)
        self.assertEqual(self.app.find(dict(QUERY, formato="VOSE"))["sesiones"], [])
        self.assertEqual(
            catalogo.ticket(self.app, dict(QUERY, pelicula=ROW["title"]))["estado"], "sin_enlace"
        )
        self.fetch.assert_called_once_with(ROOT + "la-bola-negra")
        self.assertEqual(ROW["url"], TICKET)
        self.assertEqual(ROW["hour"], "20:20:00")

    def test_matching_show_preserves_only_its_own_ticket(self):
        self.remote.listings.return_value = [DUNE]
        self.fetch.return_value = page(dune=True)
        (show,) = self.app.find(dict(QUERY, formato="VOSE"))["sesiones"]
        self.assertEqual(show["duracion_min"], 150)
        self.assertEqual(show["entrada"], TICKET)
        self.remote.listings.return_value = [dict(DUNE, version="Doblada")]
        (changed,) = self.source.listings("Madrid", DAY)
        self.assertFalse(changed["url"])
        self.assertNotIn("room", changed)
        self.fetch.assert_called_once_with(ROOT + "dune-parte-tres")

    def test_no_guessing_from_other_venues_or_films(self):
        for diff in (
            dict(id=5),
            dict(nombre="Otro"),
            dict(direccion="Otra"),
            dict(codigo_postal="08001"),
            dict(localidad_nombre="Barcelona"),
        ):
            self.assertFalse(verdi.applies([dict(SITE, **diff)]))
        self.assertFalse(verdi.applies([SITE, SITE]))
        for diff in (dict(title="Otra"), dict(year=1986), dict(film_id=2), dict(date="2026-12-16")):
            other = dict(ROW, **diff)
            self.remote.listings.return_value = [other]
            self.assertEqual(self.source.listings("Madrid", DAY), [other])
        self.remote.listings.return_value = [ROW, dict(ROW, hour="21:30:00")]
        self.assertEqual(len(self.source.listings("Madrid", DAY)), 2)
        self.remote.listings.return_value = [ROW]
        self.assertEqual(self.source.listings("Madrid", DAY, releases=True), [ROW])
        self.fetch.assert_not_called()

    def test_unavailable_or_ambiguous_never_carries_a_ticket(self):
        self.fetch.return_value = page(duplicate=True)
        (show,) = self.app.find(QUERY)["sesiones"]
        self.assertTrue(show["sin_confirmar"])
        self.assertNotIn("entrada", show)
        self.assertIn("20:20", show["inicio"])

    def test_retry_after_applies_across_films(self):
        self.remote.listings.return_value = [ROW, DUNE]
        self.fetch.side_effect = RetryLater(429, "120")
        for _ in range(2):
            batch = self.source.listings("Madrid", DAY)
            self.assertTrue(all(x["unverified"] and not x["url"] for x in batch))
            self.assertEqual(len(batch.notices), 2)
        self.fetch.assert_called_once()

    def test_strict_source_identity_and_visible_time(self):
        for before, after in [
            ("Madrid", "Barcelona"),
            ("la-bola-negra", "otra"),
            ("La bola negra", "Otro"),
            ("<dd>2026", "<dd>1988"),
            ("159 min.", "0 min."),
            ("martes", "lunes"),
            ("15 DIC", "31 FEB"),
            ("22:20", "18:00"),
            ("20261215", "20261216"),
            ("INGLÉS", "OTRO"),
            ("verdimadrid.admit-one.eu", "example.invalid"),
        ]:
            with self.subTest(field=before), self.assertRaises(SchemaError):
                verdi.parse_film(page().replace(before, after), 9935)

    def test_day_not_published_and_cached_facts_only(self):
        self.remote.listings.return_value = [dict(ROW, date="2026-12-16")]
        (item,) = self.source.listings("Madrid", "2026-12-16")
        self.assertTrue(item["unverified"])
        self.assertFalse(item["url"])
        with registro.connection() as db:
            [(key, data, ttl)] = db.execute("SELECT clave,datos,vence-comprobado FROM cache").fetchall()
        self.assertEqual(key, "verdi:9935")
        self.assertAlmostEqual(ttl, 900)
        self.assertNotIn("https:", data)
        self.assertNotIn("La bola negra", data)
