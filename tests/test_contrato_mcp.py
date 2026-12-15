"""Comprobar el contrato desde un cliente MCP real con proveedores sin red."""

import json
import unittest
from datetime import UTC, datetime
from unittest.mock import Mock, patch

from mcp.shared.memory import create_connected_server_and_client_session

from cines.app import App
from cines.servidor import build_server

DAY = "2026-12-15"
WHEN = "2026-12-15T08:30:00Z"
URL = "https://cine.example/"
TICKET = "https://www.carteleracines.es/tickets/click/opcion/"


def venue(cid, name, city, address, postcode):
    return dict(
        id=cid,
        nombre=name,
        localidad_nombre=city,
        direccion=address,
        codigo_postal=postcode,
        recinto_id=f"cc-{cid}",
        distancia_km=1.2,
    )


class Contract(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch("cines.app.config", return_value={}))
        self.enterContext(patch("cines.cartelera.rooms", return_value=([], "")))
        self.source = Mock()
        self.source.nearby.return_value = [venue(42, "Sala Norte", "Madrid", "Plaza", "28001")]
        self.show = dict(
            film_id=19,
            cinema_id=42,
            title="Faro: la vuelta",
            original="Lighthouse Returns",
            date=DAY,
            hour="17:00",
            version="VOSE",
            room="5",
            cycle="Retrospectiva",
            film_page=URL,
            source_url=URL,
            checked=WHEN,
            version_source=URL,
            version_checked=WHEN,
            duration_source=URL,
            minutes=139,
            durations={"CarteleraCines.es": 131, "Tu Cine": 135, "Cine": 139},
            guide_url=URL,
            cinema_minutes_source=URL,
            cinema_minutes_date=DAY,
            url=TICKET,
        )
        self.source.listings.return_value = [self.show]
        self.app = App(source=self.source, now=datetime(2026, 12, 15, 8, tzinfo=UTC))

    async def call(self, name, **query):
        async with create_connected_server_and_client_session(build_server(self.app)) as client:
            await client.list_tools()
            result = await client.call_tool(name, query)
        self.assertFalse(result.isError, result.content[0].text)
        self.assertEqual(result.structuredContent, json.loads(result.content[0].text))
        return result.structuredContent

    async def test_complete_session_survives_sdk_validation(self):
        for tool in ("buscar_sesiones", "plan_movie", "compare_sessions", "get_ticket_link"):
            with self.subTest(tool=tool):
                result = await self.call(tool, ciudad="Madrid", fecha=DAY, pelicula=self.show["title"])
                session = result["sesiones"][0]
                self.assertEqual(session["duraciones_publicadas"], self.show["durations"])
                self.assertEqual(session["fuente_version"], URL)
                self.assertEqual(session["sala"], "5")
                self.assertEqual(session["ciclo"], "Retrospectiva")
                if tool == "get_ticket_link":
                    self.assertEqual(result["entrada"], TICKET)
                    self.assertNotIn("entrada", session)

    async def test_suggest_only_titles_matching_all_other_filters(self):
        args = dict(ciudad="Madrid", fecha=DAY, pelicula="Faro", hora="17:00", formato="VOSE")
        self.source.listings.return_value += [
            self.show | {"title": "Faro dos", "hour": "18:00"},
            self.show | {"title": "Faro tres", "version": "Doblada"},
            self.show | {"title": "Faro cuatro", "date": "2026-12-16"},
            self.show | {"title": "Faro cinco", "cinema_id": 32},
        ]
        result = await self.call("get_ticket_link", **args)
        self.source.listings.assert_called_once()
        self.assertEqual(result["titulos_sugeridos"], ["Faro: la vuelta"])
        self.assertEqual(result["estado"], "sin_sesiones")
        self.assertEqual(result["sesiones"], [])
        self.assertNotIn(TICKET, str(result))
        args["pelicula"] = "Lighthouse Returns"
        result = await self.call("get_ticket_link", **args)
        self.assertEqual(result["estado"], "disponible")
        self.assertNotIn("titulos_sugeridos", result)

    async def test_name_and_pagination(self):
        result = await self.call("cines_cerca", ciudad="Madrid", cine="nórte")
        self.assertEqual([c["id"] for c in result["cines"]], [42])
        other = await self.call("cines_cerca", ciudad="Madrid", cine="Sur")
        self.assertEqual(other["cines"], [])
        self.source.listings.return_value = [
            self.show | {"hour": h} for h in ("18:00", "17:00", "19:00")
        ]
        for tool in ("buscar_sesiones", "plan_movie", "compare_sessions"):
            with self.subTest(tool=tool):
                pages = [
                    await self.call(tool, ciudad="Madrid", fecha=DAY, inicio=i, limite=2)
                    for i in (0, 2, 4)
                ]
                self.assertEqual([p["hay_mas"] for p in pages], [True, False, False])
                self.assertEqual([p["inicio"] for p in pages], [0, 2, 4])
                self.assertEqual([p["total_encontrado"] for p in pages], [3, 3, 3])
                hours = [s["inicio"][11:16] for page in pages for s in page["sesiones"]]
                self.assertEqual(hours, ["17:00", "18:00", "19:00"])
                self.assertNotIn("recomendacion", pages[-1])
                if tool == "compare_sessions":
                    self.assertEqual(pages[1]["sesiones"][0]["diferencia_con_primera"]["inicio_min"], 0)
                if tool == "plan_movie":
                    self.assertIn("19:00", pages[1]["recomendacion"])

    async def test_building_and_surcharges(self):
        self.source.listings.return_value = []
        self.source.nearby.return_value = [
            venue(
                4593,
                "Neocine Premium Myrtea",
                "Murcia",
                "Centro Comercial El Tiro, Av. Severo Ochoa, s/n, 30100 Murcia",
                "30100",
            )
        ]
        data = await self.call("get_cinema", ciudad="Murcia", fecha=DAY, cine_id=4593)
        self.assertEqual(data["instalaciones"]["aforo_total"], 1366)
        self.assertTrue(data["instalaciones"]["tipo_fuente"])
        city = "Las Palmas de Gran Canaria"
        self.source.nearby.return_value = [
            venue(33228, "OCINE Premium 7 Palmas", city, "Av Pintor Felo Monzón, 44", "35019")
            | {"url_cartelera": "https://ocinepremium7palmas.es/cartellera"}
        ]
        result = await self.call("get_prices", ciudad=city, fecha=DAY, cines=[33228])
        rates = result["precios"][0]
        self.assertEqual(rates["suplemento_dolby_atmos_euros"], 1)
        self.assertEqual(rates["suplemento_3d_euros"], 2)
        self.assertEqual(rates["suplemento_screen_x_euros"], 2.5)
