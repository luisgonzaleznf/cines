"""Reglas de planificación en una cartelera fija, sin red ni reloj del sistema."""

import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from zoneinfo import ZoneInfo

from cines import planes
from cines.errors import NoRoute, SchemaError, UpstreamError, UsageError

NOW = datetime(2026, 12, 13, 16, tzinfo=UTC)
MADRID = ZoneInfo("Europe/Madrid")
DATE = "2026-12-13"
PLACE = {"coords": "40.4168,-3.7038"}
CINEMA = {
    "id": 1,
    "nombre": "Alameda",
    "direccion": "Plaza del Bosque, 2",
    "localidad_nombre": "Madrid",
    "codigo_postal": "28001",
    "distancia_km": 1.55,
}
SHOW = {
    "film_id": 10,
    "cinema_id": 1,
    "title": "Órbita",
    "original": "Orbit",
    "year": 2026,
    "minutes": 108,
    "date": DATE,
    "hour": "20:30:00",
    "version": "VOSE · IMAX",
}


class Inputs(unittest.TestCase):
    def test_place(self):
        self.assertEqual(planes.coords(" 40.1, -3.2 "), (40.1, -3.2))
        self.assertEqual(planes.coords("-90,180"), (-90, 180))
        self.assertEqual(
            planes.validate_place({"ciudad": " Madrid ", "cine": "Sol", "radio": 0}),
            {"ciudad": "Madrid", "cine": "Sol", "radio": 10},
        )
        for place in (
            {},
            {"ciudad": " "},
            {"coords": "NaN,0"},
            {"coords": "inf,0"},
            {"coords": "0,0,0"},
            {"coords": "40,190"},
            {"coords": "91,0"},
            dict(PLACE, ciudad="Madrid"),
            dict(PLACE, radio=-5),
            dict(PLACE, radio=201),
            dict(PLACE, radio=float("nan")),
        ):
            with self.subTest(place=place), self.assertRaises(UsageError):
                planes.validate_place(place)

    def test_zone_and_date(self):
        canary = ZoneInfo("Atlantic/Canary")
        self.assertEqual(planes.zone({"coords": "28,-16"}, [CINEMA]), canary)
        self.assertEqual(planes.zone({}, [{}, {"codigo_postal": "38001"}]), canary)
        self.assertEqual(planes.zone({}, [CINEMA, {"codigo_postal": "38001"}]), MADRID)
        place = {"ciudad": "Las Palmas de Gran Canaria"}
        for code in ("", None, "00000", "xxxxx", 35019, " 35019 "):
            with self.subTest(code=code):
                self.assertEqual(planes.zone(place, [{"codigo_postal": code}]), canary)
        self.assertEqual(planes.zone(PLACE, [{"codigo_postal": None}]), MADRID)
        midnight = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
        for word in ("", "hoy", "today"):
            self.assertEqual(planes.day(word, MADRID, midnight), "2027-01-01")
            self.assertEqual(planes.day(word, canary, midnight), "2026-12-31")
        for word in ("mañana", "manana", "tomorrow"):
            self.assertEqual(planes.day(word, MADRID, midnight), "2027-01-02")
        self.assertEqual(planes.day("2028-02-29", MADRID, midnight), "2028-02-29")

    def test_filter_syntax(self):
        for q in (
            {"ocupado": ["12:00-12:00"]},
            {"ocupado": ["sin horas"]},
            {"ocupado": ["2026-12-13T23:00:00Z/2026-12-13T22:00:00Z"]},
            {"ocupado": ["2026-12-13T21:00:00/2026-12-13T22:00:00"]},
            {"antes_de": "25:30"},
            {"fecha": "2026-02-29"},
            {"fecha": "20261213"},
            {"desde": "8:00"},
            {"desde": "08:00:00.123456"},
            {"desde": "21:00", "hasta": "20:00"},
            {"modo": "pie"},
            dict(PLACE, modo="pie", ida=1),
            dict(PLACE, modo="bici"),
            {"ida": -1},
            {"vuelta": 601},
            {"margen": 181},
            {"antelacion": -1},
            {"antelacion": 181},
            {"antelacion": True},
            {"limite": 101},
            {"pelicula": "Orbit", "pendientes": True},
            {"pelicula": "Orbit", "estrenos": True},
            {"formato": "inventado"},
            {"formato": "3D,"},
        ):
            with self.subTest(q=q), self.assertRaises(UsageError):
                planes.validate_filters(q)

    def test_dst(self):
        for date, error in (("2026-03-29", "no válida"), ("2026-10-25", "ambigua")):
            with self.assertRaisesRegex(UsageError, error):
                planes.parse_local(date, "02:30", MADRID)
            with self.assertRaisesRegex(UsageError, error):
                planes.parse_local(date, "01:30", ZoneInfo("Atlantic/Canary"))

    def test_formats(self):
        self.assertEqual(planes.key("  SeÑal… 3D · Órbita! "), "senal 3d orbita")
        for version, value, ok in (
            ("VOSE 4DX", "vose,4dx", True),
            ("V.O.S.E.", "VOSE", True),
            ("VOSE", "V.O.S.E.", True),
            ("V.O.S.E. · IMAX", "sub esp,imax", True),
            ("VOSE", "SUB ESP,VOSE", True),
            ("SUB ESP · 2D PREM", "SUB ESP", True),
            ("INGLÉS SUB ESPAÑOL", "SUB ESP", True),
            ("SUB ESP · 2D", "VOSE", False),
            ("SUB ESP · 2D", "SUB ESP,IMAX", False),
            ("SUB ESP · 2D", "SUB ESP,VOSE", False),
            ("VOSCAT", "SUB ESP", False),
            ("SUB CAT · ESP", "SUB ESP", False),
            ("VOS", "SUB ESP", False),
            ("2D", "SUB ESP", False),
            ("VO", "VOSE", False),
            ("", "doblada", False),
            ("Doblado", "Doblada", True),
            ("Doblada al castellano", "doblada", True),
            ("Dolby Atmos", "dolby", True),
            ("IMAX 3D", "imax,4dx", False),
            ("", "IMAX", False),
            ("Real3D", "3D", False),
            ("", "", True),
        ):
            with self.subTest(version=version, value=value):
                self.assertEqual(planes.has_tags(version, planes.check_format(value)), ok)


