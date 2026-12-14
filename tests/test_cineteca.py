"""Agenda y fichas ficticias de Cineteca Madrid, sin red ni enlaces de compra."""

import json
import os
import unittest
from datetime import date
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cines import programacion
from cines.errors import SchemaError
from cines.exhibidores import cineteca as cine
from cines.exhibidores.util import RetryLater

START = date(2026, 12, 31)
LAST = date(2027, 1, 2)
PAGE = cine.ROOT + "programacion/"
SITE = """<script type="application/ld+json">{"@context":"https://schema.org",
"@graph":[{"@type":"WebSite","alternateName":"Cineteca Madrid",
"url":"https://www.cinetecamadrid.com/"}]}</script>"""
LENGTH = """<div class="field field-name-field-duration"><span>(85')</span></div>"""


def card(slug="bruma", title="Bruma + Nubes"):
    link = f'<a href="/programacion/{slug}">'
    return f"""<div class="views-row">
    <div class="field field-name-field-outstanding-image">{link}<img></a></div>
    <div class="field field-name-node-title"><h2 class="title">{link}{title}</a></h2></div>
    {LENGTH}
    <div class="field field--name-field-dias-de-proyeccion">
      <div><strong>Diciembre</strong>: Jue-31 (19:30)</div>
      <div><strong>Enero</strong>: Sáb-2 (20:00)</div>
    </div></div>"""


def index(*cards):
    return (
        SITE
        + '<title>Programación | Cineteca</title><div class="view-id-schedule">'
        + "".join(cards)
        + "</div>"
    )


def detail(slug="bruma", title="Bruma + Nubes", room="Sala Borau"):
    url = PAGE + slug
    event = {
        "@context": "https://schema.org",
        "@type": "VisualArtsEvent",
        "url": url,
        "name": title,
        "organizer": {"url": cine.ROOT},
        "startDate": "2026-12-31T19:30:00+0100",
        "endDate": "2027-01-02T20:00:00+0100",
        "location": {
            "name": "Cineteca Madrid",
            "address": {
                "streetAddress": "Plaza de Legazpi, 8",
                "addressLocality": "Madrid",
                "postalCode": "28045",
                "addressCountry": "ES",
            },
        },
    }
    meta = {
        "entityBundle": "activity",
        "primaryCategory": "programacion",
        "subCategory1": slug,
        "entityTaxonomy": {"category_md": {"452": "Cine"}, "area": {"401": "Sala Azcona", "402": room}},
    }

    def show(month, day, hour, where):
        return f"""<h2 class="sb-sessions__date-month">{month}</h2>
        <h4 class="sb-sessions__date-day">{day}</h4>
        <ul class="sb-sessions__date-hours">
          <li class="sb-sessions__date-hours-hour">{hour} h</li>
          <li class="sb-sessions__date-hours-space">{where}</li>
        </ul>"""

    return (
        SITE
        + f"""<link rel="canonical" href="{url}">
    <script type="application/ld+json">{json.dumps(event)}</script>
    <script>window.dataLayer.push({json.dumps(meta)});</script>
    <div class="node node--type-aviso node--view-mode-full">Aviso</div>
    <div class="node node--type-activity node--view-mode-full">
    <div class="field field-name-node-title"><h2 class="title">{title}</h2></div>
    {LENGTH}
    <div class="field field--name-field-director">Ana Ruiz</div>
    <div class="field field-name-field-language"><div>Idioma:</div> V.O.S.E.I.</div>
    <div class="field field-name-field-format"><div>Formato:</div> DCP</div>
    <div class="sb-sessions__items">{show("Diciembre", "Jueves 31", "19:30", room)}
    {show("Enero", "Sábado 2", "20:00", "Sala Azcona")}</div>
    <a href="https://invalid.invalid/venta">Comprar entradas</a></div>
    <div class="view-related">{card("otra", "Otra película")}</div>"""
    )


class CinetecaTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home))
        self.clock = self.enterContext(patch.object(cine, "time"))
        self.clock.monotonic.return_value = 5
        self.pages = {cine.HOME: index(card()), PAGE + "bruma": detail()}
        self.fetch = self.enterContext(patch.object(cine, "fetch", side_effect=self.pages.__getitem__))

    def test_solo_fechas_explicitas_un_pase_doble_y_cache_compartida(self):
        self.assertEqual(cine.schedule(START, date(2027, 1, 1)), [])
        self.fetch.assert_called_once_with(cine.HOME)
        rows = cine.schedule(START, START) + cine.schedule(START, LAST)
        self.assertEqual(
            [(r["date"], r["hour"], r["room"]) for r in rows],
            [("2026-12-31", "19:30:00", "Sala Borau"), ("2027-01-02", "20:00:00", "Sala Azcona")],
        )
        self.assertEqual(self.fetch.call_count, 2)
        for r in rows:
            self.assertEqual(
                (r["title"], r["film_id"], r["year"], r["minutes"], r["version"]),
                ("Bruma + Nubes", 8227620230872312, 0, 85, "V.O.S.E.I."),
            )
            self.assertEqual(
                (r["film_page"], r["duration_source"], r["url"]), (PAGE + "bruma", PAGE + "bruma", "")
            )
        self.assertIn("Información obtenida del Sitio Web. Cineteca Madrid", cine.NOTICE)
        self.assertIn("CC BY 4.0", cine.NOTICE)

    def test_simultaneas_en_salas_distintas_y_descargas_espaciadas(self):
        self.pages[cine.HOME] = index(card(), card(), card("luna", "Luna"))
        self.pages[PAGE + "luna"] = detail("luna", "Luna", "Sala Plató")
        rows = cine.schedule(START, START)
        self.assertEqual([r["room"] for r in rows], ["Sala Borau", "Sala Plató"])
        self.assertEqual(self.fetch.call_count, 3)
        self.assertEqual([c.args for c in self.clock.sleep.call_args_list], [(1,), (1,)])

    def test_programacion_del_recinto_filtrada_y_con_fuente(self):
        site = cine.registro.venues()[1]["es-madrid-cineteca"]
        notices = []
        rows = programacion.programmed(site, site["id"], START.isoformat(), "Nubes", notices)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["cinema_id"], rows[0]["source_url"]), (2000000003, cine.HOME))
        self.assertIn(cine.NOTICE, notices)
        self.assertEqual(programacion.programmed(site, site["id"], START.isoformat(), "Luna", []), [])
        self.assertEqual(self.fetch.call_count, 2)

    def test_no_anuncia_charlas_privadas_musica_ni_cancelaciones(self):
        self.pages[cine.HOME] = index(
            card("foro", "Mesa redonda"),
            card("club", "Solo para socios"),
            card("voz", "Sesión de escucha"),
            card("baja", "Cancelado"),
            card().replace(LENGTH, ""),
        )
        self.assertEqual(cine.schedule(START, START), [])
        self.fetch.assert_called_once_with(cine.HOME)
        item = cine.parse_index(index(card()))[0]
        for a, b in [
            ('"452": "Cine"', '"455": "Música"'),
            ("Ana Ruiz", "Solo socios"),
            ('"name": "Bruma', '"eventStatus": "https://schema.org/EventCancelled", "name": "Bruma'),
        ]:
            self.assertEqual(cine.parse_details(detail().replace(a, b), item), [])

    def test_rechaza_enlaces_ajenos_y_fechas_incompletas(self):
        for a, b in [
            ("/programacion/bruma", "//otro.es/x"),
            ("bruma", "../cine"),
            ("bruma", "cine?otro"),
            ("Jue-31 (19:30)", "Jue-31 (19:30"),
            ("Sáb-2 (20:00)", "Sáb-2 (26:00)"),
        ]:
            with self.subTest(b=b), self.assertRaises(SchemaError):
                cine.parse_index(index(card().replace(a, b)))

    def test_no_inventa_horas_a_partir_del_intervalo_o_de_otra_ficha(self):
        item = cine.parse_index(index(card()))[0]
        for a, b in [
            ("28045", "28044"),
            ("Plaza de Legazpi", "Calle Otra"),
            ("Sala Borau", "Vestíbulo"),
            ("Sábado 2", "Domingo 2"),
            ("+0100", "+0200"),
            ("19:30 h", "19:31 h"),
            ("2027-01-02", "2028-01-02"),
            ("(85')", "(88')"),
            ("bruma", "otra"),
        ]:
            with self.subTest(b=b), self.assertRaises(SchemaError):
                cine.parse_details(detail().replace(a, b), item)
        item["slots"][0][-1] = "18:30"
        with self.assertRaises(SchemaError):
            cine.parse_details(detail(), item)

    def test_limite_de_cuatro_fichas_y_fallo_parcial(self):
        self.pages[cine.HOME] = index(*(card(f"x-{n}", f"X {n}") for n in range(5)))
        self.pages.update({PAGE + f"x-{n}": detail(f"x-{n}", f"X {n}") for n in range(5)})
        self.pages[PAGE + "x-1"] = "<html>La ficha está incompleta</html>"
        self.assertEqual([r["title"] for r in cine.schedule(START, START)], ["X 0", "X 2", "X 3"])
        self.assertEqual(self.fetch.call_count, 5)

    def test_descarta_horas_inexistentes_y_repetidas_en_madrid(self):
        for month, name, day, before, after in [
            (3, "Marzo", 29, "+0100", "+0200"),
            (10, "Octubre", 25, "+0200", "+0100"),
        ]:
            html = (
                detail()
                .replace("2026-12-31T19:30:00+0100", f"2026-{month:02}-{day}T01:30:00{before}")
                .replace("2027-01-02T20:00:00+0100", f"2026-{month:02}-{day + 1}T20:00:00{after}")
                .replace("Diciembre", name)
                .replace("Enero", name)
                .replace("Jueves 31", f"Domingo {day}")
                .replace("Sábado 2", f"Lunes {day + 1}")
                .replace("19:30 h", "01:30 h")
            )
            item = cine.parse_index(index(card()))[0]
            item["slots"] = [[month, day, "dom", "01:30"], [month, day + 1, "lun", "20:00"]]
            self.assertEqual(len(cine.parse_details(html, item)), 2)
            item["slots"][0][-1] = "02:30"
            with self.subTest(month=month), self.assertRaises(SchemaError):
                cine.parse_details(html.replace("01:30", "02:30"), item)

    def test_respeta_pausa_de_la_fuente(self):
        self.fetch.side_effect = [index(card(), card("luna", "Luna")), RetryLater(429, "120")]
        with self.assertRaises(cine.registro.Unavailable):
            cine.schedule(START, START)
        self.assertEqual(self.fetch.call_count, 2)
