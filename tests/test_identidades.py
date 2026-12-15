"""Regresiones de cambios de operador, cierres y sesiones en Santa Marta."""

import json
import os
import unittest
from datetime import UTC, date, datetime
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from cines import catalogo, identidades, programacion, recintos, registro
from cines.app import App
from cines.errors import SchemaError
from cines.exhibidores import tucine

SITE = registro.venues()[1]["cc-17103632"]
HOME = SITE["fuente_pases"]

DAY = date(2026, 12, 14)
QUERY = {"ciudad": "Salamanca", "fecha": DAY.isoformat()}


def venue(ident, **overrides):
    record = identidades.rules()[ident]
    return {
        "id": ident,
        "recinto_id": f"cc-{ident}",
        "nombre": record["nombre"],
        "localidad_nombre": record["localidad"],
        "direccion": "C.C. El Tormes",
        "codigo_postal": "37900",
        "distancia_km": 2.0,
    } | overrides


def schedule():
    graph = {
        "@type": "MovieTheater",
        "@id": HOME + "#theater",
        "url": HOME,
        "name": "Ocine Tormes",
        "address": {
            "addressCountry": "ES",
            "streetAddress": "Centro Comercial El Tormes, 37900",
            "addressLocality": "Santa Marta de Tormes",
        },
    }
    return f"""
    <link rel="canonical" href="{HOME}">
    <script type="application/ld+json">{json.dumps({"@graph": [graph]})}</script>
    <h1><span class="page__title-em">Ocine Tormes</span></h1>
    <div class="day-panel" data-day-panel="2026-12-14">
      <h3 class="day-panel__heading">Lunes 14/12/2026</h3>
      <article class="show-block">
        <h3 class="show-block__title"><a href="/pelicula/123-faro/">Faro</a></h3>
        <div class="show-variant"><span class="show-variant__label">VOSE</span>
        <ul class="show-times"><li>
        <button class="time-chip" datetime="2026-12-14T20:20:00+01:00">20:20</button>
        </li></ul></div>
      </article>
    </div>"""