class Search(unittest.TestCase):
    def setUp(self):
        self.source = Mock()
        self.source.nearby.return_value = [
            CINEMA.copy(),
            dict(CINEMA, id=2, nombre="Palacio", distancia_km=3),
        ]
        self.source.listings.return_value = [SHOW.copy()]
        self.q = {"ciudad": "Madrid", "radio": 2, "ida": 15, "vuelta": 20}

    def find(self, **filters):
        return planes.search(self.q | filters, self.source, now=NOW)

    def test_nearby(self):
        rows = [dict(CINEMA, distancia_km=2.00001), dict(CINEMA, distancia_km=1.2345)]
        rows += [dict(CINEMA, id=2, distancia_km=0.1)] * 48
        self.source.nearby.return_value = rows
        area = planes.nearby(self.q, self.source)
        self.assertEqual(area["fuente"], "CarteleraCines.es")
        self.assertEqual([c["id"] for c in area["cines"]], [2, 1])
        self.assertEqual(area["cines"][1]["distancia_km"], 1.235)
        self.assertEqual(rows[1]["distancia_km"], 1.2345)
        self.assertEqual(len(area["avisos"]), 2)
        self.source.nearby.return_value = []
        self.assertEqual(planes.nearby(PLACE, self.source), {"fuente": "CarteleraCines.es", "cines": []})

    def test_windows(self):
        for busy, deadline, ok in (
            ("18:00-20:15", "22:53", True),
            ("20:00-20:16", "", False),
            ("22:50-23:10", "", False),
            ("22:53-23:30", "", True),
            ("2026-12-13T21:40:00Z/2026-12-13T22:00:00Z", "", False),
            ("", "22:52", False),
            ("22:40-00:30", "", False),
        ):
            with self.subTest(busy=busy, deadline=deadline):
                result = self.find(ocupado=[busy] if busy else [], antes_de=deadline)
                self.assertEqual(result["total_encontrado"], int(ok))
                if ok:
                    self.assertEqual(
                        result["sesiones"],
                        [
                            {
                                "cine_id": 1,
                                "pelicula_id": 10,
                                "pelicula": "Órbita",
                                "cine": "Alameda",
                                "ciudad": "Madrid",
                                "km": 1.55,
                                "version": "VOSE · IMAX",
                                "duracion_min": 108,
                                "ida_min": 15,
                                "vuelta_min": 20,
                                "salir": "2026-12-13T20:15:00+01:00",
                                "inicio": "2026-12-13T20:30:00+01:00",
                                "fin_estimado": "2026-12-13T22:33:00+01:00",
                                "regreso_estimado": "2026-12-13T22:53:00+01:00",
                            }
                        ],
                    )

    def test_notices_describe_only_data_in_the_current_page(self):
        self.source.listings.return_value = [
            dict(SHOW, minutes=0, hour="18:00:00", version=""),
            dict(SHOW, url="https://example.org/venta"),
        ]
        for limit, present in [(1, False), (2, True)]:
            answer = self.find(limite=limit)
            self.assertIn("Cuando falta la versión, comprueba el idioma con el cine.", answer["avisos"])
            self.assertIn(
                "Sin duración confirmada no se puede estimar el fin de ese pase.", answer["avisos"]
            )
            for message in (
                "El fin es una estimación.",
                "Los enlaces de CarteleraCines.es pueden ser de afiliación.",
            ):
                self.assertEqual(message in answer.get("avisos", []), present)
        self.source.listings.return_value = [
            dict(SHOW, url="https://example.org/venta", unverified=True)
        ]
        answer = self.find()
        self.assertNotIn("entrada", answer["sesiones"][0])
        self.assertFalse(any("afiliación" in msg for msg in answer["avisos"]))

    def test_unknown_duration_and_past(self):
        self.source.listings.return_value = [
            dict(SHOW, minutes=0),
            dict(SHOW, hour="bad"),
            dict(SHOW, title=""),
        ]
        result = self.find()
        self.assertEqual(result["total_encontrado"], 1)
        for field in ("fin_estimado", "duracion_min", "regreso_estimado", "entrada"):
            self.assertNotIn(field, result["sesiones"][0])
        self.assertIn("2 sesiones omitidas por datos incompletos u hora ambigua.", result["avisos"])
        result = self.find(antes_de="23:45")
        self.assertEqual(result["sesiones"], [])
        self.assertIn("Una sesión omitida por falta de duración confirmada.", result["avisos"])
        self.source.listings.return_value = [SHOW]
        late = NOW.replace(hour=19, minute=16)
        self.assertEqual(planes.search(self.q, self.source, now=late)["total_encontrado"], 0)

    def test_canary_midnight(self):
        self.source.nearby.return_value = [dict(CINEMA, codigo_postal="35001")]
        self.source.listings.return_value = [dict(SHOW, hour="23:45")]
        result = self.find(antes_de="2026-12-14T02:08")
        self.assertEqual(result["zona"], "Atlantic/Canary")
        self.assertEqual(result["sesiones"][0]["regreso_estimado"], "2026-12-14T02:08:00Z")

    def test_duration_across_clock_changes(self):
        for date, end in (("2026-03-29", "04:30:00+02:00"), ("2026-10-25", "02:30:00+01:00")):
            with self.subTest(date=date):
                self.source.listings.return_value = [
                    dict(SHOW, date=date, hour=hour, minutes=120) for hour in ("01:30", "02:30")
                ]
                q = dict(self.q, fecha=date, margen=0)
                result = planes.search(q, self.source, now=NOW.replace(year=2025))
                self.assertEqual(result["total_encontrado"], 1)
                self.assertEqual(result["sesiones"][0]["fin_estimado"], f"{date}T{end}")

    def test_filters_sort_and_limit(self):
        self.source.listings.return_value = [
            dict(SHOW, cinema_id=2),
            SHOW,
            dict(SHOW, hour="20:30"),
            dict(SHOW, hour="19:00", film_id=11, url="https://example.org"),
        ]
        q = dict(self.q, radio=4, limite=1)
        result = planes.search(q, self.source, now=NOW)
        self.assertEqual(result["total_encontrado"], 3)
        self.assertEqual(len(result["sesiones"]), 1)
        self.assertEqual(result["sesiones"][0]["entrada"], "https://example.org")
        sessions = planes.search(q, self.source, all_results=True, now=NOW)["sesiones"]
        self.assertEqual([s["cine_id"] for s in sessions], [1, 1, 2])
        result = self.find(radio=4, cine_ids=[2], pelicula_ids=[10], desde="20:30", hasta="20:30")
        self.assertEqual(result["sesiones"], sessions[2:])
        self.assertEqual(self.find(cine="álam", pelicula_ids=[11])["sesiones"], sessions[:1])
        self.assertEqual(self.find(cine="palacio")["sesiones"], [])

    def test_city_limits_and_failures(self):
        self.source.nearby.return_value = [
            dict(CINEMA, id=i, distancia_km=i / 10, localidad_nombre=str(i)) for i in range(7, 0, -1)
        ]
        self.source.listings.side_effect = [[SHOW], RuntimeError("otro título"), [], [], [], []]
        result = self.find()
        self.assertEqual(result["total_encontrado"], 1)
        self.assertEqual([c.args[0] for c in self.source.listings.call_args_list], list("123456"))
        self.assertIn("Cobertura parcial. No se pudo consultar 2.", result["avisos"])
        self.assertTrue(any("6 localidades" in m for m in result["avisos"]))
        self.source.listings.side_effect = [SchemaError("primera")] + [UpstreamError("caída")] * 5
        with self.assertRaisesRegex(SchemaError, "primera"):
            self.find()

    def test_invalid_queries_before_network(self):
        with self.assertRaises(UsageError):
            self.find(formato="otro")
        with self.assertRaises(UsageError):
            planes.search(dict(self.q, agenda=True), self.source, demo=True)
        self.source.nearby.assert_not_called()

    def test_early_arrival_does_not_change_return(self):
        baseline = self.find()["sesiones"][0]
        self.assertNotIn("llegar_antes_de", baseline)
        early = self.find(antelacion=10)["sesiones"][0]
        self.assertEqual(early["llegar_antes_de"], "2026-12-13T20:20:00+01:00")
        self.assertEqual(early["salir"], "2026-12-13T20:05:00+01:00")
        for field in ("ida_min", "inicio", "fin_estimado", "regreso_estimado"):
            self.assertEqual(early[field], baseline[field])
        self.assertEqual(self.find(antelacion=10, ocupado=["20:00-20:06"])["sesiones"], [])
        self.assertEqual(self.find(antelacion=10, ocupado=["20:00-20:05"])["sesiones"], [early])
        q = dict(self.q, antelacion=10)
        exact = NOW.replace(hour=19, minute=5)
        self.assertEqual(planes.search(q, self.source, now=exact)["sesiones"], [early])
        missed = planes.search(q, self.source, now=exact + timedelta(seconds=1))
        self.assertEqual(missed["sesiones"], [])
        self.assertTrue(any("tendrías que haber salido" in msg for msg in missed["avisos"]))

    def test_early_arrival_travel_and_busy_before_start(self):
        services = Mock()
        services.travel.return_value = (12, 15)
        services.free_busy.return_value = []
        q = dict(PLACE, antelacion=10, modo="transporte", agenda=True)
        result = planes.search(q, self.source, services=services, now=NOW)
        (option,) = result["sesiones"]
        self.assertEqual(option["salir"][11:16], "20:08")
        self.assertEqual(option["regreso_estimado"][11:16], "22:48")
        self.assertEqual(services.travel.call_args.args[3], planes.parse_local(DATE, "20:20", MADRID))
        self.assertEqual(services.free_busy.call_args.args[0], planes.parse_local(DATE, "10:20", MADRID))
        services.travel.reset_mock()
        services.free_busy.return_value = [
            (planes.parse_local(DATE, "20:18", MADRID), planes.parse_local(DATE, "20:23", MADRID))
        ]
        result = planes.search(q, self.source, services=services, now=NOW)
        self.assertEqual(result["sesiones"], [])
        self.assertTrue(any("franja ocupada" in msg for msg in result["avisos"]))
        services.travel.assert_not_called()

    def test_early_crosses_midnight(self):
        self.source.listings.return_value = [dict(SHOW, date="2026-12-14", hour="00:08")]
        option = self.find(fecha="mañana", antelacion=10)["sesiones"][0]
        self.assertEqual(option["llegar_antes_de"], "2026-12-13T23:58:00+01:00")
        self.assertEqual(option["salir"], "2026-12-13T23:43:00+01:00")

    def test_calendar_and_route_limit(self):
        self.source.listings.return_value += [dict(SHOW, hour=f"21:{n:02d}") for n in range(1, 8)]
        busy = NOW.replace(hour=19)
        services = Mock()
        services.free_busy.return_value = [(busy, busy + timedelta(minutes=15))]
        services.travel.return_value = (20, 10)
        q = dict(PLACE, modo="pie", agenda=True)
        result = planes.search(q, self.source, services=services, now=NOW)
        services.free_busy.assert_called_once_with(
            planes.parse_local(DATE, "10:30", MADRID),
            planes.parse_local("2026-12-14", "09:10", MADRID),
        )
        self.assertEqual(services.travel.call_count, 5)
        self.assertEqual(services.travel.call_args.args[0], dict(PLACE, radio=10))
        self.assertEqual(result["total_encontrado"], 4)
        self.assertTrue(any("cinco primeras" in m for m in result["avisos"]))

    def test_no_route_is_different_from_service_failure(self):
        services = Mock()
        services.travel.side_effect = NoRoute()
        q = dict(PLACE, modo="coche")
        result = planes.search(q, self.source, services=services, now=NOW)
        self.assertEqual(result["sesiones"], [])
        self.assertIn("Se ha descartado un pase sin ruta confirmada.", result["avisos"])
        services.travel.side_effect = UpstreamError("caída")
        with self.assertRaises(UpstreamError):
            planes.search(q, self.source, services=services, now=NOW)

    def test_watchlist_stays_local(self):
        self.source.listings.return_value = [SHOW, SHOW]
        q = dict(self.q, pendientes=True, formato="vose,IMAX", ocupado=["12:00-13:00"])
        watch = {"films": [{"name": "ORBIT", "year": 2026}], "updated": NOW}
        result = planes.search(q, self.source, watchlist=watch, now=NOW)
        self.assertEqual(result["total_encontrado"], 1)
        self.assertEqual(result["fecha_exportacion_local"], "2026-12-13T16:00:00Z")
        self.source.nearby.assert_called_once_with({"ciudad": "Madrid", "radio": 2})
        self.source.listings.assert_called_once_with("Madrid", DATE, "", False)
        watch["films"] = [{"name": "Órbita", "year": 1999}]
        self.assertEqual(planes.search(q, self.source, watchlist=watch, now=NOW)["sesiones"], [])

    def test_homonyms_before_filtering(self):
        self.source.listings.return_value += [dict(SHOW, film_id=11, version="Doblada", hour="10:00")]
        q = dict(self.q, pendientes=True, formato="VOSE", pelicula_ids=[10])
        watch = {"films": [{"name": "Orbit", "year": 2026}]}
        result = planes.search(q, self.source, watchlist=watch, now=NOW, all_results=True)
        self.assertEqual(result["sesiones"], [])
        watch["films"][0]["cartelera_id"] = 10
        result = planes.search(q, self.source, watchlist=watch, now=NOW, all_results=True)
        self.assertEqual([s["pelicula_id"] for s in result["sesiones"]], [10])


