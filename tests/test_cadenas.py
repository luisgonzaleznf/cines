"""Contraste local de las sedes de las cadenas, sin consultar sus webs."""

import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from cines.cadenas import _BUILDINGS, _SITES, building, enriquecer


def cinema(cid, name, city, address, postcode):
    return {
        "id": cid,
        "nombre": name,
        "localidad_nombre": city,
        "direccion": address,
        "codigo_postal": postcode,
        "recinto_id": f"cc-{cid}",
        "distancia_km": 0.75,
    }


IDEAL = cinema(184, "Cine Yelmo Ideal", "Madrid", "C/ Doctor Cortezo", "28012")
IDEAL_URL = "https://www.yelmocines.es/cartelera/madrid/yelmo-cines-ideal"


class ChainLinks(unittest.TestCase):
    def test_buildings_count_rooms_without_claiming_session_equipment(self):
        day = "2026-12-15"
        data = _BUILDINGS["sedes"]
        self.assertEqual(len(data), 6)
        self.assertEqual(sum(site["numero_salas"] for site in data.values()), 75)
        for site in data.values():
            self.assertTrue(site["url"].startswith("https://"))
            self.assertLessEqual(site["comprobado_en"][:10], day)
        venue = cinema(616, "Cines Aragonia", "Zaragoza", "Avda. Juan Carlos I, 44", "50009")
        details = building(venue, day)
        self.assertEqual(details["numero_salas"], 16)
        self.assertEqual(details["tipo_fuente"], "Centro comercial")
        self.assertNotIn("equipamiento", details)
        self.assertNotIn("aforo_total", details)
        for k in ("id", "nombre", "direccion", "localidad_nombre", "codigo_postal", "recinto_id"):
            self.assertIsNone(building(venue | {k: "otro"}, day))
        for expired in ("2026-12-13", "2027-03-15"):
            self.assertEqual(building(venue, expired), {"fuente": details["fuente"]})

    def test_building_capacity_is_not_the_capacity_of_a_screen(self):
        cinema_data = cinema(
            4593,
            "Neocine Premium Myrtea",
            "Murcia",
            "Centro Comercial El Tiro, Av. Severo Ochoa, s/n, 30100 Murcia",
            "30100",
        )
        result = building(cinema_data, "2026-12-15")
        self.assertEqual((result["numero_salas"], result["aforo_total"]), (10, 1366))
        self.assertNotIn("salas", result)
        self.assertNotIn("aforo", result)

    def test_examples_from_each_chain(self):
        cases = [
            (IDEAL, IDEAL_URL),
            (
                cinema(
                    204,
                    "Cine Yelmo Las Arenas 3D",
                    "Las Palmas de Gran Canaria",
                    "Crta. Del Rincon",
                    "35010",
                ),
                "https://cineyelmo.com/es?cinema=cinepolis-las-arenas",
            ),
            (
                cinema(
                    16940462,
                    "Multicines Artesiete Las Terrazas",
                    "Telde",
                    "Autovía de Gran Canarias, km 5,5",
                    "35220",
                ),
                "https://terrazas.artesiete.es/Cine/1/Artesiete-terrazas",
            ),
            (
                cinema(
                    17226228,
                    "Multicines Tenerife",
                    "San Cristóbal de La Laguna",
                    "CC Alcampo, Camino de la Hornera s/n",
                    "38208",
                ),
                "https://multicinestenerife.com/cartelera-tenerife",
            ),
            (
                cinema(161, "mk2 Cinesur Nervión Plaza", "Sevilla", "Avda. Luis De Morales", "41005"),
                "https://www.mk2cines.es/",
            ),
            (
                cinema(218, "mk2 Cine Paz", "Madrid", "Calle de Fuencarral, 125", "28010"),
                "https://www.cinepazmadrid.es/",
            ),
            (
                cinema(
                    33228,
                    "OCINE 7 Palmas Premium",
                    "Las Palmas de Gran Canaria",
                    "Av Pintor Felo Monzón, 44",
                    "35019",
                ),
                "https://ocinepremium7palmas.es/cartellera",
            ),
            (
                cinema(
                    2616320, "Cinesa Diagonal", "Barcelona", "Carrer de Santa Fe de Nou Mèxic", "08021"
                ),
                "https://www.cinesa.es/Cines/Diagonal",
            ),
            (
                cinema(
                    17390831,
                    "Kinépolis Madrid Ciudad de la Imagen",
                    "Madrid",
                    "C. Edgar Neville, s/n",
                    "28223",
                ),
                "https://kinepolis.es/cines/kinepolis-madrid-ciudad-de-la-imagen",
            ),
        ]
        for row, url in cases:
            with (
                self.subTest(name=row["nombre"]),
                patch("socket.getaddrinfo", side_effect=AssertionError),
            ):
                before = row.copy()
                result = enriquecer(row)
                self.assertEqual(row, before)
                self.assertEqual(result, dict(row, url_cartelera=url))
                self.assertEqual(enriquecer(result), result)

    def test_rejects_reuse_or_change_of_identity(self):
        for updates in (
            {"nombre": "Cine Yelmo Ideal 2"},
            {"localidad_nombre": "Bilbao"},
            {"codigo_postal": "28013"},
            {"direccion": "C/ Doctor Cortezo 99"},
            {"id": 999},
            {"id": "184"},
            {"id": 184.0},
            {"recinto_id": "cc-1"},
            {"id": 999, "recinto_id": "cc-999"},
        ):
            with self.subTest(updates=updates):
                self.assertNotIn("url_cartelera", enriquecer(IDEAL | updates))
                self.assertNotIn("url_cartelera", enriquecer(enriquecer(IDEAL) | updates))
        for field in ("nombre", "id", "direccion", "codigo_postal", "localidad_nombre", "recinto_id"):
            row = IDEAL.copy()
            del row[field]
            self.assertEqual(enriquecer(row), row)
            self.assertEqual(enriquecer(dict(row, **{field: None})), dict(row, **{field: None}))

    def test_tildes_punctuation_and_distance(self):
        row = cinema(161, "MK2 CINESUR NERVION PLAZA", "sevilla", "Avda Luis de Morales", "41005")
        self.assertEqual(
            enriquecer(dict(row, distancia_km=8))["url_cartelera"], "https://www.mk2cines.es/"
        )

    def test_provider_cannot_choose_destination(self):
        row = dict(IDEAL, url_cartelera="https://example.org/")
        self.assertEqual(enriquecer(row)["url_cartelera"], IDEAL_URL)
        local = dict(row, recinto_id="es-catalogo-local")
        self.assertEqual(enriquecer(local), local)

    def test_fixed_links_and_mk2_homepage(self):
        self.assertEqual(len(_SITES), 38)
        self.assertEqual(len({url for *_, url in _SITES.values()}), 31)
        selectors = {
            "Cine Yelmo Las Arenas 3D": ("cineyelmo.com", "cinema=cinepolis-las-arenas"),
            "Cine Yelmo Meridiano": ("cineyelmo.com", "cinema=meridiano-santa-cruz-tenerife"),
            "Cine Yelmo Premium Alisios": ("cineyelmo.com", "cinema=premium-alisios-las-palmas"),
            "Cine Yelmo Premium Lagoh": ("cineyelmo.com", "cinema=cinepolis-premium-lagoh"),
            "Cine Yelmo Imaginalia": ("cineyelmo.com", "cinema=imaginalia-albacete"),
            "Numax": ("www.numax.org", "locale=es"),
            "Cines Axion Cordoba": ("cordoba.cinesaxion.com", "pag=cartelera"),
        }
        for name, _, _, url in _SITES.values():
            with self.subTest(name=name):
                target = urlsplit(url)
                self.assertEqual(target.scheme, "https")
                self.assertEqual(target.netloc, target.hostname)
                self.assertFalse(target.fragment or "tickets" in target.path)
                if name in selectors:
                    self.assertEqual((target.hostname, target.query), selectors[name])
                else:
                    self.assertFalse(target.query)
                if name.startswith("mk2 Cinesur"):
                    self.assertEqual(url, "https://www.mk2cines.es/")
