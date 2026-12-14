"""Dos páginas ficticias para verificar fechas, títulos y procedencia sin red."""

import json
import os
import unittest
from datetime import UTC, datetime
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cines.errors import SchemaError
from cines.exhibidores import independientes as sites
from cines.recintos import Rows

NOW = datetime(2027, 1, 18, 11, tzinfo=UTC)
TODAY = NOW.date()
JUVENTUD = dict(
    id=698,
    nombre="Cine Juventud Ciudad Rodrigo",
    localidad_nombre="Ciudad Rodrigo",
    direccion="Travesia Campo San Vicente",
    codigo_postal="37500",
)
JACA = dict(
    id=16938825,
    nombre="Palacio de Congresos de Jaca",
    localidad_nombre="Jaca",
    direccion="Avenida Juan XXIII 17",
    codigo_postal="22700",
)
HOME = "https://cinejuventud.com/"
CINE = "https://congresosjaca.es/programas/cine-en-jaca/"
LINES = "Martes 19 enero, 11:10h\r\nJueves 21 de enero, 13h (VOSE)\r\nViernes 22 enero, 14:25h"


def juventud():
    return f"""<title>Cine Juventud | Tu cine en Ciudad Rodrigo</title>
        <link rel="canonical" href="{HOME}"><h3>Cartelera del 16 al 18 de enero</h3>
        <div class="vc_hidden-lg vc_hidden-xs"><div class="wpb_column">
        <div class="qode-accordion-holder"><h4>Horarios</h4>
        <div class="qode-accordion-content"><h3>Lu 10:00</h3></div></div></div></div>
        <div class="wpb_column"><img class="vc_single_image-img" src="{HOME}wp-content/uploads/2027/01/viento-azul-200x300-1.jpg"
        alt="viento-azul-200x300" title="viento-azul-200x300" width="200" height="300">
        <div class="qode-accordion-holder"><h4>HORARIOS</h4>
        <div class="qode-accordion-content"><h3>Sá 10:00</h3><h3>Lu 11:40-13:25</h3></div></div></div>
        <footer>Cine Juventud Travesía Campo de San Vicente 37500 Ciudad Rodrigo – Salamanca</footer>"""


def evento(lines):
    return {
        "@type": "Event",
        "name": "CINE «Bajo la ola»",
        "description": lines,
        "url": "https://congresosjaca.es/evento/cine-bajo-la-ola/",
        "startDate": "2027-01-19T11:10:00+00:00",
        "endDate": "2027-01-22T14:25:00+00:00",
        "eventStatus": "https://schema.org/EventScheduled",
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "location": {
            "name": "Palacio de Congresos de Jaca",
            "address": {
                "streetAddress": "Av. Juan XXIII, 17",
                "addressLocality": "Jaca",
                "postalCode": "22700",
                "addressCountry": "España",
            },
        },
    }


INFANTIL = {
    **evento("CINE INFANTIL"),
    "name": "CINE «Bosque azul»",
    "url": "https://congresosjaca.es/evento/cine-bosque-azul/",
    "image": "https://congresosjaca.es/wp-content/uploads/2027/01/bosque.jpg",
    "startDate": "2027-01-19T18:15:00+00:00",
    "endDate": "2027-01-22T18:15:00+00:00",
}


def jaca(lines=LINES, *, infantil=False):
    event = evento(lines)
    schema = {"@context": "https://schema.org", "@graph": [event]}
    extra = ""
    if infantil:
        schema["@graph"].append(INFANTIL)
        extra = f"""<article class="act-post" id="event_article_45">
        <h3 class="entry-title"><a href="{INFANTIL["url"]}">{INFANTIL["name"]}</a></h3>
        <img src="{INFANTIL["image"]}"><span class="decm_date">Ene 19 - 22, 2027</span>
        <span class="decm_time">18:15 - 18:15</span><span class="decm_venue">Palacio de Congresos de Jaca</span>
        <p class="ecs-excerpt">CINE INFANTIL</p></article>"""
    return f"""<title>Cine en Jaca | Palacio de Congresos y Exposiciones de Jaca</title>
        <link rel="canonical" href="{CINE}"><script type="application/ld+json">{json.dumps(schema)}</script>
        <article class="act-post"><h3 class="entry-title"><a href="{event["url"]}">{event["name"]}</a></h3>
        <span class="decm_date">Ene 19 - 22, 2027</span><span class="decm_time">11:10 - 14:25</span>
        <span class="decm_venue">Palacio de Congresos de Jaca</span><p class="ecs-excerpt">{lines}</p>
        </article>{extra}<footer>Avenida Juan XXIII, 17 · JACA</footer><svg><title>Ayuda</title></svg>"""


