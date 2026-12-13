"""Conectores opcionales de disponibilidad y rutas de Google."""

import json
import math
import os
import re
import sys
from datetime import UTC, datetime, timedelta

from . import oauth, planes
from .errors import NoRoute
from .tiempos import rfc3339

_CALENDAR = "www.googleapis.com"
_ROUTES = "routes.googleapis.com"
_MASK = "routes.duration"
_TRANSIT_MASK = (
    _MASK + ",routes.legs.steps.staticDuration,"
    "routes.legs.steps.transitDetails.stopDetails.departureTime,"
    "routes.legs.steps.transitDetails.stopDetails.arrivalTime"
)


def _post(host: str, path: str, headers: dict, body: dict) -> dict:
    status, raw = oauth.post(
        host,
        path,
        json.dumps(body).encode(),
        {"Content-Type": "application/json", **headers},
        use_proxy=host == _ROUTES,
    )
    if status != 200:
        raise RuntimeError(f"{host} devolvió HTTP {status}. Comprueba permisos y cuota")
    try:
        if len(raw) <= 2 << 20 and isinstance(obj := json.loads(raw), dict):
            return obj
    except (ValueError, RecursionError):
        pass
    raise RuntimeError(f"datos no válidos de {host}")


def _seconds(duration: str) -> float:
    # Google Routes representa Duration en segundos, con hasta nueve decimales.
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,9})?s", duration):
        raise ValueError
    return float(duration[:-1])


def _transit(route: dict, at: datetime, inbound: bool) -> float:
    first = last = None
    walk = 0.0
    for leg in route.get("legs", []):
        for step in leg.get("steps", []):
            details = step.get("transitDetails")
            if details is None:
                try:
                    walk += _seconds(step["staticDuration"])
                except (KeyError, ValueError, TypeError):
                    raise ValueError("falta el tiempo a pie del transbordo") from None
                continue
            try:
                stop = details["stopDetails"]
                departure = rfc3339(stop["departureTime"]).astimezone(UTC)
                arrival = rfc3339(stop["arrivalTime"]).astimezone(UTC)
                if arrival <= departure:
                    raise ValueError
                if first is None:
                    first = departure - timedelta(seconds=walk)
            except (TypeError, KeyError, ValueError, OverflowError):
                raise ValueError("horario de transporte incompleto") from None
            last, walk = arrival, 0.0
    if first is not None:
        last += timedelta(seconds=walk)
        if inbound and last <= at:
            return (at - first).total_seconds()
        if not inbound and first >= at:
            return (last - at).total_seconds()
    raise NoRoute("no hay una ruta compatible con el horario")


class Services:
    def __init__(self, demo: bool = False):
        self.demo = demo

    def free_busy(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        if self.demo:
            raise RuntimeError("la demo no consulta Google Calendar")
        token = os.getenv("CINES_GOOGLE_TOKEN") or oauth.access_token()
        obj = _post(
            _CALENDAR,
            "/calendar/v3/freeBusy",
            {"Authorization": f"Bearer {token}"},
            {
                "timeMin": planes.stamp(start.astimezone(UTC)),
                "timeMax": planes.stamp(end.astimezone(UTC)),
                "items": [{"id": "primary"}],
            },
        )
        calendars = obj.get("calendars")
        calendar = None
        if isinstance(calendars, dict):
            # El alias primary también puede volver expandido al ID de la cuenta.
            calendar = calendars.get("primary")
            if "primary" not in calendars and len(calendars) == 1:
                calendar = next(iter(calendars.values()))
        if (
            not isinstance(calendar, dict)
            or calendar.get("errors")
            or not isinstance(calendar.get("busy"), list)
        ):
            raise RuntimeError("Google Calendar no confirmó la disponibilidad del calendario principal")
        intervals = []
        try:
            for item in calendar["busy"]:
                a, b = rfc3339(item["start"]), rfc3339(item["end"])
                if a >= b or a == datetime.min.replace(tzinfo=UTC):
                    raise ValueError
                intervals.append((a, b))
        except (ValueError, KeyError, TypeError, OverflowError):
            raise RuntimeError("intervalo de calendario no válido") from None
        return intervals

    @staticmethod
    def _leg(key: str, origin: dict, destination: dict, mode: str, at: datetime, inbound: bool) -> int:
        body = {"origin": origin, "destination": destination, "travelMode": mode, "regionCode": "ES"}
        mask = _MASK
        if mode == "TRANSIT":
            mask = _TRANSIT_MASK
            body["arrivalTime" if inbound else "departureTime"] = planes.stamp(at.astimezone(UTC))
        obj = _post(
            _ROUTES,
            "/directions/v2:computeRoutes",
            {"X-Goog-Api-Key": key, "X-Goog-FieldMask": mask},
            body,
        )
        routes = obj.get("routes")
        if routes is None or routes == []:
            raise NoRoute("no hay una ruta compatible con el horario")
        if not isinstance(routes, list) or not isinstance(routes[0], dict):
            raise RuntimeError(f"datos no válidos de {_ROUTES}")
        if mode == "TRANSIT":
            try:
                seconds = _transit(routes[0], at.astimezone(UTC), inbound)
            except (TypeError, OverflowError, AttributeError):
                raise ValueError("horario de transporte incompleto") from None
        else:
            try:
                seconds = _seconds(routes[0]["duration"])
            except (KeyError, ValueError, TypeError):
                raise ValueError("ruta sin duración") from None
        if not 0 < seconds <= 36000:
            raise ValueError("duración de ruta fuera del rango admitido")
        return math.ceil(seconds / 60)

    def travel(
        self, q: dict, cinema: dict, mode: str, start: datetime, end: datetime
    ) -> tuple[int, int]:
        if self.demo:
            raise RuntimeError("la demo no consulta Google Routes")
        key = os.getenv("CINES_MAPS_KEY")
        if not key:
            raise RuntimeError(
                "falta CINES_MAPS_KEY para Google Routes. También puedes usar --ida y --vuelta"
            )
        lat, lon = planes.coords(q.get("coords", ""))
        origin = {"location": {"latLng": {"latitude": lat, "longitude": lon}}}
        name = cinema["nombre"]
        destination = {
            "address": f"{name}, {cinema.get('direccion', '')}, {cinema.get('localidad_nombre', '')}, España"
        }
        travel_mode = {"coche": "DRIVE", "pie": "WALK", "transporte": "TRANSIT"}[mode]
        direction = "ida a"
        try:
            outbound = self._leg(key, origin, destination, travel_mode, start, True)
            direction = "regreso de"
            return outbound, self._leg(key, destination, origin, travel_mode, end, False)
        except (ValueError, RuntimeError) as exc:
            raise type(exc)(f"{direction} {name}: {exc}") from None


def command(args: list[str]) -> None:
    store = "almacén protegido de Windows" if sys.platform == "win32" else "llavero"
    match args[1:]:
        case ["conectar", path]:
            oauth.connect(path)
            print("Calendario conectado. Usa --agenda para comprobar tu disponibilidad.")
        case ["estado"]:
            if oauth.linked():
                print(f"Hay una autorización en el {store}. La consulta de estado es local.")
            else:
                print(f"Sin cuenta guardada en el {store}.")
        case ["desconectar"]:
            oauth.disconnect()
            print(f"No quedan credenciales de CINES en el {store}.")
        case _:
            raise ValueError("uso: cines calendario conectar RUTA_JSON | estado | desconectar")
    if os.getenv("CINES_GOOGLE_TOKEN"):
        print(
            "CINES_GOOGLE_TOKEN está definido y tiene prioridad para --agenda. Desconectar no cambia esa variable."
        )
