"""Datos inventados. Nunca se llama al cine ni a la taquilla."""

import io
import json
import os
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from importlib.resources import files
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import jsonschema

from cines import catalogo, cli, ranking, recintos
from cines.app import App
from cines.errors import SchemaError
from cines.exhibidores import vandyck as vd
from cines.exhibidores.util import RetryLater

PLACE = {"ciudad": "Salamanca", "fecha": "2026-12-14"}
NOW = datetime(2026, 12, 13, 16, tzinfo=UTC)
SLUG = "el-faro-azul"
TITLE = "El faro azul"
TICKET = "https://www.carteleracines.es/tickets/click/h/fake/p/1/"


def entry(ident, **params):
    return dict(
        dict(
            cinema_id=ident,
            film_id=19,
            title=TITLE,
            year=2026,
            minutes=92,
            date=PLACE["fecha"],
            hour="20:10:00",
            version="",
            url="",
        ),
        **params,
    )


def venue(ident):
    return dict(
        id=ident,
        nombre=vd.NAMES[ident],
        localidad_nombre="Salamanca",
        codigo_postal="37005",
        direccion="Dirección de prueba",
        distancia_km=2.1,
    )


def index(slug=SLUG, *, films=None):
    cards = "".join(
        f'<li><article><a class="group" href="/{path}">'
        f"<figcaption><h2>{title}</h2></figcaption></a></article></li>"
        for path, title in (films or [(slug, TITLE)])
    )
    return f"""<title>Cartelera - Cines Van Dyck Salamanca</title><main>
    <ul class="collection">{cards}</ul></main>"""


def page(hours=("20:10",), lang="VOSE", available=True):
    cinema = vd.ROOT + "#cinema"
    uri = vd.ROOT + "/" + SLUG
    events = [
        {
            "@type": "ScreeningEvent",
            "startDate": PLACE["fecha"] + "T" + h + ":00+01:00",
            "location": {"@id": cinema},
            "workPresented": {"@id": uri},
            "offers": {"availability": "https://schema.org/" + ("InStock" if available else "SoldOut")},
            "subtitleLanguage": "Castellano" if lang == "VOSE" else "",
        }
        for h in hours
    ]
    graph = [
        {"@type": "MovieTheater", "@id": cinema, "address": {"addressLocality": "Salamanca"}},
        {
            "@type": "Movie",
            "@id": uri,
            "url": uri,
            "name": TITLE,
            "duration": "PT94M",
            "datePublished": "2026-11-02",
            "event": events,
        },
    ]
    content = json.dumps({"@graph": graph})
    visible = "".join(f"<a><time>{h}</time><small>{lang}</small></a>" for h in hours)
    return f"""<h1>{TITLE}</h1><script type="application/ld+json">{content}</script>
        <dl><dt>Título original</dt><dd>Blue Lighthouse</dd></dl>
        <section class="performances-vert"><div><time>lunes 14 DIC 2026</time></div>
        <div>{visible}</div></section>"""


def pages_for(count):
    films = [(f"ensayo-{i}", f"Ensayo {i}") for i in range(1, count + 1)]
    return {
        vd.INDEX: index(films=films),
        **{
            vd.ROOT + "/" + slug: page().replace(SLUG, slug).replace(TITLE, title)
            for slug, title in films
        },
    }