def ficha():
    item = {
        **INFANTIL,
        "@context": "http://schema.org",
        "description": r"&lt;p&gt;CINE INFANTIL&lt;/p&gt;\n",
        "startDate": "2027-01-19T18:15:00+02:30",
        "endDate": "2027-01-22T18:15:00+02:30",
    }
    return f"""<title>{item["name"]} | Palacio de Congresos y Exposiciones de Jaca</title>
        <link rel="canonical" href="{item["url"]}"><script type="application/ld+json">{json.dumps([item])}</script>
        <div class="tribe-events-single" id="tribe-events-content">
        <h1 class="tribe-events-single-event-title">{item["name"]}</h1>
        <div class="tribe-events-schedule"><span class="tribe-event-date-start">19/enero - 18:15</span> -
        <span class="tribe-event-date-end">22/enero - 18:15</span></div>
        <div id="post-45" class="tribe_events status-publish tribe_events_cat-cine">
        <div class="tribe-events-event-image"><img src="{item["image"]}"></div>
        <div class="tribe-events-single-event-description">
        <p><b>Martes 19 de enero y viernes 22, 18:15 h</b></p>
        <p><span>Duración: 91 min.</span></p><p>Entradas a 6 euros.</p></div>
        <abbr class="tribe-events-start-datetime" title="2027-01-19">19/enero - 18:15</abbr>
        <abbr class="tribe-events-end-datetime" title="2027-01-22">22/enero - 18:15</abbr>
        <li class="tribe-venue">Palacio de Congresos de Jaca</li>
        <span class="tribe-address">Av. Juan XXIII, 17 Jaca, Huesca 22700 España</span></div></div>"""


