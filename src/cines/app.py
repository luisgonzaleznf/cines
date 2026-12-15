"""Aplicación compartida entre la terminal y el servidor MCP."""

import os
from datetime import UTC, datetime

from . import cartelera, perfil, planes
from .errors import UsageError
from .plazo import budget, remaining
from .recintos import Combined, selected


def config() -> dict:
    try:
        return perfil.config()
    except (OSError, ValueError, RuntimeError) as exc:
        raise RuntimeError("no se pudo leer el perfil local") from exc


class App:
    def __init__(self, demo=False, *, source=None, services=None, now=None):
        self.demo = demo
        self.source = (
            source
            if source is not None
            else (cartelera.Demo() if demo else Combined(cartelera.Client()))
        )
        self.services = services
        self.now = now

    def place(self, q: dict, cfg: dict) -> dict:
        q = q.copy()
        if self.demo:
            q.update(ciudad="Madrid", coords="")
        else:
            saved = cfg.get("ubicacion", {})
            if not (q.get("ciudad") or q.get("coords")):
                q.update(ciudad=saved.get("ciudad", ""), coords=saved.get("coords", ""))
            if not q.get("radio"):
                q["radio"] = saved.get("radio", 0)
        return planes.validate_place(q)

    def near(self, q: dict) -> dict:
        if q.get("cine") and not planes.key(q["cine"]):
            raise UsageError("indica parte del nombre del cine")
        with budget(30):
            data = planes.nearby(self.place(q, config()), self.source, self.demo)
            if q.get("cine"):
                data["cines"] = [c for c in data["cines"] if selected(q, c)]
                if not data["cines"]:
                    data.setdefault("avisos", []).append(
                        "No hay cines verificados con esos filtros y radio."
                    )
            return data

    def area(self, q: dict, *, prices=False):
        place = self.place(q, config())
        date = q.get("fecha") or ("mañana" if self.demo and not prices else "")
        now = self.now or datetime.now(UTC)
        planes.day(date, UTC, now)
        area = planes.nearby(place, self.source, self.demo)
        tz = planes.zone(place, area["cines"])
        return area, now.astimezone(tz), planes.day(date, tz, now)

    def find(self, q: dict, alert=False, notify=None, *, all_results=False) -> dict:
        cfg = config()
        q = self.place(q, cfg)
        if self.demo and not q.get("fecha"):
            q["fecha"] = "mañana"
        planes.validate_filters(q)
        watchlist = perfil.load(cfg) if q.get("pendientes") else None
        services = self.services
        if not self.demo and services is None and (q.get("agenda") or q.get("modo")):
            if q.get("modo") and not os.getenv("CINES_MAPS_KEY"):
                raise RuntimeError(
                    "falta CINES_MAPS_KEY para Google Routes. Puedes indicar --ida y --vuelta"
                )
            from .google import Services

            services = Services()
        with budget(70):
            try:
                result = planes.search(
                    q,
                    self.source,
                    demo=self.demo,
                    watchlist=watchlist,
                    services=services,
                    all_results=alert or all_results,
                    now=self.now,
                )
            except UsageError as exc:
                # Go distingue las opciones inválidas (2) de los fallos al
                # aplicar las reglas a la cartelera y su zona horaria (1).
                raise RuntimeError(str(exc)) from exc
            remaining()
        if alert:
            perfil.deliver(q, result, self.demo, q.get("limite", 10), notify)
        return result
