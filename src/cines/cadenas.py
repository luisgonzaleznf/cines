"""Enlaces de consulta de sedes contrastadas, sin acceder a la red."""

import json
from hashlib import sha256
from importlib.resources import files

from .coincidencias import key

# ID de CarteleraCines → nombre, localidad publicada, huella de CP y dirección,
# destino fijo. La huella permite detectar cambios sin replicar un directorio.
# Procedencia, comprobaciones y limitaciones en docs/cadenas.md.
_MK2 = "https://www.mk2cines.es/"
_CINESA = "https://www.cinesa.es/Cines/"
_KINEPOLIS = "https://kinepolis.es/cines/"
_YELMO = "https://www.yelmocines.es/cartelera/"
_SITES = {
    # El aviso legal de mk2 pide enlazar la portada.
    182: ("mk2 Cinesur Los Alcores", "Alcalá de Guadaíra", "a6d2366a53bbe90b", _MK2),
    163: ("mk2 Cinesur Bahía de Cádiz", "Cádiz", "d870029d2036bc12", _MK2),
    162: ("mk2 Cinesur El Ingenio", "Vélez-Málaga", "760dbe3a0aad4f4e", _MK2),
    186: ("mk2 Cinesur El Tablero", "Córdoba", "1f6da5a8440323ba", _MK2),
    185: ("mk2 Cinesur Luz del Tajo", "Toledo", "7f49af141e4b3825", _MK2),
    187: ("mk2 Cinesur Málaga Nostrum", "Málaga", "ba70744e597f1d1d", _MK2),
    183: ("mk2 Cinesur Miramar", "Fuengirola", "80e56a524f0e199a", _MK2),
    161: ("mk2 Cinesur Nervión Plaza", "Sevilla", "e1aaa50215809a48", _MK2),
    218: ("mk2 Cine Paz", "Madrid", "4c7ef5d9bfc8c9a3", "https://www.cinepazmadrid.es/"),
    33228: (
        "OCINE 7 Palmas Premium",
        "Las Palmas de Gran Canaria",
        "a5535a734a99069a",
        "https://ocinepremium7palmas.es/cartellera",
    ),
    33204: ("OCINE Màgic Badalona", "Badalona", "a511868a43f54dee", "https://ocinemagic.es/cartellera"),
    33213: (
        "OCINE Premium Los Fresnos",
        "Gijón",
        "e278f5d31d07c2d2",
        "https://ocinepremiumlosfresnos.es/cartellera",
    ),
    16940467: (
        "OCINE Premium Porto Pi",
        "Palma de Mallorca",
        "cbf08cd49b5844a3",
        "https://ocinepremiumportopi.es/cartellera",
    ),
    33203: ("OCINE Aqua", "Valencia", "db9a1c3e12f7dc4c", "https://ocinepremiumaqua.es/cartellera"),
    33211: (
        "OCINE Urban X-Madrid",
        "Alcorcón",
        "95073896755b642e",
        "https://ocineurbanxmadrid.es/cartellera",
    ),
    16988780: (
        "OCINE Urban Caleido",
        "Madrid",
        "03d196417c2b7776",
        "https://ocineurbancaleido.es/cartellera",
    ),
    2616320: ("Cinesa Diagonal", "Barcelona", "880ff791b1b285be", _CINESA + "Diagonal"),
    2616752: ("Cinesa SOM Multiespai", "Barcelona", "b666fc9e5900c703", _CINESA + "SOM-Multiespai"),
    2619390: ("Cinesa Zubiarte", "Bilbao", "7fe9ec1c1e1037d7", _CINESA + "zubiarte"),
    17390831: (
        "Kinépolis Madrid Ciudad de la Imagen",
        "Madrid",
        "0fea1a20a0f96bc7",
        _KINEPOLIS + "kinepolis-madrid-ciudad-de-la-imagen",
    ),
    17390859: ("Kinépolis Valencia", "Valencia", "6b2131804fc32dde", _KINEPOLIS + "kinepolis-valencia"),
    16750129: (
        "Kinépolis Barcelona Splau",
        "Cornellà de Llobregat",
        "4b5b7ce269645417",
        _KINEPOLIS + "kinepolis-barcelona-splau/info/",
    ),
    184: ("Cine Yelmo Ideal", "Madrid", "7435afd7ead10252", _YELMO + "madrid/yelmo-cines-ideal"),
    204: (
        "Cine Yelmo Las Arenas 3D",
        "Las Palmas de Gran Canaria",
        "2ae3e2573823c94a",
        "https://cineyelmo.com/es?cinema=cinepolis-las-arenas",
    ),
    179: (
        "Cine Yelmo Meridiano",
        "Santa Cruz de Tenerife",
        "68a2dc0efd2341ee",
        "https://cineyelmo.com/es?cinema=meridiano-santa-cruz-tenerife",
    ),
    166: (
        "Cine Yelmo Plaza Mayor",
        "Málaga",
        "0f9e81872fe68ece",
        _YELMO + "malaga/yelmo-cines-plaza-mayor",
    ),
    207: (
        "Cine Yelmo Premium Alisios",
        "Las Palmas de Gran Canaria",
        "55f647bb8bb1a352",
        "https://cineyelmo.com/es?cinema=premium-alisios-las-palmas",
    ),
    16940462: (
        "Multicines Artesiete Las Terrazas",
        "Telde",
        "a4f00f99d5a706c0",
        "https://terrazas.artesiete.es/Cine/1/Artesiete-terrazas",
    ),
    17226228: (
        "Multicines Tenerife",
        "San Cristóbal de La Laguna",
        "2fabf882812fb3b2",
        "https://multicinestenerife.com/cartelera-tenerife",
    ),
    174: ("Cine Yelmo Ocimax", "Gijón", "5a6f264e4dbc4edf", _YELMO + "asturias/ocimax-gijon"),
    217: (
        "Cine Yelmo Premium Lagoh",
        "Sevilla",
        "89567401d609ac4d",
        "https://cineyelmo.com/es?cinema=cinepolis-premium-lagoh",
    ),
    188: (
        "Cine Yelmo Imaginalia",
        "Albacete",
        "918c6fca15e2ba90",
        "https://cineyelmo.com/es?cinema=imaginalia-albacete",
    ),
    2625614: ("Cinesa Las Rosas", "Madrid", "6ba7b1ded75a79bc", _CINESA + "las-rosas/"),
    16988765: (
        "Ocine Quadernillos",
        "Alcalá de Henares",
        "fefcb13ca2014e5f",
        "https://ocinequadernillos.es/cartellera",
    ),
    16746220: (
        "Numax",
        "Santiago de Compostela",
        "9a8aa6d0020752b4",
        "https://www.numax.org/cinema?locale=es",
    ),
    689: (
        "Cines Cristal",
        "Lugo",
        "e55c368cd52e5fbc",
        "https://www.cristalcines.com/peliculas/cartelera",
    ),
    16940461: ("Cines 7 infantes", "Logroño", "6a6899cad32de656", "https://www.cines7infantes.com/"),
    706: (
        "Cines Axion Cordoba",
        "Córdoba",
        "e9e4da65dd4a8f2c",
        "https://cordoba.cinesaxion.com/index?pag=cartelera",
    ),
}