class ChangedNames(unittest.TestCase):
    def setUp(self):
        profile = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=profile))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError))
        self.remote = Mock()
        self.remote.nearby.return_value = [venue(17103632)]
        self.source = recintos.Combined(self.remote)
        self.app = App(source=self.source, now=datetime(2026, 12, 13, 17, tzinfo=UTC))

    def test_one_cinema_with_old_or_new_name(self):
        for origin in ("Santa Marta de Tormes", "Salamanca"):
            (cinema,) = self.app.near({"ciudad": origin})["cines"]
            self.assertEqual(cinema["nombre"], "OCINE Tormes")
            self.assertEqual(cinema["localidad_nombre"], "Santa Marta de Tormes")
            self.assertEqual(cinema["recinto_id"], "cc-17103632")
            for name in ("Van Dyck Tormes", "O Cine Tormes", "OCINE", "tormes"):
                self.assertTrue(recintos.selected({"cine": name}, cinema))
            for name in ("Van Dyck", "Dyck", "Van Dyck 7_10"):
                self.assertFalse(recintos.selected({"cine": name}, cinema))
        self.assertEqual(self.app.near({"ciudad": "Salamanca", "radio": 1})["cines"], [])
        self.remote.nearby.side_effect = RuntimeError
        self.assertEqual(len(self.app.near(QUERY)["cines"]), 1)

    def test_version_contrastada_solo_para_el_pase_que_sigue_publicado(self):
        clock = self.enterContext(patch("cines.programacion.datetime", wraps=datetime))
        clock.now.return_value = datetime(2026, 12, 14, 8, tzinfo=UTC)
        page = (
            schedule()
            .replace("123-faro", "2026-dune-parte-tres")
            .replace(">Faro<", ">Dune: Parte tres<")
            .replace("14/12/2026", "15/12/2026")
            .replace("2026-12-14", "2026-12-15")
            .replace("Lunes", "Martes")
            .replace("20:20", "19:15")
            .replace("VOSE", "Sesiones")
            .replace('class="time-chip"', 'class="time-chip" data-showtime-id="1167314"')
        )
        with patch.object(tucine, "fetch", return_value=page):
            result = self.app.find(dict(QUERY, cine="OCINE", fecha="2026-12-15", formato="VOSE"))
            (row,) = result["sesiones"]
            self.assertEqual(row["version"], "VOSE · 2D")
            self.assertEqual(row["sala"], "8")
            self.assertEqual(row["fuente_sesion"], HOME)
            self.assertEqual(row["fuente_version"], "https://ocinetormes.es/pelicula/10771")
            self.assertEqual(row["version_comprobada_en"], "2026-12-15T09:06:54Z")
            self.assertNotIn("entrada", row)
            self.assertEqual(
                self.app.find(dict(QUERY, cine="OCINE", fecha="2026-12-18"))["sesiones"], []
            )
        original = tucine.parse_schedule(page, DAY, SITE)[0]
        for venue, change in (
            (1, {}),
            (SITE["id"], {"date": "2026-12-16"}),
            (SITE["id"], {"hour": "19:16:00"}),
            (SITE["id"], {"guide_event": "1167313"}),
            (SITE["id"], {"slug": "12-dune"}),
            (SITE["id"], {"title": "Dune II"}),
            (SITE["id"], {"version": "Doblada"}),
            (SITE["id"], {"room": "9"}),
        ):
            item = original | change
            tucine.enrich(item, venue)
            self.assertNotIn("version_source", item)
            self.assertNotIn("VOSE", item.get("version", ""))

    def test_no_fuzzy_lookup_for_santa_marta_or_previous_owner(self):
        clock = self.enterContext(patch("cines.programacion.datetime", wraps=datetime))
        clock.now.return_value = datetime(2026, 12, 14, 8, tzinfo=UTC)
        self.enterContext(patch("time.sleep"))
        with (
            patch.object(tucine, "fetch", return_value=schedule()) as read,
            patch.object(tucine, "details", return_value={"minutes": 101}),
        ):
            results = self.app.find(dict(QUERY, cine="Van Dyck Tormes"))
            (row,) = results["sesiones"]
            self.assertEqual(row["cine_id"], 17103632)
            self.assertEqual(row["fuente_sesion"], HOME)
            self.assertEqual(row["fin_estimado"][11:16], "22:16")
            self.assertEqual(row["version"], "VOSE")
            self.assertNotIn("entrada", row)
            self.assertEqual(self.app.find(dict(QUERY, cine="Van Dyck"))["sesiones"], [])
            self.assertEqual(
                catalogo.cinema(self.app, dict(QUERY, cine="O Cine"))["sesiones_publicadas"], 1
            )
            read.assert_called_once_with(HOME)
            self.remote.listings.assert_not_called()
            self.assertEqual(self.app.find(dict(QUERY, estrenos=True))["sesiones"], [])

    def test_other_ids_from_a_different_city_are_never_imported(self):
        source = self.source.for_cinemas([{"localidad_nombre": "Tormes", "id": 99}])
        self.remote.listings.return_value = [{"cinema_id": 33209}, {"cinema_id": 99}]
        self.assertEqual(source.listings("Tormes", str(DAY)), [{"cinema_id": 99}])

    def test_degraded_source_is_not_a_confirmed_closure(self):
        with patch.object(tucine.Guide, "schedule", side_effect=SchemaError()):
            data = catalogo.cinema(self.app, dict(QUERY, cine="OCINE"))
            self.assertNotIn("sesiones_publicadas", data)
            self.assertTrue(any("ocinetormes.es" in msg for msg in data["avisos"]))

    def test_address_id_name_and_city_are_required(self):
        old = venue(171, direccion="C/ Salvador Espriu", codigo_postal="08005")
        self.assertEqual(list(identidades.apply([old], [])), [])
        for field, value in (
            ("id", 170),
            ("nombre", "Cine nuevo"),
            ("localidad_nombre", "Granada"),
            ("direccion", "Otra calle"),
            ("codigo_postal", "08001"),
        ):
            changed = old | {field: value}
            self.assertEqual(list(identidades.apply([changed], [])), [changed])

    def test_old_ticket_id_never_replaces_new_one(self):
        both = [
            venue(i, direccion="C/ de Potosí, 2", codigo_postal="08030") for i in [2617728, 40771368]
        ]
        for order in (both, both[::-1]):
            (current,) = list(identidades.apply(order, []))
            self.assertEqual(current["id"], 40771368)
            self.assertTrue(recintos.selected({"cine": "Cinesa La Maquinista"}, current))
            self.assertFalse(recintos.selected({"cine": "Cinesa"}, current))
        self.assertEqual(list(identidades.apply(both[:1], [])), [])

    def test_abella_and_loranca_require_the_verified_address(self):
        closed = dict(
            id=654,
            nombre="Abella Cines",
            localidad_nombre="Lugo",
            direccion="Rúa Orquidea,",
            codigo_postal="27001",
        )
        luxe = dict(
            id=2626342,
            nombre="Cinesa Plaza Loranca 2",
            localidad_nombre="Fuenlabrada",
            direccion="Av. de Pablo Iglesias, 17",
            codigo_postal="28942",
        )
        notices = []
        rows = list(identidades.apply([closed, luxe], notices))
        self.assertEqual(len(rows), 1)
        self.assertTrue(notices)
        self.assertEqual(rows[0]["nombre"], "Cinesa LUXE Plaza Loranca 2")
        self.assertEqual(rows[0]["url_cartelera"], "https://www.cinesa.es/cines/plaza-loranca-2/")
        for row in (closed, luxe):
            moved = dict(row, direccion="Otra dirección")
            self.assertEqual(list(identidades.apply([moved], [])), [moved])

    def test_integrity(self):
        rules = identidades.rules()
        for ident, rule in rules.items():
            self.assertRegex(rule["huella"], "^[a-f0-9]{16}$")
            self.assertTrue(rule["fuente"].startswith("https://"))
            self.assertEqual(len({"actual", "sucesor", "retirada"} & rule.keys()), 1)
            if "sucesor" in rule:
                self.assertIn("actual", rules[rule["sucesor"]])
                self.assertNotEqual(rule["sucesor"], ident)
            if "url_cartelera" in rule:
                self.assertTrue(rule["url_cartelera"].startswith("https://"))

    def test_corrected_locality_preserves_original_sessions(self):
        source = venue(33212, direccion="Calle Enrique Gran", codigo_postal="39600")
        (corrected,) = list(identidades.apply([source], []))
        self.assertEqual(corrected["localidad_nombre"], "Maliaño")
        self.assertEqual(recintos.query_city(corrected), "Santander")
        self.assertEqual(recintos.query_city(corrected | {"direccion": "Otro local"}), "Maliaño")
        self.assertEqual(source["localidad_nombre"], "Santander")

    def test_audit_flags_reopening_and_changed_address_without_modifying_rules(self):
        from scripts.auditar_identidades import audit, compare

        old = venue(171, direccion="C/ Salvador Espriu", codigo_postal="08005")
        self.assertEqual(compare([old], []), [])
        self.remote.nearby.return_value = [old]
        self.remote.listings.return_value = [{"cinema_id": 171}]
        report = audit("Barcelona", str(DAY), self.remote)
        self.assertEqual(
            report["revisar"], [{"cine_id": 171, "motivo": "ficha retirada con pases publicados"}]
        )
        changed = old | {"direccion": "Otro local"}
        self.assertEqual(len(compare([changed], [])), 1)
        self.assertTrue(identidades.rules()[171]["retirada"])
        self.assertEqual(len(compare([changed, changed | {"id": 9999}], [])), 3)

    def test_sevilla_preserves_reopened_venue_and_new_address(self):
        self.remote.nearby.return_value = [
            dict(venue(628, direccion="Glorieta Palacio de Congresos, 1", codigo_postal="41020")),
            dict(
                id=72,
                nombre="Cine Cervantes",
                localidad_nombre="Sevilla",
                direccion="C/ Amor de Dios, 33",
                codigo_postal="41002",
                distancia_km=0.8,
            ),
        ]
        cines = self.app.near({"ciudad": "Sevilla"})["cines"]
        self.assertEqual({c["id"] for c in cines}, {72, 73512434})
        axion = next(c for c in cines if c["id"] == 73512434)
        self.assertTrue(recintos.selected({"cine": "Aleste Plaza"}, axion))
        self.assertFalse(recintos.selected({"cine": "Cine Zona Este"}, axion))


