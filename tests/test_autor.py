"""Carteleras sintéticas de Renoir y Albéniz, sin consultas de red."""

import os
import unittest
from datetime import date
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cines.errors import SchemaError
from cines.exhibidores import autor
from cines.recintos import Rows

DAY = date(2027, 1, 19)
DATE = DAY.isoformat()
BEFORE = date(2027, 1, 18)
PRINCESA = dict(
    id=16988767,
    nombre="Cines Princesa",
    localidad_nombre="Madrid",
    direccion="Princesa 3",
    codigo_postal="28008",
)
ALBENIZ = dict(
    id=17097798,
    nombre="Albéniz Multicines",
    localidad_nombre="Málaga",
    direccion="Calle de la Alcazabilla, 4",
    codigo_postal="29015",
)
URL = "https://www.cinesrenoir.com/cine/cines-princesa/cartelera/"
MALAGA = "https://cinealbeniz.com/cartelera/"
PROVIDER = dict(
    cinema_id=PRINCESA["id"],
    film_id=1,
    title="Nube de azul",
    date=DATE,
    hour="12:34:00",
    version="VOSE",
    url="entrada-del-proveedor",
)


def card(room="01", version="Original subtitulada a Castellano"):
    return f"""<div class="my-account-content d-lg-block"><div class="col-4">
        <a href="/pelicula/nube-de-azul/">Nube de azul [Ciclo de prueba]</a>
        <small>Versión {version}</small><small>Duración 97 minutos</small></div>
        <div class="pase-cartelera"><span>sala {room}</span><span>
        <a class="btn btn-evento" href="https://www.pillalas.com/pase/madrid/cines-princesa/nube-de-azul/5{room}/">
        12:34</a></span></div></div>"""


def madrid(*cards):
    return f"""<link rel="canonical" href="{URL}">
        <title>Cartelera para Martes 19 Enero 2027 de Cines Princesa | Web oficial</title>
        <p>Princesa, 3-5 - 28008 Madrid</p>
        <section class="shop_list_area"><h5>Pases de Cines Princesa para el martes 19 enero</h5>
        <select id="elige-dia"><option value="/cine/cines-princesa/cartelera/?fecha={DATE}">
        Martes 19 Enero (seleccionado)</option></select>
        <div class="my-account-content d-lg-none">23:00</div>
        {"".join(cards) or card()}</section>"""


def malaga():
    return f"""<link rel="canonical" href="{MALAGA}"><title>Cine Albéniz - Cartelera</title>
        <span id="cinema-trigger-text">martes <strong>19</strong> de enero</span>
        <li class="cinema-option-item" data-value="{DATE}">martes 19 de enero</li>
        <div class="e-loop-item"><h2>Los dos ríos</h2><h2>Una directora</h2>
        <p class="loop-sesion-hoy-sala">Sesiones <span>11.05 h</span> / <span>13.55 h</span>
        (Presentación a cargo de 3 personas) | <span>Sala 2</span></p>
        <h2>2024</h2><h2>| Chile</h2><h2>Drama</h2><h2>Inglés</h2><h2>| VOSE</h2></div>
        <footer>Alcazabilla, 4 29015, Málaga</footer>"""


