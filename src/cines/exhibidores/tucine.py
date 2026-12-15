"""Sesiones de recintos contrastados de Tu Cine. El exhibidor gestiona la venta."""

import hashlib
import json
import re
import time
from datetime import date, datetime
from importlib.resources import files
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..coincidencias import key
from ..errors import SchemaError
from ..plazo import remaining
from .util import fetch, listing, text

FILMS = "https://tucine.app/pelicula/"
_SLUG = r"[1-9][0-9]{0,9}-[a-z0-9]+(?:-[a-z0-9]+)*"
_ZONE = ZoneInfo("Europe/Madrid")
_CANARY = ZoneInfo("Atlantic/Canary")

# El expediente del ICAA confirma el título de distribución en España,
# el año de producción y la duración de la misma obra.
# https://sede.mcu.gob.es/CatalogoICAA/Peliculas/Detalle?pelicula=227326
TITLES = {
    "3893-a-mouse-hunt-for-christmas": {
        "title": "Ratones al ataque: Operación Navidad",
        "original": "A Mouse Hunt for Christmas",
        "year": 2025,
        "minutes": 80,
    }
}


# Datos bibliográficos vinculados a una ficha concreta. Los pases se vuelven
# a leer de las páginas de cada cine, nunca se generan con este fichero.
FACTS = json.loads(files("cines").joinpath("datos/fichas.json").read_bytes())
LABELS = json.loads(files("cines").joinpath("datos/versiones.json").read_bytes())
# Alias acotados al identificador y a la grafía de cada ficha. La tercera
# posición conserva el idioma o la edición indicada en el título de la guía.
NAMES = {
    "2814-la-bola-negra-sin-subtitulos": (
        "La bola negra (sin subtítulos)",
        "La bola negra",
        "Sin subtítulos",
    ),
    "4130-los-juegos-del-hambre-amanecer-en-la-cose": (
        "Los juegos del hambre:Amanecer en la cose",
        "Los juegos del hambre: Amanecer en la cosecha",
    ),
    "5098-dune-parte-3": ("Dune Parte 3", "Dune: Parte Tres"),
    "5105-dune-parte-iii": ("Dune: Parte III", "Dune: Parte Tres"),
    "5225-dune-parte-iii-preestrena": ("Dune: Parte III (Preestrena)", "Dune: Parte Tres", "Preestreno"),
    "5071-club-rosebud-el-director": ("Club Rosebud: El Director", "El director", "Club Rosebud"),
    "5106-sucedera-esta-noche-preestrena": (
        "Sucederá Esta Noche (Preestrena)",
        "Sucederá esta noche",
        "Preestreno",
    ),
    "5147-sucedera-esta-noche-pelicula": ("SUCEDERÁ ESTA NOCHE -Película", "Sucederá esta noche"),
    "4923-en-catala-burundanga": ("En Català) Burundanga", "Burundanga", "Català"),
    "5067-charlie-el-supergos": ("Charlie el Supergós", "Charlie, el superperro"),
    "4612-encanteri-benvinguts-a-hexe": ("Encanteri: Benvinguts a Hexe", "Hechizo: Bienvenidos a Hexe"),
    "5175-scrooge-y-los-fantasmas-de-la-navidad-carol": (
        "Scrooge y los fantasmas de la Navidad Carol",
        "Scrooge y los fantasmas de la Navidad",
    ),
    "5194-cartas-de-estado-yellow-letters-doblado-al-espanol": (
        "Cartas de estado (YELLOW LETTERS) (DOBLADO AL ESPAÑOL)",
        "Cartas de Estado (Yellow Letters)",
        "Doblada al español",
    ),
    "5069-dos-dos": ("Dos + Dos", "2+2"),
    "3132-caballo-salvaje-nueve": ("Caballo Salvaje Nueve", "Wild Horse Nine"),
    "3777-yellow-letters": ("Yellow Letters", "Cartas de Estado (Yellow Letters)"),
    "3802-species-sanguine": ("Species (Sanguine)", "Sanguine"),
    "4800-hansel-gretel-mision-bella-durmiente": (
        "Hansel & Gretel: Misión Bella Durmiente",
        "Hansel y Gretel: Misión Bella Durmiente",
    ),
    "4861-spider-man-brand-new-brand-new-day": (
        'Spider-Man: "Brand New" Brand New Day',
        "Spider-Man: Brand New Day",
    ),
    "4113-los-juegos-del-hambre-amanecer": (
        "Los Juegos del Hambre: Amanecer",
        "Los juegos del hambre: Amanecer en la cosecha",
    ),
    "4763-momonsters-pelicula-de-navidad": (
        "Momonsters. Película de Navidad",
        "Momonsters. La película de Navidad",
    ),
}