class VanDyck(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError))
        self.enterContext(patch("time.sleep"))
        self.tormes = self.enterContext(
            patch("cines.exhibidores.tucine.Guide.schedule", return_value=[])
        )
        self.info = page()
        self.pages = self.enterContext(patch.object(vd, "fetch", side_effect=self.read))
        self.raw = Mock()
        self.raw.nearby.return_value = [venue(i) for i in vd.NAMES]
        self.raw.listings.return_value = [
            entry(vd.SECOND),
            entry(vd.PRIMARY, version="VOSE", url=TICKET),
        ]
        self.app = App(source=recintos.Combined(self.raw), now=NOW)

    def read(self, url):
        if url == vd.INDEX:
            return index()
        self.assertEqual(url, vd.ROOT + "/" + SLUG)
        return self.info

    def test_group_before_limit_preserves_references_and_ticket(self):
        self.info = page(("20:10", "22:00"))
        data = self.app.find(dict(PLACE, limite=1))
        self.assertEqual(data["total_encontrado"], 2)
        (item,) = data["sesiones"]
        self.assertEqual(item["entrada"], TICKET)
        self.assertEqual(item["duracion_min"], 94)
        self.assertEqual(item["cine_id"], vd.PRIMARY)
        self.assertEqual(item["version"], "VOSE")
        self.assertEqual([x["cine_id"] for x in item["fichas_origen"]], list(vd.NAMES))
        self.assertEqual(item["fuente_sesion"], vd.ROOT + "/" + SLUG)
        self.assertNotIn("sin_confirmar", item)
        self.assertTrue(any("cuentan una vez" in s for s in data["avisos"]))
        replay = self.app.find(PLACE)
        extra = replay["sesiones"][1]
        self.assertEqual(extra["inicio"][11:16], "22:00")
        self.assertNotIn("entrada", extra)
        self.assertNotIn("fichas_origen", extra)
        self.assertEqual(self.pages.call_count, 2)
        self.assertEqual({c["id"] for c in self.app.near(PLACE)["cines"]}, {*vd.NAMES, 17103632})
        self.assertFalse(any("references" in x for x in self.raw.listings.return_value))

    def test_only_second_listing_kept_and_completed(self):
        self.raw.listings.return_value = [entry(vd.SECOND, title=TITLE + " (Blue Lighthouse)")]
        (item,) = self.app.find(dict(PLACE, formato="VOSE"))["sesiones"]
        self.assertEqual(item["cine_id"], vd.SECOND)
        self.assertNotIn("fichas_origen", item)
        self.assertEqual(item["version"], "VOSE")

    def test_missing_movie_and_empty_provider_use_only_confirmed_showings(self):
        self.raw.listings.return_value = []
        self.info = page(("20:10", "21:00"), lang="CASTELLANO").replace(
            "<dl>", "<dl><dt>Año</dt><dd>2025</dd>"
        )
        response = self.app.find(dict(PLACE, pelicula=TITLE))
        self.assertEqual(response["total_encontrado"], 2)
        for item in response["sesiones"]:
            self.assertEqual(
                (item["cine_id"], item["pelicula_id"], item["version"]),
                (vd.PRIMARY, 8221418795691504, "Castellano"),
            )
            self.assertEqual(item["fuente_sesion"], vd.ROOT + "/" + SLUG)
            self.assertFalse({"entrada", "sala", "fichas_origen", "sin_confirmar"} & item.keys())
        self.raw.listings.side_effect = OSError("sin proveedor")
        recovered = self.app.find(PLACE)
        self.assertEqual(recovered["total_encontrado"], 2)
        self.assertTrue(any("Cobertura parcial" in note for note in recovered["avisos"]))
        self.assertEqual(self.pages.call_count, 2)

    def test_film_query_does_not_change_cache_or_copy_other_rows(self):
        other = entry(173, url=TICKET, room="6")
        other_day = entry(vd.SECOND, date="2026-12-15", url=TICKET)
        rows = recintos.Rows([other, other_day])
        self.assertFalse(vd.reconcile(rows, PLACE["fecha"], "Otro título"))
        self.assertEqual(rows, [other, other_day])
        self.assertTrue(vd.reconcile(rows, PLACE["fecha"], TITLE))
        self.assertEqual(rows[:2], [other, other_day])
        self.assertEqual(len(rows), 3)
        self.assertEqual((rows[2]["original"], rows[2]["url"]), ("Blue Lighthouse", ""))
        self.assertNotIn("room", rows[2])
        self.assertFalse(vd.reconcile(recintos.Rows(), "2026-12-15"))
        self.assertEqual(self.pages.call_count, 2)

    def test_entire_movie_missing_and_another_movie_present(self):
        rows = recintos.Rows([entry(vd.PRIMARY, film_id=52, title="Distinta", room="7", url=TICKET)])
        self.assertTrue(vd.reconcile(rows, PLACE["fecha"]))
        self.assertEqual({row["title"] for row in rows}, {"Distinta", TITLE})
        fresh = next(row for row in rows if row["title"] == TITLE)
        self.assertFalse(fresh.get("room") or fresh.get("url") or fresh.get("unverified"))
        self.assertNotEqual(fresh["film_id"], 52)

    def test_partial_title_and_cold_listing_with_nineteen_movies(self):
        self.pages.side_effect = pages_for(19).__getitem__
        self.raw.listings.return_value = []
        rows = self.app.find(PLACE)
        self.assertEqual(rows["total_encontrado"], 19)
        self.assertFalse(any("parcial de Van Dyck" in message for message in rows["avisos"]))
        self.assertEqual(self.pages.call_count, 20)
        filtered = self.app.find(dict(PLACE, pelicula="SÁYO 1", limite=20))
        self.assertEqual(
            {item["pelicula"] for item in filtered["sesiones"]},
            {"Ensayo 1", *(f"Ensayo {i}" for i in range(10, 20))},
        )
        self.assertEqual(self.pages.call_count, 20)

    def test_partial_original_title_leaves_unrelated_showings_untouched(self):
        requested = entry(vd.PRIMARY, original="Blue Lighthouse", minutes=94)
        other = entry(vd.PRIMARY, film_id=86, title="Otro título")
        rows = recintos.Rows([requested, other])
        self.pages.side_effect = [index(films=[(SLUG, TITLE), ("otro-titulo", other["title"])]), page()]
        self.assertTrue(vd.reconcile(rows, PLACE["fecha"], "LÍGHT"))
        self.assertEqual(self.pages.call_count, 2)
        self.assertEqual(rows.notices, [])
        self.assertIn(other, rows)
        matched = next(r for r in rows if r["film_id"] == requested["film_id"])
        self.assertEqual(matched["source_url"], vd.ROOT + "/" + SLUG)

    def test_truncated_listing_resumes_with_cached_movies(self):
        count = vd._MAX_DETAILS + 1
        self.pages.side_effect = pages_for(count).__getitem__
        rows = recintos.Rows()
        self.assertTrue(vd.reconcile(rows, PLACE["fecha"]))
        self.assertEqual(len(rows), count - 1)
        self.assertEqual(sum("parcial de Van Dyck" in note for note in rows.notices), 1)
        self.assertEqual(self.pages.call_count, count)
        retry = recintos.Rows()
        self.assertTrue(vd.reconcile(retry, PLACE["fecha"]))
        self.assertEqual(len({r["film_id"] for r in retry}), count)
        self.assertEqual(retry.notices, [])
        self.assertEqual(self.pages.call_count, count + 1)

    def test_no_new_rows_from_sold_out_or_invalid_schedule(self):
        self.info = page(available=False)
        rows = recintos.Rows()
        self.assertFalse(vd.reconcile(rows, PLACE["fecha"]))
        self.assertEqual(rows, [])
        for html in (
            page().replace("<a>", """<a x-show="!isPast('20261214200000')">"""),
            page().replace(
                '"addressLocality": "Salamanca"', '"addressLocality": "Salamanca", "postalCode":"00000"'
            ),
            page().replace("<small>VOSE", "<small>Doblada"),
            page().replace("<dl>", "<dl><dt>Duración</dt><dd>18 min.</dd>"),
            page().replace("<a>", '<a href="https://otro.invalid/">'),
        ):
            with self.assertRaises(SchemaError):
                vd.parse_film(html, SLUG, "el faro azul")

    def test_simultaneous_official_only_versions_check_offer_codes_and_do_not_save_them(self):
        ticket = "https://vandyck.admit-one.eu/?p=tickets&perfCode="
        html = page(("20:10", "20:10")).replace(
            '"subtitleLanguage": "Castellano"', '"inLanguage": "Castellano"', 1
        )
        html = html.replace("<small>VOSE</small>", "<small>Doblada</small>", 1)
        for code in ("1001", "1002"):
            html = html.replace(
                '"offers": {"availability"', f'"offers": {{"url": "{ticket}{code}", "availability"', 1
            )
            html = html.replace("<a>", f'<a href="{ticket}{code}">', 1)
        self.info = html
        rows = recintos.Rows()
        self.assertTrue(vd.reconcile(rows, PLACE["fecha"]))
        self.assertEqual({r["version"] for r in rows}, {"VOSE", "Doblada"})
        self.assertNotIn("perfCode", str(rows))
        with self.assertRaises(SchemaError):
            vd.parse_film(html.replace("perfCode=1001", "perfCode=9999", 1), SLUG, "el faro azul")

    def test_sold_out_does_not_hide_another_offer_at_the_same_time(self):
        prefix = "https://vandyck.admit-one.eu/?p=tickets&perfCode="
        html = page(("20:10", "20:10"))
        for code in ("21", "22"):
            html = html.replace(
                '"offers": {"availability"', f'"offers": {{"url": "{prefix}{code}", "availability"', 1
            )
        html = html.replace("<a>", f'<a href="{prefix}21">', 1)
        html = html.replace(
            "<a><time>20:10</time><small>VOSE</small></a>",
            '<span class="sold-out"><time>20:10</time><small>VOSE</small><strong>AGOTADAS</strong></span>',
        )
        (event,) = vd.parse_film(html, SLUG, "el faro azul")["events"]
        self.assertEqual((event["hour"], event["version"]), ("20:10", "VOSE"))

    def test_uncertain_is_never_collapsed(self):
        for changed in (
            {"title": TITLE + " (Parte dos)"},
            {"version": "Doblada"},
            {"film_id": 64},
            {"year": 1986},
            {"year": 1986, "release": "2026-11-02"},
            {"room": "5"},
            {"url": TICKET.replace("fake", "second")},
            {"film_id": 0},
        ):
            with self.subTest(changed=changed):
                self.raw.listings.return_value[0] = entry(vd.SECOND, **changed)
                result = self.app.find(PLACE)
                self.assertEqual(result["total_encontrado"], 2)
                self.assertTrue(all(x.get("posible_duplicado") for x in result["sesiones"]))
                self.assertTrue(any("Posibles duplicados" in s for s in result["avisos"]))
                self.assertTrue(all("fichas_origen" not in x for x in result["sesiones"]))

    def test_version_equivalence(self):
        self.raw.listings.return_value[0]["version"] = "V.O.S.E."
        self.assertEqual(self.app.find(dict(PLACE, formato="VOSE"))["total_encontrado"], 1)

    def test_duration_warning_only_when_confirmed_values_differ(self):
        for minutes, expected in ((92, 1), (94, 0), (0, 0)):
            with self.subTest(minutes=minutes):
                for row in self.raw.listings.return_value:
                    row["minutes"] = minutes
                result = self.app.find(PLACE)
                self.assertEqual(result["sesiones"][0]["duracion_min"], 94)
                self.assertEqual(sum("difiere de la cartelera" in x for x in result["avisos"]), expected)

    def test_only_one_route_per_confirmed_pair(self):
        self.app.services = Mock()
        self.app.services.travel.return_value = (15, 20)
        q = dict(fecha=PLACE["fecha"], coords="40.965505,-5.663629", modo="pie", antelacion=10)
        response = ranking.plan(self.app, q)
        self.app.services.travel.assert_called_once()
        (option,) = response["sesiones"]
        self.assertEqual(option["salir"][11:16], "19:45")
        self.assertEqual(option["llegar_antes_de"][11:16], "20:00")
        self.assertTrue(any("Confirma la entrada" in msg for msg in response["avisos"]))

    def test_more_than_one_official_showing(self):
        self.info = page(("20:10", "20:10"))
        self.assertEqual(self.app.find(PLACE)["total_encontrado"], 2)

    def test_simultaneous_versions_are_distinct_and_keep_only_exact_tickets(self):
        self.info = (
            page(("20:10", "20:10"))
            .replace('"subtitleLanguage": "Castellano"', '"inLanguage": "Castellano"', 1)
            .replace("<small>VOSE</small>", "<small>Doblada</small>", 1)
        )
        self.raw.listings.return_value[0]["url"] = TICKET.replace("fake", "unspecified")
        items = self.app.find(PLACE)["sesiones"]
        self.assertEqual(len(items), 2)
        self.assertEqual(
            {x["version"]: x.get("entrada") for x in items}, {"Doblada": None, "VOSE": TICKET}
        )
        self.assertFalse(any(x.get("fichas_origen") or x.get("sin_confirmar") for x in items))

    def test_other_date_or_stale_session(self):
        self.info = page(("19:00",))
        result = self.app.find(PLACE)
        self.assertEqual(len(result["sesiones"]), 3)
        self.assertNotIn("sin_confirmar", result["sesiones"][0])
        self.assertTrue(result["sesiones"][1]["sin_confirmar"])
        self.assertFalse(any("fichas_origen" in x for x in result["sesiones"]))

    def test_bad_ids_and_times_do_not_confirm_any_pairs(self):
        for item in self.raw.listings.return_value:
            item["film_id"] = -1
        self.assertEqual(self.app.find(PLACE)["total_encontrado"], 2)
        for clock in ("20:10:01", "20:10bad"):
            self.raw.listings.return_value = [entry(vd.PRIMARY), entry(vd.SECOND, hour=clock)]
            items = self.app.find(PLACE)["sesiones"]
            self.assertEqual(len(items), 2 if clock.endswith("01") else 1)
            self.assertFalse(any("fichas_origen" in item for item in items))
            self.assertEqual(items[0]["inicio"][11:19], "20:10:00")
            self.assertEqual(items[0]["cine_id"], vd.PRIMARY)

    def test_incomplete_page_does_not_affect_other_films(self):
        other = index().replace(SLUG, "historia").replace(TITLE, "Historia")
        link = other[other.index("<li>") : other.index("</li>") + 5]
        self.pages.side_effect = [index().replace("<li>", link + "<li>"), "<html></html>", page()]
        self.raw.listings.return_value[:0] = [
            entry(ident, film_id=35, title="Historia") for ident in vd.NAMES
        ]
        for _ in range(2):
            items = self.app.find(PLACE)["sesiones"]
            self.assertEqual(len(items), 3)
            self.assertEqual([x["pelicula"] for x in items if x.get("fichas_origen")], [TITLE])
        self.assertEqual(self.pages.call_count, 3)

    def test_no_invented_sale(self):
        self.info = page(("20:10", "22:00"), available=False)
        result = self.app.find(PLACE)
        self.assertEqual(result["total_encontrado"], 2)
        self.assertTrue(all(x["sin_confirmar"] for x in result["sesiones"]))

    def test_domain_and_structure(self):
        for link in ("//otro.invalid/pelicula", "https://otro.invalid/titulo", "../cine", "x?token=1"):
            with self.assertRaises(SchemaError):
                vd.parse_index(index(link))
        for html in (
            page().replace("#cinema", "#otro", 1),
            page().replace("lunes 14", "domingo 13"),
            page().replace("+01:00", "+02:00"),
            page().replace("<time>20:10", "<time>20:12"),
            page().replace("ScreeningEvent", "Event"),
            page().replace("Castellano", "otro"),
            page().replace("Salamanca", "Valladolid"),
            "<html></html>",
        ):
            with self.assertRaises(SchemaError):
                vd.parse_film(html, SLUG, "el faro azul")

    def test_quota_no_dropping_and_no_repeat(self):
        self.pages.side_effect = RetryLater(429, "900")
        for _ in range(2):
            r = self.app.find(dict(PLACE, limite=1))
            self.assertEqual(r["total_encontrado"], 2)
            self.assertTrue(r["sesiones"][0]["posible_duplicado"])
        self.pages.assert_called_once_with(vd.INDEX)

    def test_third_venue_single_filter_and_releases(self):
        third = dict(
            venue(vd.SECOND),
            id=17103632,
            nombre="Van Dyck Tormes",
            localidad_nombre="Tormes",
            codigo_postal="37900",
            direccion="C.C. El Tormes",
        )
        self.raw.nearby.return_value.append(third)
        self.raw.listings.return_value.append(entry(third["id"]))
        self.tormes.return_value = [entry(third["id"], film_id=67)]
        data = self.app.find(dict(PLACE, cine="7_10"))
        self.assertEqual(data["total_encontrado"], 1)
        self.assertEqual(data["sesiones"][0]["cine_id"], vd.SECOND)
        self.app.find(dict(PLACE, estrenos=True))
        self.pages.assert_not_called()
        result = self.app.find(PLACE)
        self.assertEqual({s["cine_id"] for s in result["sesiones"]}, {vd.PRIMARY, third["id"]})
        local = [s for s in result["sesiones"] if s["cine_id"] == third["id"]]
        self.assertEqual([(s["cine"], s["pelicula_id"]) for s in local], [("OCINE Tormes", 67)])
        # El tercer cine viene de una guía, sin verificación de este pase.
        self.assertTrue(local[0]["sin_confirmar"])
        self.assertNotIn("entrada", local[0])
        self.assertTrue(
            all("sin_confirmar" not in s for s in result["sesiones"] if s["cine_id"] == vd.PRIMARY)
        )
        self.assertFalse(vd.applies([venue(vd.PRIMARY), dict(venue(vd.SECOND), nombre="Otro cine")]))

    def test_cli_and_mcp_contract(self):
        responses = {
            "buscar_sesiones": self.app.find(PLACE),
            "plan_movie": ranking.plan(self.app, PLACE),
            "compare_sessions": ranking.plan(self.app, PLACE, compare=True),
            "get_ticket_link": catalogo.ticket(self.app, dict(PLACE, pelicula=TITLE, hora="20:10")),
        }
        contract = json.loads(files("cines").joinpath("tools.json").read_text(encoding="utf-8"))
        for tool in contract["tools"]:
            if (data := responses.get(tool["name"])) is not None:
                jsonschema.validate(data, tool["outputSchema"])
                self.assertEqual(len(data["sesiones"][0]["fichas_origen"]), 2)
        output = io.StringIO()
        with redirect_stdout(output):
            cli.render(responses["buscar_sesiones"])
        self.assertIn("2 fichas, 1 pase confirmado", output.getvalue())
        self.assertEqual(responses["get_ticket_link"]["entrada"], TICKET)