class Autor(unittest.TestCase):
    def test_duration_only_if_director_page_year_and_title_agree(self):
        doc = (
            malaga()
            .replace("Los dos ríos", "Meditar")
            .replace("Una directora", "Sara G. Cortijo")
            .replace("2024", "2025")
            .replace(
                '<div class="e-loop-item">',
                '<div class="e-loop-item"><a href="https://cinealbeniz.com/pelicula/meditar/">Ver</a>',
            )
        )

        def minutes(html):
            return [r["minutes"] for r in autor.parse(html, ALBENIZ["id"], DAY, BEFORE)]

        self.assertEqual(minutes(doc), [83, 83])
        for before, after in [
            ("2025", "2024"),
            ("Sara G. Cortijo", "Otro nombre"),
            ("cinealbeniz.com/pelicula", "otro.invalid/pelicula"),
            ("Meditar", "Otra"),
        ]:
            self.assertEqual(minutes(doc.replace(before, after)), [0, 0])

    def setUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home))
        self.fetch = self.enterContext(patch.object(autor, "fetch", return_value=madrid()))

    def test_sede_unica_y_huella_del_directorio_antes_de_descargar(self):
        for census in (
            [PRINCESA, PRINCESA],
            [dict(PRINCESA, id=1)],
            [dict(PRINCESA, nombre="Cines")],
            [dict(PRINCESA, direccion="Princesa 5")],
            [dict(PRINCESA, localidad_nombre="Otra")],
            [dict(PRINCESA, codigo_postal="28009")],
        ):
            self.assertFalse(autor.reconcile(Rows(), census, DATE))
        self.fetch.assert_not_called()

    def test_fecha_sede_titulo_y_pase_deben_concordar(self):
        for old, new in (
            ("19 Enero 2027", "18 Enero 2027"),
            ("para el martes", "para el lunes"),
            ("28008", "28009"),
            (DATE, "2027-01-20"),
            (URL, MALAGA),
            ("Cines Princesa", "Otro cine"),
            ("12:34", "24:00"),
            ("/madrid/cines-princesa/", "/madrid/otro/"),
            ("nube-de-azul/501/", "otra/501/"),
            ("pase-cartelera", "sin-pases"),
            ("97 minutos", "0 minutos"),
        ):
            with self.subTest(old=old), self.assertRaises(SchemaError):
                autor.parse(madrid().replace(old, new), PRINCESA["id"], DAY, BEFORE)

    def test_cartelera_por_sede_y_fecha_sin_consultar_entradas_ni_guardar_filtros(self):
        empty, rows = Rows(), Rows()
        self.assertTrue(autor.reconcile(empty, [PRINCESA], DATE, "Otra película"))
        self.assertEqual(empty, [])
        self.assertTrue(autor.reconcile(rows, [PRINCESA], DATE, "Nube de azul"))
        self.fetch.assert_called_once_with(URL + "?fecha=" + DATE)
        (show,) = rows
        self.assertEqual(
            (show["title"], show["room"], show["version"], show["minutes"]),
            ("Nube de azul", "1", "VOSE", 97),
        )
        self.assertEqual(show["film_id"], 8091011889115645)
        self.assertFalse(show["url"])
        self.assertTrue(show["checked"])
        self.assertEqual(show["source_url"], URL + "?fecha=" + DATE)
        self.assertEqual(show["cycle"], "Ciclo de prueba")
        self.assertIn("Ciclo de prueba", str(rows.notices))

    def test_se_conservan_versiones_y_salas_simultaneas(self):
        self.fetch.return_value = madrid(card(), card("02", "Original Castellano"), card("03"))
        rows = Rows([dict(PROVIDER, room="1")])
        self.assertTrue(autor.reconcile(rows, [PRINCESA], DATE))
        self.assertEqual(
            {(r["room"], r["version"]) for r in rows},
            {("1", "VOSE"), ("2", "Versión Original Castellano"), ("3", "VOSE")},
        )
        self.assertEqual([(r["room"], r["film_id"]) for r in rows if r["url"]], [("1", 1)])

    def test_subtitulo_comercial_no_transfiere_entrada(self):
        longer = dict(PROVIDER, title="Nube de azul: la vuelta")
        rows = Rows([longer])
        autor.reconcile(rows, [PRINCESA], DATE)
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["url"])
        self.assertTrue(any("subtítulo" in x for x in rows.notices))
        for variant in (dict(longer, version="Doblada"), dict(longer, room="3")):
            rows = Rows([variant])
            autor.reconcile(rows, [PRINCESA], DATE)
            self.assertEqual(len(rows), 2)
            self.assertFalse(next(r for r in rows if r.get("source_url"))["url"])

    def test_albeniz_rechaza_opcion_de_otro_dia_aunque_figure_en_desplegable(self):
        for old, new in (
            (DATE, "today"),
            ("19</strong>", "18</strong>"),
            ("13.55", "13.60"),
            ("29015", "29016"),
            ("Sesiones", "Sesiones hoy"),
            ("Sala 2", "Sala ?"),
        ):
            with self.subTest(old=old), self.assertRaises(SchemaError):
                autor.parse(malaga().replace(old, new), ALBENIZ["id"], DAY, BEFORE)
        self.assertEqual(len(autor.parse(malaga().replace(DATE, "today"), ALBENIZ["id"], DAY, DAY)), 2)

    def test_fallo_de_una_sede_no_invalida_las_demas(self):
        self.fetch.side_effect = [OSError(), malaga()]
        rows = Rows([dict(PROVIDER)])
        self.assertTrue(autor.reconcile(rows, [PRINCESA, ALBENIZ], DATE))
        self.assertIn(PROVIDER, rows)
        self.assertTrue(any("Princesa" in x for x in rows.notices))
        shows = [r for r in rows if r["cinema_id"] == ALBENIZ["id"]]
        self.assertEqual([r["hour"] for r in shows], ["11:05:00", "13:55:00"])
        for show in shows:
            self.assertEqual(
                (show["year"], show["minutes"], show["room"], show["version"]), (2024, 0, "2", "VOSE")
            )
            self.assertEqual(show["source_url"], MALAGA + "?fecha_sesion=" + DATE)
            self.assertFalse(show["url"])

    def test_cambio_de_esquema_avisa_y_no_borra_la_fuente_general(self):
        self.fetch.return_value = madrid().replace("12:34", "pendiente")
        rows = Rows([dict(PROVIDER)])
        self.assertFalse(autor.reconcile(rows, [PRINCESA], DATE))
        self.assertEqual(rows, [PROVIDER])
        self.assertTrue(rows.notices)