def fingerprint(*values):
    return hashlib.sha256("|".join(key(str(v or "")) for v in values).encode()).hexdigest()[:16]


def no_showtimes(site, day, film, rows):
    """Acotar lo que falta en esta guía sin atribuir un cierre al cine."""
    last = max((row["date"] for row in rows), default="")
    info = f"Tu Cine no muestra pases de {site['nombre']} el {day}."
    if last and last < day:
        info += f" El último día con pases en esa guía es el {last}."
    info += " Puede que la programación esté incompleta."
    # La ficha ayuda a comprobar otros días, pero nunca acredita un pase por sí sola.
    target = key(film or "")
    matches = [
        f
        for f in LABELS.get(str(site.get("id")), {}).values()
        if target and target in {key(f["title"]), key(f["title"].partition(":")[0])}
    ]
    if len(matches) == 1:
        match = matches[0]
        return f"{info} Comprueba «{match['title']}» en {match['source']}"
    if site.get("url_cartelera"):
        return f"{info} Consulta el cine en {site['url_cartelera']}"
    return f"{info} Confirma la fecha con el cine. Guía de sesiones en {site['fuente_pases']}"


def _label(row, venue):
    # La ficha del cine puede aclarar una versión que falta en la guía.
    # No genera sesiones. El ID, sede, obra, día y minuto deben seguir coincidiendo.
    facts = LABELS.get(str(venue), {}).get(row.get("slug"))
    if not facts or key(facts["title"]) != key(row["title"]):
        return
    row["film_page"] = facts["source"]
    item = facts["labels"].get(row.get("guide_event"))
    if not item or item[0] != f"{row.get('date')}T{row.get('hour', '')[:5]}":
        return
    _, room, version, *prior = item
    if prior and key(row.get("version") or "") != key(prior[0]):
        return
    if row.get("room") not in (None, "", room) or key(row.get("version", "")) not in (
        "",
        key(version),
        key(prior[0]) if prior else "",
        "2d" if "2d" in key(version).split() else "",
    ):
        return
    row.update(
        version=version, room=room, version_source=facts["source"], version_checked=facts["checked"]
    )


def enrich(row, venue):
    slug = row.get("slug")
    name = key(row["title"])
    record = FACTS.get(slug)
    if record and name == key(record["name"]) and record.get("venue", venue) == venue:
        row["minutes"] = record["minutes"]
        if record.get("duration_source"):
            row["duration_source"] = record["duration_source"]
        if record.get("after"):
            slot = f"{row.get('date')}T{row.get('hour', '')[:5]}"
            if note := record["after"].get(slot):
                row["after_note"] = note
        if record.get("original"):
            row["original"] = record["original"]
        if venue == 17103632 and record.get("tormes"):
            _, row["minutes"] = record["tormes"]
    alias = NAMES.get(slug)
    if alias and name == key(alias[0]):
        row["original"] = row["title"]
        row["title"] = alias[1]
        if len(alias) > 2 and key(alias[2]) not in key(row.get("version", "")):
            row["version"] = " · ".join(filter(None, (row.get("version"), alias[2])))
    Guide.normalize(row)
    _label(row, venue)


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo verificar la ficha o el horario en Tu Cine.")


def _page(html, canonical, kind):
    soup = BeautifulSoup(html, "html.parser")
    links = soup.select('link[rel="canonical"]')
    _require(len(links) == 1 and links[0].get("href") == canonical)
    entries = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except (ValueError, RecursionError):
            raise SchemaError("Datos de Tu Cine incompletos.") from None
        _require(isinstance(data, dict) and isinstance(data.get("@graph"), list))
        entries.extend(
            item for item in data["@graph"] if isinstance(item, dict) and item.get("@type") == kind
        )
    _require(len(entries) == 1 and entries[0].get("url") == canonical)
    return soup, entries[0]


def schedule_zone(site):
    # La huella del directorio incluye el código postal. Nunca se deduce
    # la zona del texto de la guía ni de la ubicación de quien consulta.
    if site.get("huella_guia") and re.fullmatch(r"(35|38)[0-9]{3}", site.get("codigo_postal") or ""):
        return _CANARY
    return _ZONE


def _matches_zone(moment, zone):
    local = moment.replace(tzinfo=zone)
    return local.utcoffset() == local.replace(fold=1).utcoffset() == moment.utcoffset()


