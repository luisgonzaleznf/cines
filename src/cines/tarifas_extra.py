"""Tarifas públicas de adulto y referencias fechadas de los exhibidores."""

import re
from datetime import date

from bs4 import BeautifulSoup

from . import cadenas
from .coincidencias import key
from .exhibidores.util import EUROS, amount, euros, text

_MYRTEA = "https://www.neocine.es/cine/5/premium-myrtea"
_GOLEM = "https://www.golem.es/golem/golem-yamaguchi"
_AXION = "https://cordoba.cinesaxion.com/index?pag=promociones"
_NUMAX = "https://www.numax.org/info/informacion-xeral?locale=es"
_CRISTAL = "https://www.cristalcines.com/footer/entradas"
_INFANTES = "https://www.cines7infantes.com/precios"
_TENERIFE = "https://multicinestenerife.com/precios-cine-en-tenerife"
_PALMAS = "https://ocinepremium7palmas.es/precios-y-promociones"
_CINEMAS = {
    4593: ("Neocine Premium Myrtea", "Murcia", _MYRTEA, "NEOCINE"),
    17097802: ("Golem Yamaguchi", "Pamplona", _GOLEM, "Cartelera golem yamaguchi"),
    706: ("Cines Axion Córdoba", "Córdoba", _AXION, "Córdoba | Cines Axion"),
    16746220: ("Numax", "Santiago de Compostela", _NUMAX, "Información general - NUMAX"),
    689: ("Cines Cristal", "Lugo", _CRISTAL, "Cristal Cines Lugo"),
    16940461: ("Cines 7 Infantes", "Logroño", _INFANTES, "Precios"),
    # Sin título HTML. Solo se usan referencias fechadas, con sede y dirección verificadas.
    17226228: ("Multicines Tenerife", "San Cristóbal de La Laguna", _TENERIFE, None),
    33228: ("OCINE Premium 7 Palmas", "Las Palmas de Gran Canaria", _PALMAS, None),
}
_TITLES = {url: title for _, _, url, title in _CINEMAS.values() if title}


# Una referencia fechada evita automatizar lecturas cuando el sitio no las admite.
# Al caducar se mantiene la URL de consulta, sin asumir que siga vigente la tarifa.
DATED = {
    _TENERIFE: {
        "checked": "2026-12-15T10:06:33Z",
        "until": "2027-01-14",
        "week": [8.8, 8.8, 6.1, 8.8, 8.8, 8.8, 8.8],
        "extra": {"suplemento_gafas_3d_euros": 1.5},
        "note": (
            "Entrada normal. Miércoles no festivos, día del espectador. La sala anuncia una "
            "tarifa reducida de 7,50 € antes de las 17:30 y después de las 22:30. "
            "Gafas 3D aparte, 1,50 €. Confirma festivos, charlas y eventos con el cine."
        ),
    },
    _PALMAS: {
        "checked": "2026-12-15T10:06:44Z",
        "until": "2027-01-14",
        "week": [9.9, 9.9, 6.9, 9.9, 9.9, 9.9, 9.9],
        "holiday": 9.9,
        "extra": {
            "suplemento_dolby_atmos_euros": 1,
            "suplemento_3d_euros": 2,
            "suplemento_screen_x_euros": 2.5,
        },
        "note": (
            "Entrada general. Los estrenos del miércoles pueden quedar fuera del descuento. "
            "Matinales a 8,50 €. Suplementos por sesión de 1 € en Dolby Atmos, 2 € en 3D "
            "y 2,50 € en Screen X. Confirma la tarifa al elegir el pase."
        ),
    },
    _AXION: {
        "checked": "2026-12-14T14:40:57Z",
        "until": "2027-01-13",
        "week": [7, 7, 4.5, 7, 7, 7, 7],
        "extra": {"suplemento_gafas_3d_euros": 1.5},
        "note": "Tarifa general revisada el 14/12/2026. Miércoles no festivos, día del espectador. Matinales de sábado y domingo, 4,80 € en web y 5,90 € en taquilla. Gafas 3D aparte. Festivos sin confirmar. Comprueba el precio en la web del cine.",
    },
    _MYRTEA: {
        "checked": "2026-12-14T21:50:44.512Z",
        "until": "2027-01-13",
        "week": [6.9, 6.9, 5.2, 6.9, 6.9, 6.9, 6.9],
        "holiday": 6.9,
        "note": "Tarifa 2D revisada el 14/12/2026. Miércoles no festivos, día del espectador. Se excluyen promociones, carnés y 3D. Comprueba el precio en la web del cine.",
    },
}


