"""Exercise the installed stdio server with a private demo profile and no network."""

import json
import os
import subprocess
import tempfile
from pathlib import Path


def check(proc):
    def rpc(method, params, number=None):
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if number is not None:
            msg["id"] = number
        print(json.dumps(msg), file=proc.stdin, flush=True)
        if number is None:
            return
        for line in proc.stdout:
            response = json.loads(line)
            if response.get("id") == number:
                assert "error" not in response, response
                return response["result"]
        raise RuntimeError("CINES cerró el canal MCP antes de responder")

    rpc(
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "cines-smoke", "version": "1"},
        },
        1,
    )
    rpc("notifications/initialized", {})
    tools = rpc("tools/list", {}, 2)["tools"]
    writes = {t["name"] for t in tools if not t["annotations"].get("readOnlyHint")}
    assert writes == {"create_alert"}, writes
    title = "La última órbita"
    requests = {
        "cines_cerca": {"radio": 1},
        "buscar_sesiones": {"pelicula": title, "desde": "20:00"},
        "get_movie": {"pelicula": title},
        "get_cinema": {"cine_id": 2},
        "get_releases": {"fecha": "mañana", "dias": 2},
        "get_watchlist": {"limite": 1},
        "plan_movie": {
            "pendientes": True,
            "formato": "VOSE",
            "formato_preferido": "IMAX",
            "ocupado": ["17:00-19:00"],
            "ida": 15,
            "vuelta": 20,
            "antelacion": 10,
            "antes_de": "23:30",
            "criterio": "regreso",
        },
        "compare_sessions": {"pelicula": title, "criterio": "inicio"},
        "get_prices": {"ciudad": "Madrid"},
        "get_ticket_link": {"pelicula": title, "hora": "20:30"},
        "create_alert": {"hora": "10:00", "confirmar": True},
    }
    assert {t["name"] for t in tools} == set(requests)
    results = {}
    for n, (name, args) in enumerate(requests.items(), start=3):
        data = rpc("tools/call", {"name": name, "arguments": args}, n)
        assert not data.get("isError"), (name, data)
        results[name] = data["structuredContent"]
    plans = results["plan_movie"]["sesiones"]
    assert len(plans) == 1 and "T22:53:" in plans[0]["regreso_estimado"], plans
    assert "T20:05:" in plans[0]["salir"] and "T20:20:" in plans[0]["llegar_antes_de"], plans
    assert results["create_alert"]["instalada"] is False
    assert results["get_ticket_link"]["estado"] == "sin_enlace"
    assert results["get_watchlist"]["hay_mas"] is True
    print(f"MCP · {len(tools)} herramientas comprobadas en modo demo")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, CINES_HOME=home)
        example = Path(__file__).resolve().parents[1] / "ejemplos"
        subprocess.run(["cines", "letterboxd", "vincular", example], env=env, check=True)
        with subprocess.Popen(
            ["cines", "mcp", "--demo"],
            env=env,
            text=True,
            encoding="utf-8",
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc:
            try:
                check(proc)
            finally:
                proc.stdin.close()
                assert proc.wait(timeout=15) == 0
