"""Comparación de tarifas públicas para adultos sin descuentos."""

import re
from datetime import date
from xml.etree import ElementTree as ET

from .planes import key
from .salas import fetch_page

_RENOIR_MADRID = "https://www.cinesrenoir.com/precios/madrid/"
_RENOIR_BARCELONA = "https://www.cinesrenoir.com/precios/barcelona/"
_VERDI_MADRID = "https://madrid.cines-verdi.com/precios"
_SOURCES = {
    ("madrid", 16988767): _RENOIR_MADRID,
    ("madrid", 16988768): _RENOIR_MADRID,
    ("madrid", 16988769): _RENOIR_MADRID,
    ("madrid", 16988770): _VERDI_MADRID,
    ("barcelona", 16750119): _RENOIR_BARCELONA,
}
_RENOIR_TERMS = (
    "Taquilla Renoir. Lunes y miércoles no festivos, día del espectador. Martes y jueves no festivos, "
    "tarifa laboral. De viernes a domingo y festivos, tarifa de fin de semana. Se excluyen pases "
    "especiales y descuentos de internet."
)
_VERDI_TERMS = (
    "Precio ordinario Verdi. Tarifas de lunes, de martes a viernes y de fin de semana o festivo. "
    "Se excluyen descuentos con carné. Las matinales tienen tarifa propia excepto los lunes. "
    "Prevalece el importe al comprar."
)


def _section(page: str, heading: str, tag: str) -> ET.Element:
    # Si falta esta sección, no tomar el precio de la siguiente (socios, niños...).
    _, found, tail = page.partition(heading)
    before, start, tail = tail.partition("<" + tag)
    body, end, _ = tail.partition(f"</{tag}>")
    if not found or not start or not end or "<h" in before or start in body:
        raise ValueError("sección de tarifas no identificada")
    fragment = (start + body + end).replace("<br>", "").replace("&nbsp;", " ")
    return ET.fromstring(fragment)


def _euros(text: str) -> float:
    match = re.fullmatch(r"([1-9][0-9]?[,.][0-9]{2})\s*€", text.strip())
    if not match:
        raise ValueError("precio no reconocido")
    return float(match[1].replace(",", "."))


def _renoir(page: str, weekday: int) -> tuple[float, float, str]:
    table = _section(page, ">Precios para no socios</h5>", "table")
    rows = [row.findall("td") for row in table.findall("tbody/tr")]
    if len(rows) < 4 or any(len(row) != 5 for row in rows):
        raise ValueError("tabla de Renoir no reconocida")
    if [c.text for c in rows[0][1:]] != ["NOMBRE", "VALIDEZ", "TAQUILLA", "PILLALAS.COM"]:
        raise ValueError("columnas de Renoir no reconocidas")
    labels = {
        "Laboral": "Martes y Jueves. No festivos",
        "Día del espectador": "Lunes y Miércoles no festivos",
        "Fin de semana y festivos": "Viernes, Sábado, Domingo y festivos",
    }
    rates = {}
    for badge, label, validity, box_office, _ in rows[1:]:
        if "".join(badge.itertext()):
            continue
        name = label.text
        if name not in labels or name in rates or validity.text != labels[name] or len(box_office):
            raise ValueError("condiciones de Renoir no reconocidas")
        rates[name] = _euros(box_office.text or "")
    if rates.keys() != labels.keys():
        raise ValueError("tarifas de Renoir incompletas")
    weekend = rates["Fin de semana y festivos"]
    ordinary = (rates["Día del espectador"], rates["Laboral"])[weekday % 2] if weekday < 4 else weekend
    return ordinary, weekend, _RENOIR_TERMS


def _verdi(page: str, weekday: int) -> tuple[float, float, str]:
    items = _section(page, ">Precio ordinario</h2>", "dl").findall("div")
    labels = ["Lunes", "Martes a viernes", "Sábados, domingos y festivos", "Matinales"]
    if [item.findtext("dt") for item in items] != labels:
        raise ValueError("tarifas de Verdi no reconocidas")
    notes = items[3].findall("dd")
    if len(notes) != 2 or notes[1].text != "excepto los lunes":
        raise ValueError("condiciones de las matinales no reconocidas")
    # El primer dd indica el precio ordinario. Los siguientes son descuentos.
    monday, work, weekend = (_euros(item.findtext("dd") or "") for item in items[:3])
    return (monday if weekday == 0 else work if weekday < 5 else weekend), weekend, _VERDI_TERMS


def _fetch(url: str, weekday: int) -> tuple[float, float, str] | None:
    page = fetch_page(url, timeout=6, limit=512 << 10)
    try:
        return _verdi(page, weekday) if url == _VERDI_MADRID else _renoir(page, weekday)
    except (ValueError, ET.ParseError):
        return None


def compare(cinemas: list[dict], day: str, demo: bool = False) -> list[dict]:
    from . import programacion, recintos, registro, tarifas_extra

    weekday = date.fromisoformat(day).weekday()
    pages = {}
    timestamps = {}
    result = []
    for cinema in cinemas:
        city, cid = cinema["localidad_nombre"], cinema["id"]
        price = {"cine_id": cid, "cine": cinema["nombre"], "ciudad": city, "km": cinema["distancia_km"]}
        if "recinto_id" in cinema:
            price["recinto_id"] = cinema["recinto_id"]
        site = recintos.site_of(cinema) if not demo else None
        local = programacion.site_prices(site, day) if site else None
        url = _SOURCES.get((key(city), cid)) or tarifas_extra.source(cinema)
        if demo:
            rate = 7.5 if cid == 2 else 8
            price.update(
                euros_no_festivo=rate,
                euros_festivo=rate + 1,
                condiciones="Tarifa ficticia de demostración.",
            )
        elif local:
            price.update(local)
        elif url in tarifas_extra.DATED:
            price.update(fuente=url, **tarifas_extra.dated(url, day))
        elif not url:
            price["condiciones"] = "Sin dato. No hay una fuente de tarifas verificada para este cine."
            if cinema.get("url_cartelera"):
                price["fuente"] = cinema["url_cartelera"]
                price["condiciones"] += " Consulta la web del exhibidor."
        else:
            price["fuente"] = url
            # Los fallos también se recuerdan, solo durante esta comparación.
            if url not in pages:

                def read(url=url):
                    if url not in _SOURCES.values():
                        return tarifas_extra.parse(url, fetch_page(url, timeout=6, limit=512 << 10), day)
                    rate = _fetch(url, weekday)
                    if not rate:
                        raise ValueError("Tarifa sin confirmar")
                    ordinary, holiday, conditions = rate
                    return dict(euros_no_festivo=ordinary, euros_festivo=holiday, condiciones=conditions)

                try:
                    if cinema.get("recinto_id"):
                        pages[url], timestamps[url] = registro.cached(
                            f"tarifa-v2:{url}:{day}", 86400, read
                        )
                    else:
                        pages[url] = read()
                except (registro.Unavailable, ValueError):
                    pages[url] = None
            if url in timestamps:
                price["comprobado_en"] = programacion.checked(timestamps[url])
            if pages[url] is None:
                price["condiciones"] = "Sin dato. No se pudo consultar o validar la tarifa publicada."
            else:
                price.update(pages[url])
        result.append(price)
    return sorted(result, key=lambda p: p.get("euros_no_festivo", float("inf")))
