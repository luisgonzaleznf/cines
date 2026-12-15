"""Compare a Go reference with a Python candidate, always on isolated demo data."""

import argparse
import difflib
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TITLE = "La última órbita"
GO_FORMATS = "VOSE, IMAX, 4DX, Dolby, doblada o 3D"
CURRENT_FORMATS = "VOSE, SUB ESP, IMAX, 4DX, Dolby, doblada o 3D"
MCP_CASES = [
    ("cines_cerca", {"radio": 1}),
    ("buscar_sesiones", {"pelicula": TITLE, "desde": "20:00"}),
    ("get_movie", {"pelicula": TITLE}),
    ("get_cinema", {"cine_id": 2}),
    ("get_releases", {"fecha": "mañana", "dias": 2}),
    ("get_watchlist", {"limite": 1}),
    (
        "plan_movie",
        {
            "pendientes": True,
            "formato": "VOSE",
            "formato_preferido": "IMAX",
            "ocupado": ["17:00-19:00"],
            "ida": 15,
            "vuelta": 20,
            "antes_de": "23:30",
            "criterio": "regreso",
        },
    ),
    ("compare_sessions", {"pelicula": TITLE, "criterio": "inicio"}),
    ("get_prices", {"ciudad": "Madrid"}),
    ("get_ticket_link", {"pelicula": TITLE, "hora": "20:30"}),
    ("create_alert", {"hora": "10:00", "confirmar": True}),
    ("get_ticket_link", {"pelicula": TITLE}),
    ("get_watchlist", {"titulo": "proxima", "inicio": 1}),
    ("get_cinema", {"cine": "Desconocido"}),
    ("get_prices", {"cines": [999]}),
    ("plan_movie", {"criterio": "trayecto", "ida": 0, "vuelta": 0}),
    ("compare_sessions", {"criterio": "regreso", "vuelta": 8, "formato_preferido": "IMAX"}),
    ("plan_movie", {"criterio": "cercania", "cines": [2], "peliculas": [11]}),
    ("get_releases", {"solo_proximos": True}),
    ("get_movie", {"pelicula": TITLE, "anio": 1911}),
    ("get_watchlist", {"limite": 0}),
    ("create_alert", {"hora": "32:10"}),
    ("plan_movie", {"criterio": "regreso"}),
    ("get_ticket_link", {"pelicula": TITLE, "hora": "27:99"}),
    ("get_cinema", {}),
    ("buscar_sesiones", {"ocupado": None}),
    ("get_prices", {"cines": None}),
    ("get_releases", {"dias": None}),
    ("plan_movie", {"ida": None, "limite": None}),
    ("get_watchlist", {"limite": None}),
    ("compare_sessions", {"peliculas": None}),
]
CLI_CASES = [
    ["cinemas", "Madrid", "--radius", "1"],
    ["cerca", "--ciudad", "Madrid", "--texto"],
    ["search", "Madrid", TITLE, "-d", "tomorrow", "--after", "20:00", "--limit", "1"],
    ["buscar", TITLE, "--ciudad", "Madrid", "--fecha", "mañana", "--desde", "20:00", "--limite", "1"],
    [
        "search",
        "--format",
        "VOSE,IMAX",
        "Madrid",
        "--busy",
        "17:00-19:00",
        "--outbound",
        "15",
        "--return",
        "20",
        "--arrive-by",
        "23:30",
        "--text",
    ],
    ["cartelera", "--ciudad", "Madrid", "--margen", "0", "--limite", "2"],
    ["search", "Madrid", "--vose", "--after", "22:30", "--text"],
    ["releases", "Madrid"],
    ["estrenos", "--ciudad", "Madrid", "--texto"],
    ["watchlist", "Madrid"],
    ["pendientes", "--estrenos"],
    ["alerts", "Madrid"],
    ["alertas"],
    ["open", "Madrid", TITLE, "--time", "20:30", "--no-browser"],
    ["open", "Madrid", TITLE, "--limit", "1", "--no-browser"],
    ["watch", "Madrid", "--once"],
    ["watch", "Madrid", "--once", "--watchlist"],
    ["buscar"],
    ["search", "Madrid", "--limit", "0"],
    ["watch", "Madrid", "--interval", "4m"],
    ["open", "Madrid", TITLE, "--browser", "--no-browser"],
    ["search", "Madrid", "--json", "--text"],
    ["search", "Madrid", "--format", "inventado"],
    ["search", "Madrid", "--fecha", "ayer"],
    ["cartelera", "--agenda"],
    ["cartelera", "--fecha", "2026-03-29", "--desde", "02:30"],
    ["search", "Madrid", "--badflag"],
    ["watch", "Madrid", "--once", "--interval", ".5h"],
    ["search", "Madrid", "--d", "tomorrow", "-vose=true", "--calendar=false"],
]


def run(exe, env, args, expected=0):
    proc = subprocess.run([exe, *args], env=env, capture_output=True, text=True, timeout=20, check=False)
    if expected is not None and proc.returncode != expected:
        raise RuntimeError(f"{args[0]} terminó con {proc.returncode}: {proc.stderr}")
    return proc