class Independientes(unittest.TestCase):
    def test_jaca_only_uses_the_duration_on_the_verified_page_and_poster(self):
        html = (
            jaca()
            .replace("Bajo la ola", "TIEMPOS DE ILUSIÓN")
            .replace("bajo-la-ola", "tiempos-de-ilusion")
            .replace(
                '"@type": "Event",',
                '"@type": "Event","image":"https://congresosjaca.es/wp-content/uploads/2026/11/Tiempos-de-ilusion-W.jpg",',
            )
        )
        rows = sites.parse(html, JACA["id"], TODAY)
        self.assertEqual({r["minutes"] for r in rows}, {116})
        other = sites.parse(html.replace("ilusion-W.jpg", "otra.jpg"), JACA["id"], TODAY)
        self.assertEqual({r["minutes"] for r in other}, {0})

    def setUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home))
        self.fetch = self.enterContext(patch.object(sites, "fetch", return_value=juventud()))
        self.enterContext(patch.object(sites, "datetime", wraps=datetime)).now.return_value = NOW

    def test_juventud_respeta_semana_y_columnas_visibles(self):
        rows = Rows()
        self.assertTrue(sites.reconcile(rows, [JUVENTUD], str(TODAY), "Viento azul"))
        self.assertEqual([x["hour"] for x in rows], ["11:40:00", "13:25:00"])
        for x in rows:
            self.assertEqual(
                (x["film_id"], x["source_url"], x["url"], x["version"], x["minutes"]),
                (8183547383811965, HOME, "", "", 0),
            )
        self.assertIn("texto alternativo", str(rows.notices))
        other = Rows()
        sites.reconcile(other, [JUVENTUD], str(TODAY), "Otra película")
        self.assertEqual(other, [])
        self.fetch.assert_called_once_with(HOME)

    def test_juventud_exige_identificacion_del_cartel_y_calendario_coherente(self):
        for old, new in (
            ("37500", "37800"),
            ("2027/01", "2026/01"),
            ("Lu 11", "Ma 11"),
            ("13:25", "25:25"),
            ("16 al 18", "16 al 25"),
            ('alt="viento', 'alt="otro'),
            ("200x300-1.jpg", "200x301-1.jpg"),
        ):
            with self.subTest(old=old), self.assertRaises(SchemaError):
                sites.parse(juventud().replace(old, new), 698, TODAY)

    def test_jaca_solo_pases_desglosados_con_horas_locales(self):
        self.fetch.return_value = jaca()
        for day, hour, version in [
            (19, "11:10:00", ""),
            (20, "", ""),
            (21, "13:00:00", "VOSE"),
            (22, "14:25:00", ""),
        ]:
            rows = Rows()
            self.assertEqual(sites.reconcile(rows, [JACA], f"2027-01-{day}"), bool(hour))
            if not hour:
                self.assertEqual(rows, [])
                self.assertTrue(rows.notices)
                continue
            (row,) = rows
            self.assertEqual(
                (row["hour"], row["version"], row["film_id"], row["source_url"], row["url"]),
                (hour, version, 8235959734515552, CINE, ""),
            )
        self.fetch.assert_called_once_with(CINE)

    def test_jaca_no_construye_pases_con_rangos_ni_eventos_cancelados(self):
        for html in (jaca("CINE INFANTIL"), jaca().replace("EventScheduled", "EventCancelled")):
            self.assertEqual(sites.parse(html, JACA["id"], TODAY), [])

    def test_infantil_solo_dias_de_la_frase_y_una_ficha_compartida(self):
        self.fetch.side_effect = {CINE: jaca(infantil=True), INFANTIL["url"]: ficha()}.__getitem__
        self.assertFalse(sites.reconcile(Rows(), [JACA], "2027-01-20"))
        self.assertTrue(sites.reconcile(Rows(), [JACA], "2027-01-19", "Bajo la ola"))
        self.fetch.assert_called_once_with(CINE)
        for day in ("2027-01-19", "2027-01-22"):
            rows = Rows()
            self.assertTrue(sites.reconcile(rows, [JACA], day))
            self.assertEqual(len(rows), 2)
            item = next(row for row in rows if row["title"] == "Bosque azul")
            self.assertEqual(
                (item["date"], item["hour"], item["minutes"], item["film_id"]),
                (day, "18:15:00", 91, 8100362760929204),
            )
            self.assertEqual(
                [item[k] for k in ("source_url", "film_page", "duration_source")], [INFANTIL["url"]] * 3
            )
            self.assertFalse(item["url"])
            self.assertNotIn("price", item)
        self.assertEqual(self.fetch.call_count, 2)

    def test_infantil_no_acepta_otra_ficha_otro_dia_ni_solo_el_intervalo(self):
        _, (item,) = sites._index(jaca(infantil=True), JACA["id"], TODAY)
        for old, new in (
            (" y viernes 22", ""),
            ("viernes 22", "sábado 22"),
            ("viernes 22", "viernes 29"),
            ("18:15 h", "17:15 h"),
            ("22/enero - 18:15", "22/enero - 17:15"),
            ('title="2027-01-22"', 'title="2026-01-22"'),
            ("T18:15", "T18:10"),
            ("EventScheduled", "EventCancelled"),
            ("OfflineEvent", "OnlineEvent"),
            ("status-publish", "status-draft"),
            ("Entradas", "Aplazada"),
            ("Entradas", "Segunda sesión a las 19:45"),
            ("post-45", "post-46"),
            ("22700", "22701"),
            ("Bosque azul", "Bosque verde"),
            ("bosque.jpg", "otra.jpg"),
            ("/cine-bosque-azul/", "/cine-otra/"),
            ("91 min", "0 min"),
            ("<b>Martes", '<b style="display:none">Martes'),
        ):
            with self.subTest(old=old), self.assertRaises(SchemaError):
                sites._child_shows(ficha().replace(old, new), item)

    def test_infantil_no_sigue_enlaces_ajenos_o_incompletos(self):
        for bad in (
            "https://otro.es/evento/cine-bosque-azul/",
            INFANTIL["url"] + "?a",
            INFANTIL["url"].replace("cine-bosque", "cine-../bosque"),
        ):
            _, candidates = sites._index(
                jaca(infantil=True).replace(INFANTIL["url"], bad), JACA["id"], TODAY
            )
            self.assertEqual(candidates, [])

    def test_infantil_fallo_parcial_respeta_otros_pases_y_espacia_lecturas(self):
        self.fetch.side_effect = [jaca(infantil=True), OSError("sin conexión")]
        rows = Rows()
        with patch.object(sites, "time") as clock:
            clock.monotonic.return_value = 5
            self.assertTrue(sites.reconcile(rows, [JACA], "2027-01-19"))
            clock.sleep.assert_called_once_with(1)
        self.assertEqual([r["title"] for r in rows], ["Bajo la ola"])
        self.assertIn("ficha de cine infantil", str(rows.notices))

    def test_jaca_ficha_y_evento_deben_concordar(self):
        for old, new in (
            ("Jueves 21", "Viernes 21"),
            ("T11:10:00+00:00", "T11:10:00"),
            ("Bajo la ola", "???"),
            ("22700", "22800"),
            ("11:10 -", "11:30 -"),
            ("19 - 22", "19 - 24"),
            (">CINE «Bajo", ">CINE «Sobre"),
            (">Martes 19", ">Martes 12"),
        ):
            with self.subTest(old=old), self.assertRaises(SchemaError):
                sites.parse(jaca().replace(old, new), JACA["id"], TODAY)

    def test_sede_no_identificada_o_duplicada_no_genera_consultas(self):
        for c in [JUVENTUD, JACA]:
            for group in [
                [c, c],
                [dict(c, codigo_postal="09001")],
                [dict(c, direccion="Otra calle")],
                [dict(c, nombre="Otro cine")],
                [dict(c, localidad_nombre="Otro lugar")],
            ]:
                self.assertFalse(sites.reconcile(Rows(), group, str(TODAY)))
        self.fetch.assert_not_called()

    def test_un_fallo_no_oculta_al_proveedor_ni_a_la_otra_sede(self):
        self.fetch.side_effect = [OSError(), jaca()]
        entry = dict(cinema_id=698, title="De prueba", hour="11:00:00")
        rows = Rows([entry])
        self.assertTrue(sites.reconcile(rows, [JUVENTUD, JACA], "2027-01-19"))
        self.assertIn(entry, rows)
        self.assertEqual(len(rows), 2)
        self.assertIn("Juventud", str(rows.notices))