def _address(postcode: str, address: str) -> str:
    return sha256(f"{postcode}|{key(address)}".encode()).hexdigest()[:16]


_BUILDINGS = json.loads(files("cines").joinpath("datos/edificios.json").read_bytes())


def building(row: dict, day: str) -> dict | None:
    """El número total de salas no indica en cuál se proyecta una película."""
    cid = row.get("id")
    site = _BUILDINGS["sedes"].get(str(cid))
    if (
        type(cid) is not int
        or row.get("recinto_id") != f"cc-{cid}"
        or not site
        or not all(
            isinstance(row.get(k), str)
            for k in ("nombre", "localidad_nombre", "codigo_postal", "direccion")
        )
        or key(row["nombre"]) != key(site["nombre"])
        or key(row["localidad_nombre"]) != key(site["localidad"])
        or _address(row["codigo_postal"], row["direccion"]) != site["huella"]
    ):
        return None
    if not site["comprobado_en"][:10] <= day <= _BUILDINGS["hasta"]:
        return {"fuente": site["url"]}
    return {
        "numero_salas": site["numero_salas"],
        "fuente": site["url"],
        "tipo_fuente": site["fuente"],
        "comprobado_en": site["comprobado_en"],
        **({"aforo_total": site["aforo_total"]} if "aforo_total" in site else {}),
    }


def enriquecer(row: dict) -> dict:
    """Añade únicamente un enlace de cartelera si se conserva la identidad de la sede."""
    result = row.copy()
    venue = row.get("recinto_id")
    if not isinstance(venue, str) or not venue.startswith("cc-"):
        return result
    # Una fila reutilizada puede conservar el enlace de una sede anterior.
    result.pop("url_cartelera", None)
    cid = row.get("id")
    if type(cid) is not int or venue != f"cc-{cid}":
        return result
    site = _SITES.get(cid)
    if not site or not all(
        isinstance(row.get(k), str) for k in ("nombre", "localidad_nombre", "codigo_postal", "direccion")
    ):
        return result
    name, town, fingerprint, url = site
    if (
        key(row["nombre"]) == key(name)
        and key(row["localidad_nombre"]) == key(town)
        and _address(row["codigo_postal"], row["direccion"]) == fingerprint
    ):
        result["url_cartelera"] = url
    return result