def server(exe, env, contract_only=False):
    with subprocess.Popen(
        [exe, "mcp", "--demo"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as proc:
        timer = threading.Timer(60, proc.kill)
        timer.start()
        serial = 0

        def request(method, params, notify=False):
            nonlocal serial
            serial += 1
            msg = {"jsonrpc": "2.0", "method": method, "params": params}
            if not notify:
                msg["id"] = serial
            print(json.dumps(msg), file=proc.stdin, flush=True)
            if notify:
                return
            for line in proc.stdout:
                data = json.loads(line)
                if data.get("id") == serial:
                    if "error" in data:
                        raise AssertionError(data["error"])
                    return data["result"]
            raise RuntimeError("el servidor cerró el canal antes de responder")

        try:
            init = request(
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "parity", "version": "1"},
                },
            )
            request("notifications/initialized", {}, True)
            tools = request("tools/list", {})["tools"]
            result = {
                "instructions": init["instructions"],
                "tools": sorted(tools, key=lambda t: t["name"]),
            }
            if contract_only:
                return result
            for i, (name, args) in enumerate(MCP_CASES):
                data = request("tools/call", {"name": name, "arguments": args})
                if data.get("isError"):
                    record = {"error": data["content"][0]["text"]}
                else:
                    record = data["structuredContent"]
                    record.pop("consultado_en", None)
                result[f"mcp {i} {name}"] = record
            return result
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
            finally:
                timer.cancel()


def isolated(home):
    return {k: v for k, v in os.environ.items() if not k.startswith("CINES_")} | {"CINES_HOME": home}


def capture(exe):
    with tempfile.TemporaryDirectory() as home:
        env = isolated(home)
        run(exe, env, ["letterboxd", "vincular", str(ROOT / "ejemplos")])
        result = server(exe, env)
        for i, args in enumerate(CLI_CASES):
            proc = run(exe, env, [*args, "--demo"], expected=None)
            raw = proc.stdout
            if raw and not ({"--text", "--texto"} & set(args)):
                raw = json.loads(raw)
                raw.pop("consultado_en", None)
            result[f"cli {i} {args[0]}"] = (proc.returncode, raw, proc.stderr)
        return result


def shared_profile(reference, candidate):
    with tempfile.TemporaryDirectory() as home:
        env = isolated(home)
        run(reference, env, ["config", "set", "ciudad", "Béjar"])
        csv_file = Path(home) / "watchlist.csv"
        csv_file.write_text("Name,Year\nThe Last Orbit,2026\nHotel Bruma,2026\n", encoding="utf-8")
        run(reference, env, ["letterboxd", "vincular", str(csv_file)])
        run(candidate, env, ["config", "set", "radio", "12"])
        cfg = json.loads(run(reference, env, ["config", "ver"]).stdout)
        assert cfg == {"ciudad": "Béjar", "radio": 12}, cfg
        args = ["alerts", "Madrid", "--demo"]
        first = json.loads(run(reference, env, [*args, "--limit", "1"]).stdout)
        rest = json.loads(run(candidate, env, args).stdout)
        again = json.loads(run(reference, env, args).stdout)
        observed = [[s["pelicula_id"] for s in r["sesiones"]] for r in (first, rest, again)]
        assert observed == [[10], [11], []], observed
        assert not (Path(home) / "alertas.json").exists()


def compatible_schema(previous, current):
    """Only allow additive, optional schema properties. Keep every existing constraint."""
    if isinstance(previous, list):
        return (
            isinstance(current, list)
            and len(previous) == len(current)
            and all(compatible_schema(a, b) for a, b in zip(previous, current))
        )
    if isinstance(previous, dict):
        if not isinstance(current, dict) or previous.keys() != current.keys():
            return False
        for key, old in previous.items():
            if (
                key == "description"
                and old == f"Exigir todas las etiquetas separadas por coma. {GO_FORMATS}."
            ):
                if current[key] == old.replace(GO_FORMATS, CURRENT_FORMATS):
                    continue
            # Las descripciones de las herramientas cambian al ampliar cobertura
            # y plataformas. Se siguen comparando esquemas y anotaciones.
            if key == "description" and previous.get("name") in {
                "get_cinema",
                "get_prices",
                "create_alert",
            }:
                if not isinstance(current[key], str) or not current[key].strip():
                    return False
                continue
            if key == "properties":
                if not all(
                    name in current[key] and compatible_schema(rule, current[key][name])
                    for name, rule in old.items()
                ):
                    return False
            elif not compatible_schema(old, current[key]):
                return False
        return True
    return previous == current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference")
    parser.add_argument("candidate")
    args = parser.parse_args()
    base = capture(args.reference)
    new = capture(args.candidate)
    bad = []
    for name, value in base.items():
        # La lista de opciones del error añade un formato. El código de salida,
        # el valor rechazado y todo el resto del mensaje deben seguir intactos.
        if name.startswith("cli ") and value[0] and GO_FORMATS in value[2]:
            value = (value[0], value[1], value[2].replace(GO_FORMATS, CURRENT_FORMATS))
        if name == "tools" and compatible_schema(value, new[name]):
            continue
        if new[name] != value:
            bad.append(name)

            def lines(v):
                return json.dumps(v, ensure_ascii=False, indent=2, sort_keys=True).splitlines()

            print(name)
            print(
                "\n".join(
                    difflib.unified_diff(
                        lines(value), lines(new[name]), "Go", "Python", n=1, lineterm=""
                    )
                )[:1400]
            )
    if bad:
        raise SystemExit(f"Diferencias en {len(bad)} casos: {bad}")
    shared_profile(args.reference, args.candidate)
    print(
        f"Paridad · {len(CLI_CASES)} casos CLI, {len(MCP_CASES)} llamadas MCP, esquemas e historial Go → Python → Go"
    )


if __name__ == "__main__":
    main()
