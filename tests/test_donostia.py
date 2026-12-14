"""Agenda ficticia de Kulturklik. No se consulta el servicio de Euskadi."""

import os
import unittest
from datetime import UTC, date, datetime
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

from cines import programacion, recintos
from cines.app import App
from cines.errors import SchemaError, UpstreamError
from cines.exhibidores import donostia

TODAY = date(2026, 12, 27)
DAY = date(2027, 1, 3)
FIRST = donostia.API + "byDate/2027/1/3/byMunicipality/20/82"
LINK = "https://www.donostiakultura.eus/es/agenda/cine-de-invierno"
TITLE = 'Cine de invierno: "Bajo la ola" + "El faro"'
EVENT = {
    "id": "2026120100000001",
    "type": 9,
    "typeEs": "Cine y audiovisuales",
    "nameEs": TITLE,
    "startDate": "2027-01-03T00:00:00Z",
    "endDate": "2027-01-03T00:00:00Z",
    "openingHoursEs": "18:45",
    "openingHoursEu": "18:45",
    "language": "EU",
    "descriptionEs": "<p>Dos películas de 90 y 82 min.</p>",
    "provinceNoraCode": "20",
    "municipalityNoraCode": "82",
    "municipalityEs": "Donostia / San Sebastián",
    "establishmentEs": "Teatro Principal de Donostia (Antzoki Zaharra)",
    "urlNameEs": "Teatro Principal de Donostia (Antzoki Zaharra)",
    "urlEventEs": donostia.HOME,
    "sourceNameEs": "Donostia Kultura",
    "sourceUrlEs": LINK,
    "purchaseUrlEs": LINK,
}


def page(number, total, *events):
    count = min(20, total - (number - 1) * 20)
    others = [{"type": 3, "id": f"20260101{number:02}{i:06}"} for i in range(count - len(events))]
    return dict(
        totalItems=total, totalPages=(total + 19) // 20, currentPage=number, items=[*events, *others]
    )


