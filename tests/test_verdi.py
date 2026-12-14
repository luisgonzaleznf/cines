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
        self.enterContext(patch("cines.exhibidores.infantes.read_schedule", return_value=[]))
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


def poster_list(*pairs):
    cards = "".join(
        f'<li><article><a href="/{slug}" class="group"><figure><figcaption><h2>{title}</h2>'
        "</figcaption></figure></a></article></li>"
        for title, slug in pairs
    )
    return f'<title>Cartelera - Cinemes Verdi Madrid</title><main><ul class="collection">{cards}</ul></main>'


def profile(
    pair, hour="18:00", version="V.O. SUB. CASTELLANO", *, year=2026, minutes=107, release="2026-11-20"
):
    import json

    name, slug = pair
    url = ROOT + slug
    theater = {
        "@type": "MovieTheater",
        "@id": ROOT[:-1] + "#cinema",
        "name": "Cinemes Verdi Madrid",
        "address": {
            "streetAddress": "C/ Bravo Murillo, 28",
            "addressLocality": "Madrid",
            "postalCode": "28015",
        },
    }
    ticket = "https://verdimadrid.admit-one.eu/seats/100/"
    event = {
        "@type": "ScreeningEvent",
        "startDate": f"2026-12-17T{hour}:00+01:00",
        "location": {"@id": theater["@id"]},
        "workPresented": {"@id": url},
        "offers": {"url": ticket, "availability": "https://schema.org/InStock"},
    }
    if "SUB. CASTELLANO" in version:
        event["subtitleLanguage"] = "Castellano"
    movie = {
        "@type": "Movie",
        "@id": url,
        "url": url,
        "name": name,
        "duration": f"PT{minutes}M",
        "datePublished": release,
        "event": [event],
    }
    graph = json.dumps({"@graph": [theater, movie]})
    return f"""<script type="application/ld+json">{graph}</script>
    <meta property="og:url" content="{url}"><h1>{name}</h1>
    <dl><dt>Año</dt><dd>{year}</dd><dt>Duración</dt><dd>{minutes} min.</dd>
    <dt>Título original</dt><dd>{name}</dd></dl>
    <section class="performances-vert"><div><time>jueves 17 DIC 2026</time></div>
    <div><a href="{ticket}" x-show="!isPast('20261217{hour.replace(":", "")}00')">
    <time>{hour}</time><small>{version}</small></a></div></section>"""


