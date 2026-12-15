"""Fechas y restricciones horarias para sesiones y desplazamientos."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from json import dumps

from .coincidencias import check_format, key
from .errors import UsageError


def day(value: str, tz: tzinfo, now: datetime | None = None) -> str:
    today = (now or datetime.now(UTC)).astimezone(tz).date()
    relative = key(value)
    if value == "" or relative in ("hoy", "today"):
        return today.isoformat()
    if relative in ("manana", "tomorrow"):
        return (today + timedelta(days=1)).isoformat()
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise UsageError("usa hoy, mañana o YYYY-MM-DD")


def stamp(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_local(day: str, clock: str, tz: tzinfo) -> datetime:
    """Rechaza horas inexistentes o repetidas en los cambios de horario."""
    if len(clock) == 5:
        clock += ":00"
    value = f"{day}T{clock}"
    try:
        wall = datetime.fromisoformat(value)
        if wall.isoformat(timespec="seconds") != value or wall.tzinfo is not None:
            raise ValueError
        local = wall.replace(tzinfo=tz)
        if local.astimezone(UTC).astimezone(tz) != local:
            raise ValueError
    except (ValueError, OverflowError):
        raise UsageError(f"hora local no válida {dumps(value, ensure_ascii=False)} en {tz}") from None
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        raise UsageError(f'hora ambigua por cambio de horario "{value}"')
    return local


def shift(dt: datetime, minutes: int) -> datetime:
    # La duración se mide en tiempo transcurrido, incluso si cambia el huso.
    return (dt.astimezone(UTC) + timedelta(minutes=minutes)).astimezone(dt.tzinfo)


def rfc3339(value: str) -> datetime:
    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:[.,][0-9]+)?(?:Z|[+-][0-9]{2}:[0-5][0-9])",
        value,
    ):
        raise ValueError
    return datetime.fromisoformat(value)


def _occupied(raw: str, date_str: str, tz: tzinfo) -> tuple[datetime, datetime]:
    try:
        if "/" in raw:
            a, b = raw.split("/", 1)
            start, end = rfc3339(a), rfc3339(b)
        else:
            a, b = raw.split("-", 1)
            start, end = parse_local(date_str, a, tz), parse_local(date_str, b, tz)
            if end < start:
                end += timedelta(days=1)
        if end > start:
            return start, end
    except (ValueError, OverflowError):
        pass
    raise UsageError("intervalo ocupado no válido. Usa HH:MM-HH:MM o RFC3339/RFC3339")


@dataclass
class Constraints:
    date: str
    extra: int
    tags: list[str]
    earliest: datetime | None
    latest: datetime | None
    deadline: datetime | None
    busy: list[tuple[datetime, datetime]]
    early: int = 0

    def fits(self, now: datetime, leave: datetime, back: datetime | None) -> bool:
        # Dos horas con el mismo tzinfo se compararían por reloj de pared.
        departure = leave.astimezone(UTC)
        if departure < now.astimezone(UTC):
            return False
        if back is None:
            return not (self.deadline or self.busy)
        arrival = back.astimezone(UTC)
        if self.deadline and arrival > self.deadline:
            return False
        return not any(departure < end and arrival > start for start, end in self.busy)


def constraints(q: dict, tz: tzinfo, now: datetime | None = None) -> Constraints:
    date_str = day(q.get("fecha", ""), tz, now)
    extra = q.get("margen")
    if extra is None:
        extra = 15
    out, back = q.get("ida", 0), q.get("vuelta", 0)
    if not (0 <= extra <= 180 and 0 <= out <= 600 and 0 <= back <= 600):
        raise UsageError("margen de 0 a 180 min y trayectos de 0 a 600 min")
    early = q.get("antelacion", 0)
    if type(early) is not int or not 0 <= early <= 180:
        raise UsageError("antelación de 0 a 180 min")
    if not 0 <= q.get("limite", 0) <= 100:
        raise UsageError("límite de 1 a 100")
    offset = q.get("inicio", 0)
    if type(offset) is not int or not 0 <= offset <= 10000:
        raise UsageError("inicio de 0 a 10000 sesiones")
    if mode := q.get("modo"):
        if mode not in ("pie", "coche", "transporte"):
            raise UsageError("usa pie, coche o transporte")
        if not q.get("coords") or out or back:
            raise UsageError("--modo requiere --coords y es incompatible con --ida o --vuelta")
    if q.get("pelicula") and (q.get("pendientes") or q.get("estrenos")):
        raise UsageError("consulta la película por separado o usa el listado de pendientes o estrenos")
    tags = check_format(q.get("formato", ""))
    earliest = parse_local(date_str, q["desde"], tz) if q.get("desde") else None
    latest = parse_local(date_str, q["hasta"], tz) if q.get("hasta") else None
    if earliest and latest and latest < earliest:
        raise UsageError("--hasta debe ser posterior o igual a --desde el mismo día")
    deadline = None
    if value := q.get("antes_de"):
        date_part, sep, clock = value.partition("T")
        deadline = parse_local(date_part, clock, tz) if sep else parse_local(date_str, value, tz)
    busy = [_occupied(raw, date_str, tz) for raw in q.get("ocupado", [])]
    return Constraints(date_str, extra, tags, earliest, latest, deadline, busy, early)


def validate_filters(q: dict) -> None:
    """Comprueba la sintaxis antes de consultar la zona real de los cines."""
    constraints(q, UTC)
