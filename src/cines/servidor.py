"""Transporte MCP. tools.json conserva el contrato de la versión Go de referencia."""

import asyncio
import json
from importlib.resources import files

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from . import __version__, avisos, catalogo, ranking
from .app import App
from .plazo import budget, remaining


def build_server(app: App) -> Server:
    contract = json.loads(files("cines").joinpath("tools.json").read_text(encoding="utf-8"))
    definitions = [types.Tool.model_validate(item) for item in contract["tools"]]
    operations = {
        "cines_cerca": app.near,
        "buscar_sesiones": app.find,
        "get_movie": lambda q: catalogo.movie(app, q),
        "get_cinema": lambda q: catalogo.cinema(app, q),
        "get_releases": lambda q: catalogo.releases(app, q),
        "get_watchlist": catalogo.watchlist,
        "get_prices": lambda q: catalogo.prices(app, q),
        "get_ticket_link": lambda q: catalogo.ticket(app, q),
        "plan_movie": lambda q: ranking.plan(app, q),
        "compare_sessions": lambda q: ranking.plan(app, q, compare=True),
        "create_alert": lambda q: avisos.create_alert(q, app.demo),
    }
    if set(operations) != {item.name for item in definitions}:
        raise RuntimeError("El contrato MCP no coincide con las herramientas implementadas.")
    server = Server("cines", version=__version__, instructions=contract["instructions"])

    @server.list_tools()
    async def tools() -> list[types.Tool]:
        return definitions

    @server.call_tool()
    async def call(name: str, arguments: dict):
        if name not in operations:
            raise ValueError("herramienta desconocida")
        # En el contrato original un campo opcional nulo equivale a omitirlo.
        arguments = {key: value for key, value in arguments.items() if value is not None}
        try:
            # La validación JSON Schema de entrada y salida corre a cargo del SDK.
            seconds = {"get_movie": 25, "get_cinema": 40, "get_releases": 60, "cines_cerca": 30}.get(
                name, 70
            )
            with budget(seconds):
                async with asyncio.timeout(seconds):
                    data = await asyncio.to_thread(operations[name], arguments)
                    remaining()
        except TimeoutError:
            return types.CallToolResult(
                isError=True,
                content=[types.TextContent(type="text", text="Tiempo de consulta agotado.")],
            )
        except (ValueError, RuntimeError) as exc:
            return types.CallToolResult(
                isError=True, content=[types.TextContent(type="text", text=str(exc))]
            )
        except Exception:
            # No exponer trazas, variables de entorno ni rutas del perfil al agente.
            return types.CallToolResult(
                isError=True,
                content=[
                    types.TextContent(type="text", text="No se pudo completar la operación en CINES.")
                ],
            )
        return [types.TextContent(type="text", text=json.dumps(data, ensure_ascii=False))], data

    return server


async def serve(app: App):
    server = build_server(app)
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())
