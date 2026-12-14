"""Cartelera ficticia de Vigo. La misma semana sirve a las dos fichas."""

import os
import unittest
from datetime import UTC, datetime
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from cines import catalogo, recintos
from cines.app import App
from cines.errors import SchemaError
from cines.exhibidores import norte
from cines.recintos import Rows

NOW = datetime(2026, 12, 14, 11, tzinfo=UTC)
DAY = "2026-12-15"
FIRST = dict(
    id=609,
    nombre="Multicines Norte",
    localidad_nombre="Vigo",
    direccion="Vía Norte, 22",
    codigo_postal="36204",
    recinto_id="cc-609",
)
SECOND = dict(FIRST, id=15843582, direccion="Rúa Vía Nte., 22", recinto_id="cc-15843582")
HEAD = f"""<title>Multicines Norte | Cine de autor y alternativo de Vigo</title>
<link rel="canonical" href="{norte.URL}"><h1>Cartelera de la semana</h1>"""
CARD = f"""<div class="full_section_inner"><div>
<img class="vc_single_image-img" src="{norte.URL}wp-content/uploads/2026/12/el-faro.jpg" alt="el-faro" title="el-faro">
<p><b>El faro</b></p><p>Dirección Ana</p><p>Duración: 1h32min.</p>
<table>
<tr><td>Martes 15</td><td style="color:red">17:00h</td><td>22:00h <strong>VOSE</strong></td><td>17:00h</td></tr>
<tr><td>Miércoles16</td><td>Sin función</td></tr>
<tr><td>Jueves 17 de Dic.</td><td>15:45h</td></tr>
<tr><td>.</td><td>11:00h</td></tr>
<tr><td>Martes 15</td><td hidden>12:00h</td><td>26:00h</td><td>13:15h a 15:10h</td></tr>
<tr style="display:none"><td>Martes 15</td><td>10:00h</td></tr></table>
<a href="https://example.org/venta">18:00h</a></div></div>"""
SPLIT = f"""<div class="full_section_inner">
<img class="vc_single_image-img" src="{norte.URL}wp-content/uploads/2026/11/rio-12.jpg" alt="rio-12" title="rio-12">
<p>Horarios de la semana</p><table><tr><td>Martes 15 de diciembre</td><td>22:00h</td></tr></table></div>
<div class="full_section_inner"><table class="alignleft"><tr><td>Río</td><td>Director Luis</td>
<td>Duración: Drama</td></tr></table></div>"""