def parse_schedule(html: str, today: date, site: dict) -> list[dict]:
    url = site["fuente_pases"]
    zone = schedule_zone(site)
    soup, venue = _page(html, url, "MovieTheater")
    address = venue.get("address")
    _require(
        venue.get("@id") == url + "#theater"
        and isinstance(address, dict)
        and address.get("addressCountry") == "ES"
        and isinstance(venue.get("name"), str)
        and key(text(soup.select_one("h1 .page__title-em"))) == key(venue["name"])
    )
    if site.get("huella_guia"):
        _require(
            fingerprint(venue["name"], address.get("addressLocality"), address.get("streetAddress"))
            == site["huella_guia"]
        )
    else:
        _require(
            key(venue["name"]) == key(site["nombre"])
            and key(str(address.get("addressLocality"))) == key(site["localidad_nombre"])
            and key(site["referencia_pases"]) in key(str(address.get("streetAddress")))
        )
    # El grafo solo incluye los primeros eventos. Los paneles visibles
    # de la semana tienen una fecha ISO y un instante por botón.
    rows = {}
    seen = set()
    count = 0
    for panel in soup.select(".day-panel"):
        iso = panel.get("data-day-panel", "")
        try:
            day = date.fromisoformat(iso)
        except ValueError:
            raise SchemaError("Fecha sin identificar en Tu Cine.") from None
        _require(
            iso == day.isoformat()
            and iso not in seen
            and -14 <= (day - today).days <= 90
            and text(panel.select_one(".day-panel__heading")).endswith(day.strftime("%d/%m/%Y"))
        )
        seen.add(iso)
        for block in panel.select("article.show-block"):
            titles = block.select(".show-block__title a[href]")
            _require(len(titles) == 1)
            title = text(titles[0])
            match = re.fullmatch(rf"/pelicula/({_SLUG})/", titles[0]["href"])
            _require(match and len(match[1]) <= 200 and key(title))
            slug = match[1]
            for group in block.select(".show-variant"):
                version = text(group.select_one(".show-variant__label"))
                _require(len(version) <= 64)
                for button in group.select(".show-times button.time-chip"):
                    count += 1
                    hour = text(button)
                    stamp = button.get("datetime", "")
                    try:
                        moment = datetime.fromisoformat(stamp)
                    except ValueError:
                        raise SchemaError("Horario incompleto en Tu Cine.") from None
                    _require(
                        moment.tzinfo
                        and moment.date() == day
                        and moment.second == moment.microsecond == 0
                        and moment.strftime("%H:%M") == hour
                        and moment.isoformat() == stamp.replace("Z", "+00:00")
                    )
                    show = listing("tucine", slug, title, day, hour, version=version, zone=zone)
                    if not _matches_zone(moment, zone):
                        # Algunos cines canarios muestran horas locales en pantalla
                        # y el desfase peninsular en el HTML. Falta validar la jornada.
                        _require(zone == _CANARY and _matches_zone(moment, _ZONE))
                        show["peninsula_clock"] = True
                    event = button.get("data-showtime-id", "")
                    if re.fullmatch(r"[1-9][0-9]{0,15}", event):
                        show["guide_event"] = event
                    rows[iso, slug, hour, version] = dict(show, slug=slug)
    _require(rows and count == len(soup.select(".day-panel .time-chip")))
    return list(rows.values())


class Guide:
    def __init__(self, site):
        self.site = site
        self.next_request = 0
        self.NOTICE = (
            f"Horarios de {site['nombre']} según Tu Cine. Confirma la sesión y la disponibilidad en "
            + (site.get("url_cartelera") or site["fuente_pases"])
        )

    def schedule(self, today):
        url = self.site["fuente_pases"]
        _require(re.fullmatch(rf"https://tucine\.app/cine/{_SLUG}/", url))
        self.next_request = time.monotonic() + 1
        return parse_schedule(fetch(url), today, self.site)

    @staticmethod
    def normalize(row):
        film = TITLES.get(row.get("slug"))
        if film and key(row["title"]) in {key(film["original"]), key(film["title"])}:
            row.update(film)
        if key(row.get("version", "")) == "sesiones":
            row["version"] = ""

    def prepare(self, row):
        enrich(row, self.site.get("id"))
        if not row.get("version_source"):
            row["unverified"] = True

    def details(self, slug):
        pause = self.next_request - time.monotonic()
        if pause > 0:
            time.sleep(remaining(pause))
        self.next_request = time.monotonic() + 1
        return details(slug)


def details(slug):
    _require(len(slug) <= 200 and re.fullmatch(_SLUG, slug))
    url = FILMS + slug + "/"
    _, movie = _page(fetch(url), url, "Movie")
    _require(movie.get("@id") == url + "#movie")
    duration = re.fullmatch(r"PT([1-9][0-9]{0,3})M", str(movie.get("duration", "")))
    original = movie.get("alternateName")
    return {
        "minutes": int(duration[1]) if duration and int(duration[1]) <= 1440 else 0,
        "original": original if isinstance(original, str) and len(original) <= 512 else "",
    }
