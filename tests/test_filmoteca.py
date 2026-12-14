"""Cartelera y fichas sintéticas. Horarios ficticios para probar el cruce sin red."""

import os
import unittest
from datetime import date
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

from cines.errors import SchemaError
from cines.exhibidores import filmoteca as site

TODAY = date(2027, 1, 18)
DAY = date(2027, 1, 19)
TIME = "Martes 19 enero 2027 | 17:00h"
PLACE = """<span class="elementor-icon-list-text">Palacio de los Morlanes.<br>
Plaza San Carlos, 4.<br>50001 Zaragoza</span>"""
HEAD = f"""<title>Toda la programación de la Filmoteca de Zaragoza</title>
<link rel="canonical" href="{site.HOME}">{PLACE}"""
URL = site.ROOT + "scrooged/"


def card(title="Scrooged", post="24297", url=URL, time=TIME, *, cycle="", poster="Cartel"):
    return f"""<article class="elementor-post post-{post} status-publish category-film-actual {cycle}">
    <a class="elementor-post__thumbnail__link" href="{url}"><img alt="{poster}"></a>
    <h2 class="elementor-post__title"><a href="{url}">{title}</a></h2>
    <div class="elementor-post__excerpt"><p>{time}</p></div></article>"""


def detail(title="Scrooged", post="24297", url=URL, time=TIME, director="Richard Donner, 1988"):
    return f"""<title>{title}</title><link rel="canonical" href="{url}">
    <meta property="og:description" content="{time}"><body class="single-post postid-{post}">
    <div class="elementor-widget-container">Próximas sesiones</div>
    <div class="elementor-widget-container">{time}</div>
    <h1 class="elementor-heading-title">{title}</h1>
    <h2 class="elementor-heading-title">{director}</h2><p>Inglés (VOSE). 93 min.</p>
    <p>Films del ciclo</p><p>{TIME}</p>{PLACE}</body>"""


class Filmoteca(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError))

    def test_comparte_indice_omite_conversaciones_y_no_duplica_traducciones(self):
        talk = card(
            "Encuentro",
            "51",
            site.ROOT + "encuentro/",
            "Lunes 18 enero 2027 | 17:00h",
            cycle="category-navidades-de-cine",
            poster="Navidades de Cine",
        )
        archive = card().replace("category-film-actual", "category-film-pasado")
        upcoming = card("Mañana", "52", site.ROOT + "manana/", "Miércoles 20 enero 2027 | 18:00h")
        html = HEAD + talk + archive + card() + card("Los fantasmas atacan al jefe") + upcoming
        pages = {site.HOME: html, URL: detail()}
        with patch.object(site, "fetch", side_effect=pages.__getitem__) as fetch:
            self.assertEqual(site.schedule(TODAY, TODAY), [])
            (row,) = site.schedule(TODAY, DAY)
        self.assertEqual(fetch.call_args_list, [call(site.HOME), call(URL)])
        self.assertEqual(
            (row["title"], row["original"], row["film_id"], row["year"]),
            ("Los fantasmas atacan al jefe", "Scrooged", 8153725305290463, 1988),
        )
        self.assertEqual(
            (row["date"], row["hour"], row["minutes"], row["version"]),
            (str(DAY), "17:00:00", 93, "VOSE"),
        )
        self.assertEqual((row["film_page"], row["duration_source"], row["url"]), (URL, URL, ""))
        self.assertIn("Ayuntamiento de Zaragoza", site.NOTICE)

    def test_segundo_alias_exige_id_titulo_slug_direccion_y_ano(self):
        url = site.ROOT + "edward-scissorhands/"
        args = ("Edward Scissorhands", "24305", url)
        (item,) = site.parse_index(HEAD + card(*args), TODAY)
        html = detail(*args, director="Tim Burton, 1990")
        self.assertEqual(site.parse_details(html, item)["title"], "Eduardo Manostijeras")
        for old, new in (
            ("1990", "1991"),
            ("Tim Burton", "Otros"),
            ("24305", "24306"),
            ("edward-scissorhands/", "otra/"),
            ("Edward Scissorhands", "Edward"),
        ):
            (other,) = site.parse_index(HEAD + card(*args).replace(old, new), TODAY)
            row = site.parse_details(html.replace(old, new), other)
            self.assertNotEqual(row["title"], "Eduardo Manostijeras")

    def test_ficha_ajena_fecha_incoherente_o_copia_del_ciclo_no_confirman_un_pase(self):
        (item,) = site.parse_index(HEAD + card(), TODAY)
        for html in (
            detail(post="9"),
            detail(title="Otra"),
            detail(url=site.ROOT + "otra/"),
            detail(time="Miércoles 20 enero 2027 | 17:00h"),
            detail().replace("17:00h", "19:00h", 1),
            detail().replace("50001", "50002"),
            detail().replace("Próximas sesiones", "Films del ciclo"),
            detail().replace(f">{TIME}</div>", ">Sin fecha</div>"),
        ):
            with self.assertRaises(SchemaError):
                site.parse_details(html, item)

    def test_indice_solo_fuentes_cerradas_fechas_reales_y_ventana_vigente(self):
        for url in (
            "https://example.org/a/",
            site.ROOT + "hola/?id=1",
            site.ROOT + "../otra/",
            site.ROOT + "x" * 161 + "/",
            site.HOME,
        ):
            with self.assertRaises(SchemaError):
                site.parse_index(HEAD + card(url=url), TODAY)
        for label in (
            "Lunes 19 enero 2027 | 17:00h",
            "Martes 19 | 17:00h",
            TIME.replace("17:", "27:"),
            "Miércoles 31 febrero 2027 | 17:00h",
        ):
            with self.assertRaises(SchemaError):
                site.parse_index(HEAD + card(time=label), TODAY)
        for old in ("50001", site.HOME, "Filmoteca de Zaragoza"):
            with self.assertRaises(SchemaError):
                site.parse_index(HEAD.replace(old, "otra") + card(), TODAY)
        self.assertEqual(site.parse_index(HEAD + card(), date(2027, 1, 20)), [])

    def test_no_inventa_version_ni_programas_de_fragmentos(self):
        (item,) = site.parse_index(HEAD + card(), TODAY)
        row = site.parse_details(detail().replace("(VOSE)", ""), item)
        self.assertEqual(row["version"], "")
        self.assertIsNone(site.parse_details(detail(director="Encuentro con fragmentos"), item))
        for invalid in ("Programa de cortos", "100 y 80 min.", "2000 min.", "A confirmar"):
            self.assertIsNone(site.parse_details(detail().replace("93 min.", invalid), item))

    def test_no_fusiona_dos_peliculas_por_coincidir_la_hora(self):
        other = card("Otro filme", "510", site.ROOT + "otro-filme/")
        self.assertEqual(len(site.parse_index(HEAD + card() + other, TODAY)), 2)
        with self.assertRaises(SchemaError):
            site.parse_index(HEAD + card() + card(url=site.ROOT + "otro/"), TODAY)