class TormesSource(unittest.TestCase):
    def test_misma_cache_avisa_de_la_fecha_y_solo_enlaza_el_titulo_correcto(self):
        records = [{"date": "2026-12-21"}, {"date": "2026-12-15"}]
        cinemas = SITE["url_cartelera"]
        movie = "https://ocinetormes.es/pelicula/10771"
        with patch.object(programacion, "_read", return_value=(records, 1)):
            for film, target in (
                ("Dune", movie),
                ("Dune: Parte tres", movie),
                ("Dune II", cinemas),
                ("du", cinemas),
                ("", cinemas),
            ):
                notices = []
                result = programacion.programmed(SITE, SITE["id"], "2026-12-22", film, notices)
                self.assertEqual(result, [])
                self.assertEqual(len(notices), 1)
                self.assertIn("el 2026-12-22", notices[0])
                self.assertIn("último día con pases en esa guía es el 2026-12-21", notices[0])
                self.assertTrue(notices[0].endswith(target), notices[0])

    def test_el_ultimo_dia_tambien_exige_identificador_y_minuto(self):
        original = dict(
            date="2026-12-21",
            slug="2026-dune-parte-tres",
            title="Dune: Parte tres",
            hour="16:00:00",
            guide_event="1218207",
            version="",
        )
        for change in ({}, {"date": "2026-12-22"}, {"guide_event": "1218209"}):
            item = original | change
            tucine.enrich(item, SITE["id"])
            if change:
                self.assertNotIn("room", item)
                self.assertNotIn("version_source", item)
            else:
                self.assertEqual((item["room"], item["version"]), ("9", "2D"))

    def test_spanish_title_requires_exact_guide_identifier_and_name(self):
        film = {"title": "A Mouse Hunt for Christmas", "slug": "3893-a-mouse-hunt-for-christmas"}
        translated = film.copy()
        tucine.Guide.normalize(translated)
        self.assertEqual(translated["title"], "Ratones al ataque: Operación Navidad")
        self.assertEqual(translated["original"], film["title"])
        self.assertEqual(translated["minutes"], 80)
        for change in ({"slug": "1-a-mouse-hunt-for-christmas"}, {"title": "Secuela"}):
            different = film | change
            tucine.Guide.normalize(different)
            self.assertEqual(different, film | change)

    def test_invalid_page_cannot_supply_a_time(self):
        for old, new in [
            ("Santa Marta de Tormes", "Blanes"),
            ("37900", "00000"),
            ("Ocine Tormes", "Otro cine"),
            ("1893-ocine-tormes", "otra-ficha"),
            ("14/12/2026", "14/12/2027"),
            ("20:20</button>", "20:30</button>"),
            ("+01:00", "+02:00"),
            ("14T20:", "15T20:"),
            ("/pelicula/123-faro/", "//example.org/123-faro/"),
            ("time-chip", "unknown"),
            ("day-panel", "unrecognized"),
        ]:
            with self.subTest(old=old), self.assertRaises(SchemaError):
                tucine.parse_schedule(schedule().replace(old, new), DAY, SITE)

    def test_duration_from_the_same_page_only(self):
        url = tucine.FILMS + "123-faro/"
        movie = {"@id": url + "#movie", "url": url, "@type": "Movie", "duration": "PT123M"}
        html = (
            f'<link rel="canonical" href="{url}"><script type="application/ld+json">'
            + json.dumps({"@graph": [movie]})
            + "</script>"
        )
        with patch.object(tucine, "fetch", return_value=html) as fetch:
            self.assertEqual(tucine.details("123-faro")["minutes"], 123)
            with self.assertRaises(SchemaError):
                tucine.details("//otro.servidor")
            fetch.assert_called_once_with(url)
            with self.assertRaises(SchemaError):
                tucine.details("124-faro")