class VerdiIndex(unittest.TestCase):
    def setUp(self):
        self.home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=self.home))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError))
        self.enterContext(patch("time.sleep"))
        self.first = ("Días de verano", "dias-de-verano")
        self.second = ("La casa", "la-casa")
        self.pages = {
            verdi.INDEX: poster_list(self.first, self.second),
            ROOT + self.first[1]: profile(self.first),
            ROOT + self.second[1]: profile(self.second, "20:00", "CASTELLANO"),
        }
        self.fetch = self.enterContext(
            patch("cines.exhibidores.infantes.fetch", side_effect=self.pages.__getitem__)
        )
        self.day = "2026-12-17"

    def test_double_feature_checks_full_heading_and_keeps_only_shared_metadata(self):
        pair = ("El chico", "el-chico-los-naufragos-del-destino")
        title = "El chico + Los náufragos del destino"
        self.pages[verdi.INDEX] = poster_list(pair)
        page = profile(("El chico", "el-chico"), version="SIN DIÁLOGOS").replace(
            "<h1>El chico</h1>", f"<h1>{title}</h1>"
        )
        self.pages[ROOT + pair[1]] = page
        rows = recintos.Rows()
        self.assertTrue(verdi.reconcile(rows, self.day, "náufragos", [SITE]))
        (show,) = rows
        self.assertEqual(
            (
                show["title"],
                show["minutes"],
                show["year"],
                show["release"],
                show["version"],
                show["source_url"],
            ),
            (title, 0, 0, "", "Sin diálogos", ROOT + pair[1]),
        )
        (item,) = verdi.parse_index(self.pages[verdi.INDEX])
        for bad in (page.replace(title, "El chico"), page.replace("/el-chico", "/otrapelicula")):
            with self.assertRaises(SchemaError):
                verdi.infantes.parse_film(bad, item, verdi._SITE)

    def test_selected_cinema_without_general_data(self):
        for _ in range(2):
            rows = recintos.Rows()
            self.assertTrue(verdi.reconcile(rows, self.day, "", [SITE]))
            self.assertEqual(
                [(r["hour"], r["version"]) for r in rows],
                [("18:00:00", "V.O.S.E."), ("20:00:00", "Castellano")],
            )
            self.assertTrue(
                all(not r["url"] and r["source_url"].startswith(ROOT) and r["checked"] for r in rows)
            )
        self.assertEqual(self.fetch.call_count, 3)
        with registro.connection() as db:
            cached = str(db.execute("SELECT clave,datos FROM cache").fetchall())
        self.assertNotIn("admit-one", cached)

    def test_missing_titles_first_then_other_times_for_an_advertised_film(self):
        rows = recintos.Rows([dict(ROW, film_id=3, title=self.first[0], date=self.day)])
        self.assertTrue(verdi.reconcile(rows, self.day, "", [SITE]))
        self.assertEqual([r["title"] for r in rows], [self.first[0], self.second[0], self.first[0]])
        self.assertEqual(rows[0]["url"], TICKET)
        self.assertEqual(rows[2]["film_id"], 3)
        self.assertEqual(rows[2]["hour"], "18:00:00")
        self.assertFalse(rows[2]["url"])
        self.assertEqual(
            [call.args[0] for call in self.fetch.call_args_list],
            [verdi.INDEX, ROOT + self.second[1], ROOT + self.first[1]],
        )

    def test_existing_title_duration_source_and_deadline(self):
        film = ("Ahora los suegros son ellos", "ahora-los-suegros-son-ellos")
        self.pages[verdi.INDEX] = poster_list(film, self.second)
        url = ROOT + film[1]
        self.pages[url] = profile(film, "16:00", minutes=106)
        raw = dict(DUNE, film_id=11662, title=film[0], minutes=90, hour="16:00:00", date=self.day)
        venues = [SITE, dict(SITE, id=1)]
        rows = recintos.Rows([dict(raw)])
        self.assertFalse(verdi.reconcile(rows, self.day, "", venues))
        self.fetch.assert_not_called()
        self.assertTrue(verdi.reconcile(rows, self.day, "suegros", venues))
        self.assertEqual(rows[0]["minutes"], 106)
        self.assertEqual(rows[0]["duration_source"], url)
        self.assertEqual(self.fetch.call_count, 2)

        remote = Mock()
        remote.nearby.return_value = [SITE]
        remote.listings.return_value = [raw]
        app = App(source=recintos.Combined(remote), now=datetime(2026, 12, 14, 12, tzinfo=UTC))
        query = dict(QUERY, fecha=self.day, pelicula="suegros", vuelta=0)
        (show,) = app.find(query)["sesiones"]
        self.assertEqual(show["fin_estimado"], self.day + "T18:01:00+01:00")
        self.assertEqual(show["fuente_duracion"], url)
        self.assertEqual(show["entrada"], TICKET)
        self.assertFalse(app.find(dict(query, antes_de="18:00"))["sesiones"])
        self.assertEqual(self.fetch.call_count, 2)

    def test_release_year_is_not_production_year_for_the_two_verified_identities(self):
        meditar, primavera = ("Meditar", "meditar"), ("Primavera", "primavera")
        self.pages[verdi.INDEX] = poster_list(meditar, primavera)
        self.pages[ROOT + "meditar"] = profile(
            meditar, "11:30", "CASTELLANO", year=2025, minutes=83, release="2026-12-11"
        )
        self.pages[ROOT + "primavera"] = profile(
            primavera, "11:30", year=2025, minutes=110, release="2026-12-04"
        )
        first = dict(
            ROW,
            date=self.day,
            title="Meditar",
            film_id=11861,
            version="",
            minutes=83,
            hour="11:30:00",
            release="2026-12-11",
        )
        second = dict(
            first,
            film_id=11672,
            title="Primavera",
            release="2026-06-25",
            minutes=111,
            version="V.O.S.E.",
            url="",
        )
        rows = recintos.Rows([dict(first), second])
        self.assertTrue(verdi.reconcile(rows, self.day, "", [SITE]))
        self.assertEqual(
            [(r["film_id"], r["year"], r["minutes"], r["version"]) for r in rows],
            [(11861, 2025, 83, "Castellano"), (11672, 2025, 110, "V.O.S.E.")],
        )
        self.assertEqual(rows[0]["url"], TICKET)
        self.assertEqual(rows[1]["duration_source"], ROOT + "primavera")
        self.assertFalse(any("Años distintos" in s for s in rows.notices))
        for diff in (
            dict(film_id=2),
            dict(release="2026-06-01"),
            dict(original="Otro"),
            dict(year=1986),
        ):
            with self.subTest(diff=diff):
                other = recintos.Rows([dict(first, **diff)])
                verdi.reconcile(other, self.day, "meditar", [SITE])
                self.assertFalse(other[0]["url"])
                self.assertNotEqual(other[0]["film_id"], diff.get("film_id", 11861))
                self.assertTrue(any("Años distintos" in s for s in other.notices))

    def test_general_search_does_not_read_full_bill(self):
        elsewhere = dict(SITE, id=123)
        for venues, raw in (
            ([SITE, elsewhere], [dict(ROW, cinema_id=123)]),
            ([dict(SITE, localidad_nombre="Barcelona")], []),
        ):
            rows = recintos.Rows(raw)
            self.assertFalse(verdi.reconcile(rows, self.day, "", venues))
            self.assertEqual(rows, raw)
        self.fetch.assert_not_called()

    def test_missing_exact_title_only_reads_its_page(self):
        rows = recintos.Rows([dict(ROW, film_id=7, title="Otra película", date=self.day)])
        self.assertTrue(verdi.reconcile(rows, self.day, self.first[0], [SITE, dict(SITE, id=12)]))
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual([x.get("url") for x in rows], [TICKET, ""])
        self.assertFalse(verdi.reconcile(rows, self.day, "verano", [SITE]))
        self.assertEqual(self.fetch.call_count, 2)

    def test_reject_other_cinema_and_keep_unaffected_titles(self):
        url = ROOT + self.first[1]
        self.pages[url] = self.pages[url].replace("28015", "08001")
        rows = recintos.Rows()
        self.assertTrue(verdi.reconcile(rows, self.day, "", [SITE]))
        self.assertEqual([r["title"] for r in rows], [self.second[0]])
        self.assertTrue(any("parcial" in s for s in rows.notices))
        with self.assertRaises(SchemaError):
            verdi.parse_index(poster_list(self.first).replace("Madrid", "Barcelona"))
        with self.assertRaises(SchemaError):
            verdi.parse_index(poster_list((self.first[0], "//barcelona.invalid/x")))
