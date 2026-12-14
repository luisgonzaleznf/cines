"""Conservar variantes de un mismo horario sin convertirlas en una entrada única."""

import io
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from unittest.mock import Mock, patch

from cines import cartelera, catalogo, cli, programacion, ranking
from cines.app import App

DAY = "2026-12-15"
TIME = "20:30"
TITLE = "El faro"
URL = "https://www.carteleracines.es/tickets/click/"
FILM = {"id": 8, "titulo": TITLE, "duracion": 90, "ano": 2026}
SLOT = dict(id_cine=1, fecha=DAY, hora=TIME, version="VOSE", urlticket=URL + "a")
QUERY = dict(ciudad="Madrid", fecha=DAY, pelicula=TITLE)


def listing(**kwargs):
    return cartelera._listing(cartelera._film(FILM), SLOT | kwargs)


class SimultaneousShows(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("cines.app.config", return_value={}))
        self.source = Mock(wraps=cartelera.Demo())
        self.app = App(source=self.source, demo=True, now=datetime(2026, 12, 14, 8, tzinfo=UTC))

    def test_room_survives_location_and_film_queries(self):
        slots = [SLOT | {"sala": room} for room in (1, " 2 ", "3 IMAX", None, True, 0, "x" * 33)]
        data = {"peliculas": [FILM | {"cines": {"1": {"id": 1, "sesiones": slots}}}]}
        expected = ["1", "2", "3 IMAX", None, None, None, None]
        self.assertEqual([r.get("room") for r in cartelera._batch(data)], expected)
        client = cartelera.Client()
        with patch.object(
            client,
            "_call",
            side_effect=lambda name, args, decode: decode({"pelicula": FILM, "sesiones": slots}),
        ):
            self.assertEqual([r.get("room") for r in client.listings("Madrid", DAY, TITLE)], expected)

    def test_sessions_catalog_and_plan_share_one_count(self):
        rows = [
            listing(sala=1),
            listing(sala="1"),
            listing(sala=2),
            listing(sala=1, version="Doblada"),
            listing(sala=1, urlticket=URL + "b"),
        ]
        self.source.listings.return_value = rows
        self.source.releases.return_value = rows
        for result in (
            self.app.find(QUERY),
            ranking.plan(self.app, QUERY),
            ranking.plan(self.app, QUERY, compare=True),
        ):
            self.assertEqual(result["total_encontrado"], 4)
        sessions = self.app.find(QUERY)["sesiones"]
        self.assertCountEqual([row["sala"] for row in sessions], ["1", "2", "1", "1"])
        self.assertEqual(catalogo.cinema(self.app, dict(QUERY, cine_id=1))["sesiones_publicadas"], 4)
        self.assertEqual(
            catalogo.releases(self.app, {"fecha": DAY, "dias": 1})["peliculas"][0]["sesiones"], 4
        )
        display = io.StringIO()
        with redirect_stdout(display):
            cli.render(self.app.find(QUERY))
        self.assertIn("Sala 2", display.getvalue())

    def test_two_links_never_look_like_a_unique_ticket(self):
        self.source.listings.return_value = [listing(), listing(urlticket=URL + "b")]
        result = catalogo.ticket(self.app, dict(QUERY, hora=TIME))
        self.assertEqual(result["estado"], "varias_sesiones")
        self.assertNotIn("entrada", result)
        self.assertFalse(any("entrada" in s for s in result["sesiones"]))
        with patch.object(cli, "_open_ticket") as opener, redirect_stdout(io.StringIO()):
            cli.ticket(self.app, dict(QUERY, time=TIME, browser=True, limite=1))
        opener.assert_not_called()
        self.source.listings.return_value = [listing(), listing()]
        self.assertEqual(catalogo.ticket(self.app, dict(QUERY, hora=TIME))["entrada"], URL + "a")

    def test_merge_preserves_distinct_rooms_and_versions(self):
        rows = [listing(sala=1), listing(sala=2)]
        other = dict(listing(sala=3, version="Doblada"), url="", film_id=500)
        programacion.merge(rows, [other], 1, [])
        self.assertCountEqual([r["room"] for r in rows], ["1", "2", "3"])

    def test_duplicates_do_not_hide_two_confirmed_variants(self):
        rows = [listing(version=""), listing(version="", hora=TIME + ":00")]
        local = [dict(listing(version=v), film_id=500, url="") for v in ("Doblada", "VOSE")]
        programacion.merge(rows, local + local, 1, [])
        self.assertCountEqual([(r["version"], r["url"]) for r in rows], [("Doblada", ""), ("VOSE", "")])

    def test_merge_matches_version_before_enriching(self):
        for reverse in (False, True):
            rows = [listing()]
            local = [dict(listing(version=v), film_id=500, url="") for v in ("Doblada", "VOSE")]
            programacion.merge(rows, local[::-1] if reverse else local, 1, [])
            self.assertEqual(len(rows), 2)
            self.assertEqual({r["version"]: r["url"] for r in rows}, {"VOSE": URL + "a", "Doblada": ""})

    def test_merge_prefers_known_version_and_does_not_assign_unknown_link(self):
        for remote, expected in (("V.O.S.E.", URL + "a"), ("", "")):
            for reverse in (True, False):
                rows = [listing(version=remote)]
                local = [dict(listing(version=v), film_id=500, url="") for v in ("", "VOSE")]
                programacion.merge(rows, local[::-1] if reverse else local, 1, [])
                self.assertEqual(len(rows), 2)
                self.assertEqual({r["version"]: r["url"] for r in rows}, {"VOSE": expected, "": ""})

    def test_one_contradictory_version_is_not_a_second_confirmed_screening(self):
        rows = [listing()]
        notices = []
        programacion.merge(rows, [dict(listing(version="Doblada"), url="")], 1, notices)
        self.assertEqual([(r["version"], r["url"]) for r in rows], [("", "")])
        self.assertTrue(notices)

    def test_sort_ties_by_room_and_link_before_limiting(self):
        rows = [listing(sala=2), listing(sala=1, urlticket=URL + "z"), listing(sala=1)]
        for order in (rows, rows[::-1]):
            self.source.listings.return_value = order
            result = self.app.find(dict(QUERY, limite=1))
            self.assertEqual(result["total_encontrado"], 3)
            self.assertEqual(result["sesiones"][0]["sala"], "1")
            self.assertEqual(result["sesiones"][0]["entrada"], URL + "a")