class Matching(unittest.TestCase):
    def test_aliases_and_ambiguous_ids(self):
        watch = {
            "films": [
                {
                    "name": "Puerto frío",
                    "year": 2026,
                    "export_name": "Cold Harbour",
                    "export_year": 2025,
                },
                {"name": "Río", "year": 2026},
            ]
        }
        first = {"title": "Puerto frío", "year": 2026, "film_id": 10}
        repeat = {"original": "Cold Harbour", "year": 2025, "film_id": 10, "cinema_id": 3}
        match = planes.match_listings(watch, [first, repeat])
        self.assertTrue(match(first) and match(repeat))
        self.assertFalse(match(dict(first, original="Río")))
        for other in (dict(first, film_id=11), dict(repeat, film_id=11)):
            rows = [first, repeat, other]
            self.assertFalse(any(map(planes.match_listings(watch, rows), rows)))
        watch["films"][0]["cartelera_id"] = 10
        match = planes.match_listings(watch, [first, other])
        self.assertTrue(match({"film_id": 10}))
        self.assertFalse(match(other))

    def test_ambiguous_export(self):
        row = {"name": "Orbit", "year": 2026}
        self.assertFalse(planes.match_listings({"films": [row, row]})(SHOW))
        self.assertFalse(planes.match_listings({"films": [{"name": "Orbit"}]})(SHOW))
