"""Prueba sin red para un suministro autorizado. No registrar como fuente automática."""

import re
from datetime import date, timedelta

from bs4 import BeautifulSoup

from ..errors import SchemaError, UpstreamError
from ..planes import key
from .util import DAYS, EUROS, amount, dated, listing, text

HOME = "https://www.mk2cines.es/"
SLUGS = (
    "nervion-plaza-sevilla",
    "el-ingenio-velez-malaga",
    "bahia-de-cadiz-cadiz",
    "los-alcores-alcala-de-guadaira",
    "miramar-fuengirola",
    "luz-del-tajo-toledo",
    "el-tablero-cordoba",
    "malaga-nostrum-malaga",
)


def _page(html: str | None, slug: str) -> BeautifulSoup:
    if slug not in SLUGS:
        raise SchemaError("Sede de mk2 sin verificar.")
    if html is None:
        raise UpstreamError("No hay un suministro autorizado de mk2. Consulta su portada.")
    soup = BeautifulSoup(html, "html.parser")
    selected = soup.select("option[data-url][selected]")
    if len(selected) != 1 or selected[0].get("data-url") != "es/" + slug:
        raise SchemaError("La sede seleccionada de mk2 no coincide con la solicitada.")
    return soup


def _date(label: str, today: date) -> date:
    normalized = key(label)
    if normalized == "hoy":
        return today
    if normalized == "manana":
        return today + timedelta(days=1)
    match = re.fullmatch(r"([a-z]+) ([0-9]{1,2}) ([0-9]{1,2})", normalized)
    if not match:
        raise SchemaError("Fecha de mk2 no identificada.")
    day = dated(today, int(match[2]), int(match[3]), past=0, future=180)
    if match[1] != DAYS[day.weekday()]:
        raise SchemaError("Fecha y día de la semana de mk2 incompatibles.")
    return day


def _film(block, day: date, slug: str) -> list[dict]:
    titles = block.select(".peli p a[href] > b")
    if len(titles) != 1 or not key(text(titles[0])):
        raise SchemaError("Película de mk2 sin identificar.")
    title = text(titles[0])
    path = re.fullmatch(
        re.escape(HOME + "es/" + slug + "/") + r"([a-zA-Z0-9_-]+)", titles[0].parent["href"]
    )
    if not path:
        raise SchemaError("Ficha de película de otra sede o con ruta desconocida.")
    durations = [
        int(m[1])
        for p in block.select(".peli p")
        if (m := re.fullmatch(r"([0-9]{1,4}) minutos", text(p)))
    ]
    minutes = durations[0] if len(durations) == 1 and 0 < durations[0] <= 1440 else 0
    slots = block.select(".horas-cine a[data-ho]")
    if not slots or len(slots) != len(block.select(".horas-cine a")):
        raise SchemaError("Bloque de pases de mk2 no reconocido.")
    result = []
    for slot in slots:
        time = re.fullmatch(r"(?:(VOSE|3D|VOS|VO|Doblada)\s*)?([0-9]{2}:[0-9]{2})", text(slot))
        if not time:
            raise SchemaError("Hora o versión de mk2 no reconocida.")
        result.append(
            listing("mk2", path[1], title, day, time[2], minutes=minutes, version=time[1] or "")
        )
    return result


def parse_schedule(html: str | None, today: date, slug: str) -> list[dict]:
    """La referencia de hoy es la fecha local de la captura, nunca la de importación."""
    soup = _page(html, slug)
    labels = soup.select(".rotulo_dia[data-num]")
    if not labels or len(labels) != len(soup.select(".contenedor_cines")):
        raise SchemaError("Correspondencia de fechas de mk2 incompleta.")
    result = []
    previous = None
    seen = set()
    for label in labels:
        n = label["data-num"]
        day = _date(text(label), today)
        if not re.fullmatch(r"[0-9]{1,3}", n) or n in seen or (previous and day <= previous):
            raise SchemaError("Referencias de días de mk2 incoherentes.")
        seen.add(n)
        previous = day
        groups = soup.select(f".contenedor_cines.cines-{n}")
        if len(groups) != 1 or label.find_next_sibling() is not groups[0]:
            raise SchemaError("Falta el contenedor del día de mk2.")
        for block in groups[0].select(":scope > .horarios"):
            result.extend(_film(block, day, slug))
    if not result or len(result) != len(soup.select(".contenedor_cines .horas-cine a")):
        raise SchemaError("No se pudieron validar los pases de mk2.")
    return result


def parse_price(html: str | None, day: date, slug: str) -> dict:
    soup = _page(html, slug)
    tables = soup.select(".cine-precios table")
    if len(tables) != 1 or "precio miercoles no valido para festivos" not in key(
        text(soup.select_one(".cine-precios"))
    ):
        raise SchemaError("Condiciones de mk2 pendientes de revisión.")
    rows = [[text(td) for td in tr.select("td")] for tr in tables[0].select("tr")]
    if not rows or rows[0] != ["", "Entrada", "Con Tarjeta mk2"] or any(len(row) != 3 for row in rows):
        raise SchemaError("Columnas de mk2 no reconocidas.")
    prices = {}
    for name, ordinary, _ in rows[1:]:
        if name in ("Normal", "Miércoles*"):
            match = re.fullmatch(EUROS, ordinary)
            if not match or name in prices:
                raise SchemaError("Tarifa de mk2 no identificada.")
            prices[name] = amount(match[1])
    if len(prices) != 2:
        raise SchemaError("Tarifa general de mk2 incompleta.")
    return {
        "euros_no_festivo": prices["Miércoles*"] if day.weekday() == 2 else prices["Normal"],
        "euros_festivo": prices["Normal"],
        "condiciones": "Entrada normal o miércoles no festivo. Se excluyen matinales y descuentos con tarjeta.",
        "fuente": HOME,
    }


def parse_facility(html: str | None, slug: str) -> dict:
    soup = _page(html, slug)
    address = text(soup.select_one(".cine-acceso > p"))
    features = [
        text(p)
        for p in soup.select(".cine-servicios p")
        if re.fullmatch(r"Tecnología 3D|Sonido [0-9]\.[0-9](?: y [0-9]\.[0-9])?|Dolby Atmos", text(p))
    ]
    if not address or not features:
        raise SchemaError("Instalaciones de mk2 pendientes de verificación.")
    return {"direccion": address, "equipamiento": features, "fuente": HOME}


def schedule(today: date, slug: str, *, html: str | None = None) -> list[dict]:
    return parse_schedule(html, today, slug)


def price(day: date, slug: str, *, html: str | None = None) -> dict:
    return parse_price(html, day, slug)


def facility(slug: str, *, html: str | None = None) -> dict:
    return parse_facility(html, slug)