class Norte(unittest.TestCase):
    def test_icaa_runtime_needs_the_verified_poster_and_no_runtime_in_listing(self):
        html = HEAD + CARD.replace(
            "2026/12/el-faro.jpg", "2026/11/el_director-562682472-large-250x350.jpg"
        ).replace('="el-faro"', '="el_director-562682472-large"').replace(
            "El faro", "El Director"
        ).replace("1h32min.", "Drama")
        row = norte.parse(html, NOW.date())[0]
        self.assertEqual(row["minutes"], 115)
        self.assertTrue(row["duration_source"].endswith("pelicula=191923"))
        self.assertEqual(norte.parse(html.replace("250x350", "300x450"), NOW.date())[0]["minutes"], 0)
        self.assertEqual(norte.parse(html.replace("Drama", "1h59min."), NOW.date())[0]["minutes"], 119)

    def setUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError))
        self.fetch = self.enterContext(patch.object(norte, "fetch", return_value=HEAD + CARD + SPLIT))
        self.enterContext(patch.object(norte, "datetime", wraps=datetime)).now.return_value = NOW

    def test_una_portada_dos_fichas_sin_duplicar_ni_inferir_idioma(self):
        rows = Rows()
        self.assertTrue(norte.reconcile(rows, [SECOND, FIRST], DAY))
        self.assertEqual(
            [(r["title"], r["hour"], r["version"], r["minutes"], r["film_id"]) for r in rows],
            [
                ("El faro", "17:00:00", "", 92, 8140236607160857),
                ("El faro", "22:00:00", "VOSE", 92, 8140236607160857),
                ("Río", "22:00:00", "", 0, 8217125446794025),
            ],
        )
        for r in rows:
            self.assertEqual((r["cinema_id"], r["source_url"], r["url"]), (609, norte.URL, ""))
            self.assertFalse(r.get("room"))
        self.assertIn("una sola vez", str(rows.notices))
        other = Rows()
        self.assertTrue(norte.reconcile(other, [SECOND], DAY, "ri"))
        self.assertEqual([(r["cinema_id"], r["title"]) for r in other], [(15843582, "Río")])
        self.assertEqual(rows[-1]["cinema_id"], 609)
        third = Rows()
        self.assertTrue(norte.reconcile(third, [FIRST], "2026-12-17"))
        self.assertEqual([r["hour"] for r in third], ["15:45:00"])
        empty = Rows()
        self.assertFalse(norte.reconcile(empty, [FIRST, SECOND], "2026-12-16"))
        self.assertFalse(empty)
        self.assertIn("no muestra pases", str(empty.notices))
        self.fetch.assert_called_once_with(norte.URL)

    def test_directorio_conserva_ambas_fichas_y_la_consulta_por_id_respeta_la_seleccion(self):
        remote = Mock()
        remote.nearby.return_value = [dict(FIRST, distancia_km=1.232), dict(SECOND, distancia_km=1.233)]
        remote.listings.return_value = []
        app = App(source=recintos.Combined(remote), now=NOW)
        q = dict(ciudad="Vigo", fecha=DAY)
        both = catalogo.cinema(app, dict(q, cine="Multicines Norte"))
        self.assertEqual([x["id"] for x in both["cines"]], [609, 15843582])
        self.assertNotIn("sesiones_publicadas", both)
        self.assertFalse(app.find(dict(q, cine="Norte de otro lugar"))["sesiones"])
        self.fetch.assert_not_called()
        with patch("cines.cartelera.rooms", return_value=([], "")):
            second = catalogo.cinema(app, dict(q, cine_id=15843582))
        self.assertEqual(second["sesiones_publicadas"], 3)
        for args, cid in ((dict(cine="Norte"), 609), (dict(recinto_id="cc-15843582"), 15843582)):
            rows = app.find(dict(q, **args))["sesiones"]
            self.assertEqual([r["cine_id"] for r in rows], [cid] * 3)
            self.assertTrue(all(r["fuente_sesion"] == norte.URL and not r.get("entrada") for r in rows))
        self.fetch.assert_called_once_with(norte.URL)

    def test_se_conservan_las_ventas_del_proveedor_si_hay_pases_en_cualquiera(self):
        for ids in ((609,), (15843582,), (609, 15843582)):
            primary = [
                dict(cinema_id=cid, date=DAY, room="Sala 1", url=f"https://example.org/{cid}")
                for cid in ids
            ]
            rows = Rows([dict(r) for r in primary])
            self.assertFalse(norte.reconcile(rows, [FIRST, SECOND], DAY, "Otra película"))
            self.assertEqual(rows, primary)
            self.assertIn("sin agrupar", str(rows.notices))
        self.fetch.assert_not_called()
        rows = Rows([dict(cinema_id=609, date="2026-12-14"), dict(cinema_id=2, date=DAY)])
        self.assertTrue(norte.reconcile(rows, [FIRST, SECOND], DAY))
        self.assertEqual(len(rows), 5)

    def test_exige_identidad_exacta_en_las_dos_referencias(self):
        for edits in (
            dict(nombre="Cine Norte"),
            dict(localidad_nombre="Viveiro"),
            dict(direccion="Vía Norte, 23"),
            dict(codigo_postal="36201"),
            dict(recinto_id="cc-609"),
        ):
            self.assertFalse(norte.reconcile(Rows(), [FIRST, dict(SECOND, **edits)], DAY))
        self.assertFalse(norte.reconcile(Rows(), [FIRST, FIRST], DAY))
        self.assertFalse(norte.reconcile(Rows(), [dict(FIRST, id=999)], DAY))
        self.fetch.assert_not_called()

    def test_descarta_carteles_antiguos_y_horarios_sin_dia_confirmado(self):
        for label in ("Martes", "15", "Lunes 15", "Martes 15 de enero", "Martes 15 o 16", ""):
            html = HEAD + SPLIT.replace("Martes 15 de diciembre", label)
            self.assertFalse(norte.parse(html, NOW.date()), label)
        for old, new in (
            ("2026/11", "2025/11"),
            ("2026/11", "2027/01"),
            (">Río<", ">Otra<"),
            ('title="rio-12"', 'title="otra"'),
            ("<table>", "<table hidden>"),
        ):
            self.assertFalse(norte.parse(HEAD + SPLIT.replace(old, new), NOW.date()), old)
        self.assertFalse(norte.parse(HEAD + "<div hidden>" + CARD + "</div>", NOW.date()))
        self.assertFalse(norte.parse(HEAD + CARD.replace("<div>", "<div hidden>"), NOW.date()))
        for hidden in (
            SPLIT.replace("22:00h", "<span hidden>22:00h</span>"),
            SPLIT.replace("<table>", "<table><tbody hidden>").replace("</table>", "</tbody></table>", 1),
            SPLIT.replace('<table class="alignleft">', '<table hidden class="alignleft">'),
        ):
            self.assertFalse(norte.parse(HEAD + hidden, NOW.date()))

    def test_rechaza_otra_portada_y_avisa_si_la_fuente_falla(self):
        for old in (norte.URL, "Vigo", "Cartelera de la semana"):
            with self.assertRaises(SchemaError):
                norte.parse(HEAD.replace(old, "otra") + CARD, NOW.date())
        self.fetch.side_effect = OSError()
        rows = Rows()
        self.assertFalse(norte.reconcile(rows, [FIRST], DAY))
        self.assertFalse(rows)
        self.assertIn("No se pudo comprobar", str(rows.notices))

    def test_concierto_solo_usa_la_fecha_y_la_version_de_la_tabla(self):
        html = CARD.replace(
            "<p>Dirección Ana</p>",
            "<p>Lunes 14 a las 12:00h</p>"
            "<ul><li>Género: Concierto</li><li>Duración: 65 minutos</li></ul>",
        )
        rows = norte.parse(HEAD + html, NOW.date())
        self.assertEqual(
            [(r["date"], r["minutes"]) for r in rows], [(DAY, 65), (DAY, 65), ("2026-12-17", 65)]
        )