def dated(url, day):
    rates = DATED[url]
    if not rates["checked"][:10] <= day <= rates["until"]:
        return {"condiciones": "Sin tarifa vigente verificada. Consulta la web del cine."}
    return {
        "euros_no_festivo": rates["week"][date.fromisoformat(day).weekday()],
        **({"euros_festivo": rates["holiday"]} if "holiday" in rates else {}),
        **rates.get("extra", {}),
        "comprobado_en": rates["checked"],
        "condiciones": rates["note"],
    }


def source(cinema: dict) -> str:
    """La identidad completa debe coincidir. Nunca se usa una URL del proveedor."""
    cid = cinema.get("id")
    if type(cid) is not int or cid not in _CINEMAS:
        return ""
    name, city, url, title = _CINEMAS[cid]
    if title is None and (
        cinema.get("recinto_id") != f"cc-{cid}" or cinema.get("url_cartelera") != cadenas._SITES[cid][3]
    ):
        return ""
    label, place = cinema.get("nombre"), cinema.get("localidad_nombre")
    if (
        isinstance(label, str)
        and isinstance(place, str)
        and key(label) == key(name)
        and key(place) == key(city)
    ):
        return url
    return ""


def _check(ok):
    if not ok:
        raise ValueError("No se pudo identificar la tarifa y sus condiciones.")


def _block(page, start, end):
    _check(page.count(start) == 1)
    block, found, _ = page.split(start, 1)[1].partition(end)
    _check(found and 0 < len(block) < 3000)
    return block.strip()


def _rates(block, count):
    # Cada importe queda asociado a la etiqueta que lo precede. Fallar si cambia el número de filas.
    parts = re.split(EUROS, block)
    _check(len(parts) == count * 2 + 1 and block.count("€") == count)
    return [s.strip() for s in parts[::2]], [amount(s) for s in parts[1::2]]