class Donostia(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError))
        self.fetch = self.enterContext(patch.object(donostia, "fetch"))

    def test_paginas_y_sesion_doble_sin_version_duracion_ni_venta_inferidas(self):
        self.fetch.side_effect = [page(1, 54), page(2, 54), page(3, 54, EVENT)]
        result = donostia.schedule_result(TODAY, DAY)
        self.assertEqual(
            self.fetch.call_args_list,
            [call(FIRST + suffix, json_data=True) for suffix in ("", "?_page=2", "?_page=3")],
        )
        self.assertEqual(result["notices"], [])
        (row,) = result["rows"]
        self.assertEqual(
            (row["film_id"], row["title"], row["hour"], row["date"]),
            (8214844951791243, TITLE, "18:45:00", str(DAY)),
        )
        self.assertEqual(
            (row["film_page"], row["url"], row["minutes"], row["version"]), (LINK, "", 0, "")
        )
        self.assertIn("Gobierno Vasco", donostia.NOTICE)

    def test_no_importa_eventos_de_otro_lugar_ni_horas_o_fechas_ambiguas(self):
        changes = [
            dict(type=1),
            dict(typeEs="Festival"),
            dict(typeEs=["Cine y audiovisuales"]),
            dict(municipalityNoraCode="19"),
            dict(provinceNoraCode="48"),
            dict(municipalityEs="Bilbao"),
            dict(establishmentEs="Tabakalera"),
            dict(urlNameEs="Otra sala"),
            dict(urlEventEs="https://example.org/teatro"),
            dict(sourceNameEs="Otra guía"),
            dict(sourceUrlEs="https://www.donostiakultura.eus.example.org/es/agenda/cine"),
            dict(sourceUrlEs=LINK + "?compra=1"),
            dict(id=2026120100000001),
            dict(nameEs="(Cancelado) Cine"),
            dict(nameEu="(Bertan behera) Zinema"),
            dict(nameEs="<b>Nombre</b>"),
            dict(startDate="2027-01-02T00:00:00Z"),
            dict(endDate="2027-01-04T00:00:00Z"),
            dict(openingHoursEu="18:30"),
            dict(openingHoursEs="18:45 - 21:30"),
            dict(openingHoursEs="25:00", openingHoursEu="25:00"),
            dict(openingHoursEs=None),
        ]
        for change in changes:
            with self.subTest(change=change):
                _, rows = donostia.parse_page(page(1, 1, dict(EVENT, **change)), DAY, 1)
                self.assertEqual(rows, [])

    def test_busqueda_por_ciudad_o_alias_conserva_el_aviso_al_reutilizar_la_agenda(self):
        remote = Mock()
        remote.nearby.return_value = []
        remote.listings.return_value = []
        now = datetime(2026, 12, 27, 9, tzinfo=UTC)
        app = App(source=recintos.Combined(remote), now=now)
        self.fetch.side_effect = [page(1, 21, EVENT), UpstreamError("No disponible")]
        with (
            TemporaryDirectory() as home,
            patch.dict(os.environ, CINES_HOME=home),
            patch.object(programacion, "datetime", wraps=datetime) as clock,
        ):
            clock.now.return_value = now
            for filters in ({}, dict(cine="Antzoki Zaharra", pelicula="El faro")):
                result = app.find(dict(ciudad="Donostia / San Sebastián", fecha=str(DAY), **filters))
                (show,) = result["sesiones"]
                self.assertEqual((show["cine_id"], show["ficha_cine"]), (2000000004, LINK))
                self.assertFalse(
                    any(show.get(k) for k in ("fin_estimado", "duracion_min", "entrada", "version"))
                )
                self.assertIn("página 2", str(result["avisos"]))
                self.assertIn(donostia.NOTICE, result["avisos"])
        self.assertEqual(self.fetch.call_count, 2)

    def test_una_pagina_fallida_o_distinta_conserva_los_pases_previos_y_avisa(self):
        for failed in (
            UpstreamError("No disponible"),
            page(1, 21),
            page(2, 22),
            dict(page(2, 21), items=[]),
        ):
            self.fetch.side_effect = [page(1, 21, EVENT), failed]
            result = donostia.schedule_result(TODAY, DAY)
            self.assertEqual(len(result["rows"]), 1)
            self.assertIn("página 2", str(result["notices"]))

    def test_cuatro_paginas_como_maximo_e_identidad_de_evento(self):
        other = dict(EVENT, id="2026120100000002", nameEs="Otro programa")
        self.fetch.side_effect = [
            page(1, 81, EVENT),
            page(2, 81, EVENT),
            page(3, 81),
            page(4, 81, other),
        ]
        result = donostia.schedule_result(TODAY, DAY)
        self.assertEqual([r["title"] for r in result["rows"]], [TITLE, "Otro programa"])
        self.assertEqual(self.fetch.call_count, 4)
        self.assertIn("4 de 5", str(result["notices"]))

    def test_una_misma_referencia_con_horas_incompatibles_no_se_adjudica(self):
        self.fetch.return_value = page(
            1, 2, EVENT, dict(EVENT, openingHoursEs="18:15", openingHoursEu="18:15")
        )
        result = donostia.schedule_result(TODAY, DAY)
        self.assertEqual(result["rows"], [])
        self.assertIn("contradictorios", str(result["notices"]))

    def test_no_confunde_un_fallo_inicial_con_una_agenda_vacia(self):
        for bad in (
            None,
            {},
            page(2, 21),
            dict(page(1, 1), currentPage=True),
            dict(page(1, 1), totalPages=3),
            dict(page(1, 1), items=[]),
            dict(page(1, 1), items=["cine"]),
        ):
            self.fetch.return_value = bad
            with self.assertRaises(SchemaError):
                donostia.schedule(TODAY, DAY)
        self.fetch.return_value = page(1, 0)
        self.assertEqual(donostia.schedule(TODAY, DAY), [])
        self.fetch.reset_mock()
        with self.assertRaises(SchemaError):
            donostia.schedule(TODAY, date(2027, 1, 10))
        self.fetch.assert_not_called()