def parse(url: str, html: str, day: str) -> dict:
    """Devuelve importes orientativos o lanza ValueError si no pueden verificarse."""
    _check(url in _TITLES and isinstance(html, str) and 0 < len(html) <= 512 << 10)
    _check(isinstance(day, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day))
    wd = date.fromisoformat(day).weekday()
    soup = BeautifulSoup(html, "html.parser")
    for node in soup.select("script,style,noscript,template"):
        node.decompose()
    expected = [_TITLES[url]] + (["Precios - Cines 7infantes"] if url == _INFANTES else [])
    _check([text(node) for node in soup.select("title")] == expected)
    page = text(soup)
    extra = {}
    if url == _MYRTEA:
        _check("NEOCINE PREMIUM MYRTEA" in page and "MURCIA" in page)
        labels, rates = _rates(_block(page, "PRECIOS:", "PRECIOS 3D (Gafa incluida):"), 6)
        _check(
            labels[0] == "Lunes, Martes, Jueves y Viernes:"
            and labels[1].startswith("Lunes, Martes, Jueves y Viernes (no festivos) con Carnet Joven")
        )
        _check(
            labels[2] == "Descuento diario La Verdad:"
            and labels[3] == "Miércoles día del espectador (no festivo):"
        )
        _check(
            labels[4].startswith("Jueves (no festivos) con tarjeta de fidelización")
            and labels[5:] == ["Sábados, Domingos y festivos:", ""]
        )
        value = rates[3] if wd == 2 else rates[5] if wd > 4 else rates[0]
        extra["euros_festivo"] = rates[5]
        note = "Tarifa 2D de Myrtea. Miércoles no festivos, día del espectador. Se excluyen 3D, carnés y promociones."
    elif url == _GOLEM:
        _check("Plaza Yamaguchi, 9 31008 Pamplona" in page)
        labels, rates = _rates(_block(page, "Entrada :", "Carnet Joven:"), 2)
        _check(
            labels[0] == labels[2] == ""
            and labels[1].replace("míercoles", "miércoles")
            == "Lunes y miércoles • Día del espectador (excepto festivo):"
        )
        value = rates[1] if wd in (0, 2) else rates[0]
        note = "Entrada general de Golem Yamaguchi. Lunes y miércoles no festivos, día del espectador. Sin carné joven. Festivos sin confirmar."
    elif url == _AXION:
        labels, rates = _rates(_block(page, "PROMOCIONES Tarifas", "#titulo-2#"), 6)
        _check(
            labels[0] == "Tarifa ordinaria en taquilla o web"
            and labels[1].startswith("Tarifa reducida en taquilla o web:")
        )
        _check(
            labels[2:]
            == [
                "Matinales sábado y domingo:",
                "web -",
                "taquilla Miércoles día del espectador:",
                "(Excepto festivos) Suplemento alquiler de gafas 3D:",
                "",
            ]
        )
        value = rates[4] if wd == 2 else rates[0]
        extra["suplemento_gafas_3d_euros"] = rates[5]
        note = f"Tarifa ordinaria de taquilla o web. Miércoles no festivos, día del espectador. Matinales de sábado y domingo, {euros(rates[3])} en taquilla y {euros(rates[2])} en web. Gafas 3D aparte. Festivos sin confirmar."
    elif url == _NUMAX:
        _check("15702 Santiago de Compostela" in page)
        labels, rates = _rates(_block(page, "Precio del cine", "NUMAX, S. Coop. Galega"), 6)
        _check(
            labels[0] == "Personas abonadas:"
            and labels[1]
            == "Cualquier día de la semana a cualquier hora. Entrada reducida de lunes a jueves:"
        )
        _check(
            labels[2].startswith("Hasta las 17h para todas las personas. A cualquier hora para:")
            and labels[2].endswith(
                "Viernes a domingo, festivos o vísperas de festivos antes de las 17h:"
            )
        )
        _check(
            labels[3]
            == "Para todas las personas. Entrada reducida de viernes a domingo, festivos y vísperas de festivos después de las 17h:"
        )
        _check(
            labels[4].startswith("Para personas ")
            and labels[4].endswith("Entrada general de lunes a jueves:")
        )
        _check(
            labels[5:]
            == [
                "Después de las 17h. Entrada general de fin de semana:",
                "De viernes a domingo, festivos y vísperas de festivos.",
            ]
        )
        value = rates[4] if wd < 4 else rates[5]
        extra["euros_festivo"] = rates[5]
        note = f"Entrada general después de las 17 h. De lunes a jueves hasta las 17 h, {euros(rates[1])}. De viernes a domingo, festivos y vísperas antes de las 17 h, {euros(rates[2])}. En vísperas rige la tarifa de festivo. Confirma la sesión de las 17 h."
    elif url == _CRISTAL:
        labels, rates = _rates(_block(page, "Tabla de precios", "→ Comprar entradas"), 4)
        _check(
            labels[0] == "Entrada Normal"
            and labels[1].startswith("Entrada Reducida *")
            and labels[2].startswith("Tarjeta Cristal Gold Fidelity *")
        )
        _check(labels[3:] == ["Día del espectador Miércoles no festivos", ""])
        value = rates[3] if wd == 2 else rates[0]
        note = "Entrada normal de Cristal Cines. Miércoles no festivos, día del espectador. Sin tarjeta ni descuentos. Festivos sin confirmar."
    else:
        _check("Cines 7 Infantes." in page and "Logroño" in page)
        labels, rates = _rates(_block(page, "Cines 7 Infantes.", "Contacto Síguenos"), 3)
        _check(
            labels[0] == "Entrada Estándar"
            and labels[1]
            == "Tarifa General Acceso a cualquier sesión de lunes a domingo (excepto promociones especiales). Popular Reducida"
        )
        _check(labels[2].startswith("Descuento aplicado ") and labels[2].endswith(" Día Especial"))
        _check(
            labels[3]
            == "Tarifa Única Válido para los siguientes días (no festivos): Martes Miércoles Club 7 Infantes También disponible los Jueves para socios."
        )
        value = rates[2] if wd in (1, 2) else rates[0]
        note = "Entrada estándar de 7 Infantes. Martes y miércoles no festivos, precio especial. Los jueves solo se aplica a socios. Festivos sin confirmar."
    return {"euros_no_festivo": value, "condiciones": note, **extra}
