"""Contraste de carteleras públicas por recinto, sin seguir enlaces de compra."""

import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .. import programacion, registro
from ..coincidencias import key
from ..errors import SchemaError, UpstreamError
from .util import DAYS, DURATIONS, MONTHS, dated, duration_for, fetch, listing, text

_GOLEM = 17097802
_NUMAX = 16746220
_CRISTAL = 689
_BABEL = 593
_TENERIFE = 17226228
_SITES = {
    _TENERIFE: (
        "Multicines Tenerife",
        "San Cristóbal de La Laguna",
        "CC Alcampo, Camino de la Hornera s/n",
        "38208",
        "https://multicinestenerife.com/cartelera-tenerife",
    ),
    _BABEL: (
        "Cines Babel",
        "Valencia",
        "C/ Vte Sancho Tello, 10",
        "46021",
        "https://cinesbabel.com/cartelera/",
    ),
    _GOLEM: (
        "Golem Yamaguchi",
        "Pamplona",
        "Plaza Yamaguchi, 9 bajo",
        "31008",
        "https://www.golem.es/golem/golem-yamaguchi/",
    ),
    _NUMAX: (
        "NUMAX",
        "Santiago de Compostela",
        "Concepcion Arenal, 9, Baixo",
        "15702",
        "https://www.numax.org/cinema?locale=es",
    ),
    _CRISTAL: (
        "Cines Cristal",
        "Lugo",
        "Calle Monteros Río, 25-27",
        "27002",
        "https://www.cristalcines.com/peliculas/cartelera",
    ),
}
_HOUR = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
_MADRID = ZoneInfo("Europe/Madrid")
_CANARY = ZoneInfo("Atlantic/Canary")


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo confirmar la cartelera del exhibidor.")


def _one(nodes):
    _require(len(nodes) == 1)
    return nodes[0]


def _performance(seen, code, identity):
    # El identificador de venta solo sirve para detectar pases incompatibles
    # dentro de la misma página. No se conserva en la caché ni en la respuesta.
    _require(seen.setdefault(code, identity) == identity)


def _golem(doc, day):
    _require(key(text(_one(doc.select("title")))) == "cartelera golem yamaguchi")
    _require("plaza yamaguchi 9 31008 pamplona" in key(text(doc)))
    current = _one(doc.select("span.txtNegDia"))
    path = "/golem/golem-yamaguchi"
    _require(
        current.parent.name == "a"
        and current.parent.get("href") in (path, path + "/" + day.strftime("%Y%m%d"))
    )
    label = text(current)
    _require(label.endswith(day.strftime(" %d/%m/%Y")) and key(label[:-11]) == DAYS[day.weekday()])
    hours = doc.select("a.horaXXXL")
    _require(0 < len(hours) <= 150)
    seen = {}
    for slot in hours:
        # El cine usa tablas anidadas. Solo la celda de la ficha une película y venta.
        cell = slot.find_parent("td", bgcolor="#ffffff")
        _require(cell)
        link = _one(cell.select("a.txtNegXXL"))
        movie = re.fullmatch(r"/golem/pelicula/([^/?#]+)", link.get("href", ""))
        sale = re.fullmatch(
            r"/golem/urlcheck\.php\?idCine=2&perfCode=([1-9][0-9]{0,11})&eventCode=([1-9][0-9]{0,11})",
            slot.get("href", ""),
        )
        raw = text(link)
        _require(movie and key(movie[1]) == key(raw) and sale)
        # Cada versión dispone de su propia ficha y cartel. La URL solo
        # identifica el dato comprobado, nunca se solicita al leer la cartelera.
        url = "https://www.golem.es/golem/pelicula/" + quote(movie[1], safe=":()")
        posters = [
            image["src"]
            for image in cell.select("a[href] > img[src]")
            if image.parent["href"] == link["href"]
        ]
        title = re.sub(r"\s*\(V\.O\.S\.E\.\)$", "", raw, flags=re.I)
        hour = text(slot)
        _require(key(title) and re.fullmatch(_HOUR, hour))
        _performance(seen, sale[1], (sale[2], raw, hour))
        row = listing(
            "golem-yamaguchi",
            key(title),
            title,
            day,
            hour,
            version="VOSE" if title != raw else "",
        )
        yield row | duration_for(url, raw, "poster", posters)


def _numax(doc, today):
    _require(key(text(_one(doc.select("title")))) == "cine numax")
    _require("concepcion arenal 9 bajo 15702 santiago de compostela" in key(text(doc)))
    stamp = _one(doc.select("time.day-date")).get("datetime", "")
    _require(re.fullmatch(rf"[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}T{_HOUR}:[0-5][0-9]\+0[12]:00", stamp))
    start = datetime.fromisoformat(stamp)
    first = start.date()
    _require(0 <= (first - today).days < 28)
    _require(start.utcoffset() == start.astimezone(_MADRID).utcoffset())
    # Tras la última sesión NUMAX adelanta el bloque con versiones al siguiente día con pases.
    versions = {}
    for block in doc.select("dl.event"):
        clock = _one(block.select("time.date-hour"))
        hour = text(clock)
        _require(clock.get("datetime") == first.strftime("%d-%m-%Y ") + hour)
        link = _one(block.select(".product-title a[href]"))
        identity = link["href"], key(text(link)), hour
        _require(identity not in versions and re.fullmatch(_HOUR, hour))
        lang = text(block.select_one(".product-lang-version"))
        versions[identity] = lang if lang in ("VOSE", "VO") else ""
    _require(not versions or stamp[11:16] in {identity[2] for identity in versions})

    # El día de mes solo es inequívoco en una ventana inferior a un mes.
    days = [today + timedelta(days=n) for n in range(28)]
    cards = doc.select("article.at-product-summary-featured-film")
    _require(0 < len(cards) <= 100)
    previous = first
    for card in cards:
        link_node = _one(card.select("a.product-link"))
        link = link_node.get("href", "")
        match = re.fullmatch(r"https://www\.numax\.org/cine/ficha/([a-z0-9-]{1,180})", link)
        _require(match)
        title = text(_one(link_node.select("h1.product-title")))
        _require(key(title))
        label = text(_one(link_node.select("p.date-hour")))
        fields = re.fullmatch(
            rf"([a-záéíóú]+) ([0-9]{{1,2}}) a las ({_HOUR}(?: y a las {_HOUR})*)", label, re.I
        )
        _require(fields)
        day = _one([d for d in days if d.day == int(fields[2])])
        _require(day >= previous and key(fields[1]) == ("hoy" if day == today else DAYS[day.weekday()]))
        previous = day
        half = title[: len(title) // 2]
        authors = [text(node) for node in link_node.select("p.product-author")]
        # Solo corregir duplicación literal si la URL confirma exactamente la mitad.
        name = half if title == half * 2 and key(half) == key(match[1]) else title
        timing = duration_for(link, name, "director", authors)
        for hour in fields[3].split(" y a las "):
            version = ""
            if day == first:
                identity = link, key(title), hour
                _require(identity in versions)
                version = versions.pop(identity)
            if "sesion de escucha" in key(title):
                continue
            yield listing("numax", match[1], name, day, hour, version=version) | timing
    _require(not versions)


_CRISTAL_ROOT = "https://www.cristalcines.com/"


def _cristal_metadata(doc):
    """Los metadatos enriquecen la cartelera. Nunca generan horarios o entradas."""
    scripts = doc.select('script[type="application/ld+json"]')
    if len(scripts) != 1:
        return [], {}
    try:
        schema = json.loads(scripts[0].string)
        graph = schema["@graph"]
    except (TypeError, ValueError, KeyError, RecursionError):
        return [], {}
    if not isinstance(graph, list):
        return [], {}
    items = [x for x in graph if isinstance(x, dict)]
    movies = [x for x in items if x.get("@type") == "Movie"]
    sites = [x for x in items if x.get("@type") == "MovieTheater"]
    if schema.get("@context") != "https://schema.org" or len(sites) != 1:
        return movies, {}
    site = sites[0]
    address = site.get("address")
    if not (
        site.get("@id") == _CRISTAL_ROOT + "#movietheater"
        and site.get("url") == _CRISTAL_ROOT
        and site.get("name") == "Cristal Cines"
        and isinstance(address, dict)
        and address.get("addressLocality") == "Lugo"
        and address.get("postalCode") == "27002"
        and address.get("addressCountry") == "ES"
    ):
        return movies, {}
    events = {}
    for event in items:
        if event.get("@type") != "ScreeningEvent":
            continue
        offer = event.get("offers")
        if isinstance(offer, dict) and isinstance(offer.get("url"), str):
            url = offer["url"]
            events[url] = event if url not in events else None
    return movies, events


def _cristal_cast(event, movie_id, title, day, hour):
    # CAST y el idioma del pase acreditan castellano, sin precisar si hay doblaje.
    if not event or not movie_id:
        return ""
    start = datetime.fromisoformat(f"{day}T{hour}").replace(tzinfo=_MADRID)
    if (
        event.get("name") == title
        and event.get("workPresented") == {"@id": movie_id}
        and event.get("location") == {"@id": _CRISTAL_ROOT + "#movietheater"}
        and event.get("eventStatus") == "https://schema.org/EventScheduled"
        and event.get("eventAttendanceMode") == "https://schema.org/OfflineEventAttendanceMode"
        and event.get("startDate") == start.isoformat()
        and event["offers"].get("@type") == "Offer"
        and event.get("inLanguage") == "es-ES"
    ):
        return "Castellano (CAST)"
    return ""


def _cristal_duration(card, link, raw, movies):
    url = link["href"]
    posters = card.select("a.tmb-poster-link")
    if url not in DURATIONS or len(posters) != 1:
        return {}
    poster = posters[0]
    if any(poster.get(k) != link.get(k) for k in ("href", "data-movie-id", "data-movie-title")):
        return {}
    images = [image["src"] for image in poster.select("img[src]")]
    timing = duration_for(url, raw, "poster", images)
    matches = [movie for movie in movies if movie.get("url") == url]
    if not timing or len(matches) != 1:
        return {}
    movie = matches[0]
    if movie.get("name") != raw or movie.get("image") != images[0]:
        return {}
    # El ICAA acredita la duración del largometraje, no el idioma del pase.
    length = movie.get("duration")
    if length in (None, "", "PT0M"):
        return timing
    minutes = re.fullmatch(r"PT([1-9][0-9]{0,3})M", str(length))
    if minutes and int(minutes[1]) <= 1440:
        return {"minutes": int(minutes[1]), "duration_source": _SITES[_CRISTAL][-1]}
    return {}


def _cristal(doc, today, movies, events):
    _require(key(text(_one(doc.select("title")))) == "cartelera cristal cines lugo")
    _require(key(text(_one(doc.select("h1")))) == "cartelera de cristal cines lugo")
    _require(_one(doc.select('link[rel="canonical"]')).get("href") == _SITES[_CRISTAL][-1])
    tabs = doc.select("div.tmb-day-item")
    _require(0 < len(tabs) <= 28)
    days = {}
    for n, tab in enumerate(tabs):
        day = today + timedelta(days=n)
        content = _one(tab.select("div.tmb-day-content"))
        tag = tab.get("data-tag", "")
        number = text(_one(content.select("strong")))
        month = MONTHS[day.month - 1]
        _require(("active" in content.get("class", [])) == (n == 0))
        _require(number in (str(day.day), f"{day.day:02}") and key(tag) == number + month)
        _require(key(text(_one(content.select(".tmb-day-month")))) == month[:3])
        _require(
            key(text(_one(content.select(".tmb-day-name"))))
            == ("hoy" if n == 0 else DAYS[day.weekday()][:3])
        )
        days[tag] = day

    cards = doc.select("article.tmb-movie-row")
    _require(0 < len(cards) <= 100)
    seen = {}
    for card in cards:
        link = _one(card.select("a.tmb-movie-link"))
        code = link.get("data-movie-id", "")
        _require(re.fullmatch(r"[1-9][0-9]{0,11}", code))
        movie = re.fullmatch(
            rf"https://www\.cristalcines\.com/ficha/pelicula/{code}-([a-z0-9-]+)", link.get("href", "")
        )
        raw = text(_one(link.select("h3.tmb-movie-title")))
        _require(movie and key(movie[1]) == key(raw) and raw == link.get("data-movie-title"))
        timing = _cristal_duration(card, link, raw, movies)
        title = re.sub(r"\s*\(\s*Versi[oó]n (?:en )?gall?eg[oa]\s*\)$", "", raw, flags=re.I)
        _require(key(title))
        movie_id = _CRISTAL_ROOT + "#movie-" + code + "-" + movie[1]
        matches = [x for x in movies if x.get("@id") == movie_id or x.get("url") == link["href"]]
        if len(matches) != 1 or any(
            matches[0].get(k) != v for k, v in (("name", raw), ("@id", movie_id), ("url", link["href"]))
        ):
            movie_id = None
        for button in card.select("a.tmb-showtime-btn"):
            group = button.find_parent("div", class_="tmb-type-row")
            _require(group and group.find_parent("article") is card)
            tag = group.get("data-day", "")
            _require(tag in days and tag in group["class"] and tag in card["class"])
            hour = text(_one(button.select("strong")))
            if key(hour) == "sin funcion":
                continue
            _require(re.fullmatch(_HOUR, hour) and hour == button.get("data-showtime"))
            sale = re.fullmatch(
                r"https://www\.reservaentradas\.com/entrada/lugo/cinescristal/([a-z0-9-]+)/([1-9][0-9]{0,11})/\?step=1",
                button.get("href", ""),
            )
            _require(sale and key(sale[1]) in (key(title), key(raw)))
            label = button.get("data-format"), text(_one(button.select("span")))
            _require(label in (("normal", "CAST"), ("vose", "VOSE")))
            _performance(seen, sale[2], (code, tag, hour, label))
            version = ""
            if title == raw:
                version = (
                    "VOSE"
                    if label[0] == "vose"
                    else _cristal_cast(events.get(button["href"]), movie_id, raw, days[tag], hour)
                )
            row = listing("cristal-lugo", code, title, days[tag], hour, version=version)
            if title != raw:
                row["check_language"] = label[1]
            yield row | timing


def _tenerife_movie(card):
    link = _one(card.select("h3.amy-movie-field-title a"))
    url = link.get("href", "")
    slug = re.fullmatch(r"https://multicinestenerife\.com/pelicula/([a-z0-9-]{1,180})", url)
    poster = _one(card.select(".amy-movie-item-poster a"))
    raw = text(link)
    # Algunas fichas usan el título original en la URL y el comercial en el cartel.
    _require(slug and poster.get("href") == url and _one(poster.select("img")).get("alt") == raw)
    cycle = "Charlas de Cine" if raw.startswith("Charlas de Cine: ") else ""
    title = raw.removeprefix("Charlas de Cine: ")
    vose = title.endswith(" (VOSE)")
    title = title.removesuffix(" (VOSE)")
    labels = card.select("div.amy-movie-field-language")
    lengths = card.select("span.amy-movie-field-duration")
    _require(len(labels) <= 1 and len(lengths) <= 1)
    language = text(_one(labels[0].select("div.amy-movie-custom-field-content"))) if labels else ""
    _require(not vose or language in ("", "VOSE"))
    version = language if language in ("VOSE", "Castellano", "Catalán (sin subtítulos)") else ""
    if vose:
        version = "VOSE"
    if title.endswith(" 3D"):
        title = title.removesuffix(" 3D")
        version = (version + " 3D").strip()
    _require(key(title))
    minutes = 0
    if lengths:
        length = re.fullmatch(r"([0-9]{1,2}) horas? ([0-5]?[0-9]) minutos?", text(lengths[0]))
        if length and 0 < (total := int(length[1]) * 60 + int(length[2])) <= 1440:
            minutes = total
    return slug[1], title, version, minutes, cycle


def _tenerife(doc, today):
    _require(
        key(text(_one(doc.select("title"))))
        == "cartelera tenerife multicines tenerife cartelera tu cine en alcampo la laguna"
    )
    # El cine anuncia la URL sin sufijo pero WordPress declara la variante -2.
    source = _SITES[_TENERIFE][-1]
    canonical = _one(doc.select('link[rel="canonical"]')).get("href")
    _require(canonical in (source, source + "-2"))
    _require(all(meta.get("content") == canonical for meta in doc.select('meta[property="og:url"]')))
    table = _one(doc.select("div.amy-movie-showtimews-wrapper"))
    _require(not table.has_attr("hidden") and table.get("aria-hidden") != "true")
    _require(not table.select("[hidden], [aria-hidden=true], del, s"))
    _require(
        not any(
            re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", x["style"], re.I)
            for x in [table, *table.select("[style]")]
            if x.has_attr("style")
        )
    )
    rows = table.select("div.amy-movie-showtimews-row")
    _require(1 < len(rows) <= 101 and _one(table.select(".amy-movie-showtimews-row.header")) is rows[0])
    _require(key(text(_one(rows[0].select("h3.showtimes-title")))) == "horario semanal")
    days = [today + timedelta(days=n) for n in range(7)]
    dates = [(day, day.strftime("%d/%m/%Y"), DAYS[day.weekday()]) for day in days]
    header = [x for x in rows[0].select(".amy-movie-showtimews-cell") if x.select_one(".showtimes-day")]
    _require(len(header) == len(days))
    for (_, label, weekday), cell in zip(dates, header, strict=True):
        _require(text(_one(cell.select(".showtimes-day"))) == label)
        _require(key(text(_one(cell.select("h5")))) == weekday)
    seen = set()
    count = 0
    for row in rows[1:]:
        columns = row.select(".amy-movie-showtimews-cell")
        movie = _one(row.select(".amy-movie-showtimews-cell .amy-movie-item"))
        slug, title, version, minutes, cycle = _tenerife_movie(movie)
        _require(slug not in seen)
        seen.add(slug)
        cells = [x for x in columns if x.select_one(".intro-date-time")]
        _require(len(cells) == len(days))
        for (day, label, weekday), cell in zip(dates, cells, strict=True):
            stamp = _one(cell.select(".intro-date-time"))
            _require(text(_one(stamp.select(".date"))) == label)
            _require(key(text(_one(stamp.select(".th")))) == weekday)
            times = _one(cell.select(".amy-movie-intro-list"))
            for slot in times.select(".amy-movie-intro-times"):
                hour = text(_one(slot.select("span")))
                _require(text(slot) == hour and re.fullmatch(_HOUR, hour))
                item = listing(
                    "multicines-tenerife",
                    slug,
                    title,
                    day,
                    hour,
                    version=version,
                    minutes=minutes,
                    zone=_CANARY,
                )
                if cycle:
                    item["cycle"] = cycle
                count += 1
                yield item
    _require(count == len(table.select(".amy-movie-intro-times")))


def _merge_tenerife(rows, local, day, reference):
    # La misma obra puede publicarse con «y» o «&». Limitar el cruce al título
    # completo y al minuto exacto, sin emparejar subtítulos o sesiones contiguas.
    def slot(r):
        return key(r["title"].replace(" & ", " y ")), r["hour"][:5]

    source = _SITES[_TENERIFE][-1]
    web = defaultdict(list)
    for ref in local:
        web[slot(ref)].append(ref)
    previous = defaultdict(list)
    result = []
    for row in rows:
        if row["cinema_id"] == _TENERIFE and row["date"] == day and slot(row) in web:
            previous[slot(row)].append(dict(row, _prior_minutes=row.get("minutes")))
        else:
            result.append(row)
    for identity, refs in web.items():
        group = previous[identity]
        if group and len({key(r["title"]) for r in group}) == 1:
            refs = [dict(ref, title=group[0]["title"]) for ref in refs]
        programacion.merge(group, refs, _TENERIFE, rows.notices)
        for item in group:
            old = item.pop("_prior_minutes", None)
            if item.get("source_url") == source:
                minutes = item.get("minutes")
                if old and minutes and old != minutes:
                    item.update(
                        durations={"CarteleraCines.es": old, "Cine": minutes},
                        minutes=max(old, minutes),
                        cinema_minutes_source=source,
                        cinema_minutes_date=reference.isoformat(),
                    )
                elif minutes and all(ref["minutes"] == minutes for ref in refs):
                    item["duration_source"] = source
                if item.get("cycle") == "Charlas de Cine":
                    # La taquilla de las charlas es independiente de la ordinaria.
                    item["url"] = ""
                    item["after_note"] = (
                        "Charlas de Cine en Multicines Tenerife puede incluir un coloquio. "
                        "El metraje corresponde a la película."
                    )
            result.append(item)
    rows[:] = result


def _babel_title(title):
    # Las fichas de ciclos incluyen el ciclo separado por una raya del título.
    left, dash, right = title.partition(" – ")
    if dash and key(right) == "preestrenos exclusivos":
        return left
    if dash and re.fullmatch(
        r"cine club|cine con cineastas|cine familiar|wilder cinema|morfilm|proyecto viridiana|[0-9]+ anos [0-9]+ peliculas",
        key(left),
    ):
        return right
    return title


def _babel(doc, today):
    _require(key(text(_one(doc.select("title")))) == "cartelera cines babel")
    _require(_one(doc.select('link[rel="canonical"]')).get("href") == _SITES[_BABEL][-1])
    modified = _one(doc.select('meta[property="article:modified_time"]')).get("content", "")
    try:
        stamp = datetime.fromisoformat(modified)
        _require(stamp.tzinfo)
        updated = stamp.astimezone(_MADRID).date()
    except (ValueError, OverflowError):
        raise SchemaError("Fecha de actualización de Babel inválida.") from None
    _require(0 <= (today - updated).days <= 14)
    cards = doc.select("div.pelicula-content")
    _require(0 < len(cards) <= 100)
    for card in cards:
        header = _one(card.select("div.pelicula-title"))
        raw = text(_one(header.select("h2")))
        title = _babel_title(raw)
        links = [a.get("href", "") for a in _one(card.select(".pelicula-actions")).select("a")]
        _require(len(links) == 2 and key(title))
        page = re.fullmatch(r"https://cinesbabel\.com/([a-z0-9-]{1,180})/", links[0])
        booking = re.fullmatch(
            r"https://www\.reservaentradas\.com/sesiones/valencia/cinesbabel/([a-z0-9-]{1,200})/[1-9][0-9]{0,11}/",
            links[1],
        )
        _require(page and booking and key(page[1]) == key(booking[1]) == key(raw))
        fields = [text(x) for x in header.find_all("div", recursive=False)]
        length = _one(
            [m for f in fields if (m := re.fullmatch(r"Duración: ([1-9][0-9]{0,2}) min\.", f))]
        )
        # El ciclo familiar omite el artículo de este título comercial. Solo se
        # normaliza la ficha exacta verificada, sin afectar a otras películas.
        if page[1] == "cine-familiar-momonsters-pelicula-de-navidad" and length[1] == "72":
            title = "Momonsters. La película de Navidad"
        langs = [f[8:] for f in fields if f.startswith("Idioma: ")]
        subs = [f[12:] for f in fields if f.startswith("Subtítulos: ")]
        _require(len(langs) <= 1 and len(subs) <= 1)
        lang = langs[0] if langs else ""
        version = "Doblada" if key(lang) == "castellano doblada" else ""
        description = f"{lang} · Subtítulos en {subs[0]}" if lang and subs else ""
        _require(len(description) <= 120)
        notice = text(card.select_one(".pelicula-aviso"))
        warning = key(notice)
        sold_out = "entradas agotadas" in warning or "aforo completo" in warning
        sold_dates = {(int(d), int(m)) for d, m in re.findall(r"\b([0-9]{1,2})/([0-9]{1,2})\b", notice)}
        if re.search(r"\b(?:cancelad|suspendid)[ao]s?\b", warning):
            continue
        table = _one(card.select("table.tabla-sesiones"))
        dates = table.select("tr")
        _require(0 < len(dates) <= 100)
        for group in dates:
            cells = group.find_all("td", recursive=False)
            _require(len(cells) >= 2)
            fields = re.fullmatch(r"([a-z]{3}) ([0-9]{1,2}) ([a-z]{3})", key(text(cells[0])))
            _require(fields)
            month = _one([i for i, name in enumerate(MONTHS, 1) if name[:3] == fields[3]])
            day = dated(today, int(fields[2]), month)
            _require(DAYS[day.weekday()][:3] == fields[1])
            for cell in cells[1:]:
                hour = text(cell)
                if not hour:
                    continue
                link = _one(cell.select("a"))
                _require(
                    link.get("href") == links[1] and text(link) == hour and re.fullmatch(_HOUR, hour)
                )
                row = listing(
                    "babel-valencia", page[1], title, day, hour, minutes=int(length[1]), version=version
                )
                if description:
                    row["language_note"] = description
                if sold_out and (not sold_dates or (day.day, day.month) in sold_dates):
                    row["sold_out"] = True
                yield row


def _merge_babel(rows, local, day):
    slots = {(key(x["title"]), x["hour"][:5]): x for x in local}
    for row in rows:
        if row["cinema_id"] != _BABEL or row["date"] != day or not row.get("minutes"):
            continue
        ref = slots.get((key(row["title"]), row["hour"][:5]))
        if ref and row["minutes"] != ref["minutes"]:
            rows.notices.append(
                "Las duraciones difieren entre fuentes. Se usa la indicada por Cines Babel."
            )
            break
    programacion.merge(rows, [dict(item) for item in local], _BABEL, rows.notices)
    # Un idioma con subtítulos no prueba por sí solo que sea la versión original.
    for row in rows:
        if (
            row["cinema_id"] != _BABEL
            or row["date"] != day
            or row.get("source_url") != _SITES[_BABEL][-1]
        ):
            continue
        ref = slots.get((key(row["title"]), row["hour"][:5]))
        if not ref:
            continue
        row.pop("language_note", None)
        row.pop("sold_out", None)
        if ref.get("language_note") and not row.get("version"):
            row["version"] = ref["language_note"]
        if ref.get("sold_out"):
            row["url"] = ""
            note = f"Cines Babel avisa de entradas agotadas para {ref['title']}. Comprueba la disponibilidad."
            if note not in rows.notices:
                rows.notices.append(note)


def parse_schedule(cinema_id, html, reference):
    """La referencia es la fecha solicitada en Golem y la fecha local de lectura en las portadas."""
    doc = BeautifulSoup(html, "html.parser")
    if cinema_id == _CRISTAL:
        movies, events = _cristal_metadata(doc)
    for node in doc.select("script, style, noscript, template"):
        node.decompose()
    if cinema_id == _CRISTAL:
        schedule = _cristal(doc, reference, movies, events)
    else:
        schedule = {_GOLEM: _golem, _NUMAX: _numax, _BABEL: _babel, _TENERIFE: _tenerife}[cinema_id](
            doc, reference
        )
    result = {}
    for row in schedule:
        result[row["date"], row["hour"], row["film_id"], row["version"]] = row
        _require(len(result) <= 500)
    _require(result)
    return list(result.values())


def _applies(cinemas, cinema_id):
    candidates = [c for c in cinemas if c["id"] == cinema_id]
    if len(candidates) != 1:
        return False
    site = candidates[0]
    if cinema_id == _TENERIFE and (
        site.get("recinto_id") != f"cc-{cinema_id}" or site.get("zona", _CANARY.key) != _CANARY.key
    ):
        return False
    name, city, address, postcode, _ = _SITES[cinema_id]
    return (
        site.get("recinto_id", f"cc-{cinema_id}") == f"cc-{cinema_id}"
        and site.get("codigo_postal") == postcode
        and key(site.get("nombre") or "") == key(name)
        and key(site.get("localidad_nombre") or "") == key(city)
        and key(site.get("direccion") or "") == key(address)
    )


def reconcile(rows, cinemas, day, film):
    confirmed = False
    target = key(film or "")
    for cinema_id, (name, _, _, _, base) in _SITES.items():
        if not _applies(cinemas, cinema_id):
            continue
        by_day = cinema_id == _GOLEM
        zone = _CANARY if cinema_id == _TENERIFE else _MADRID
        reference = date.fromisoformat(day) if by_day else datetime.now(zone).date()
        url = base + reference.strftime("%Y%m%d") if by_day else base
        try:
            version = "v3" if cinema_id == _CRISTAL else "v2"
            schedule, when = registro.cached(
                f"diarias:{version}:{cinema_id}:{reference}",
                1800,
                lambda cid=cinema_id, source=url, ref=reference: parse_schedule(cid, fetch(source), ref),
                domain=urlsplit(url).hostname,
            )
        except (registro.Unavailable, OSError, SchemaError, UpstreamError):
            rows.notices.append(f"No se pudo contrastar la cartelera de {name}. {url}")
            continue
        current = [r for r in schedule if r["date"] == day]
        if not current:
            rows.notices.append(f"Sin horarios confirmados de {name} para el {day}. {url}")
            continue
        confirmed = True
        selected = [
            dict(item, cinema_id=cinema_id, source_url=url, checked=programacion.checked(when))
            for item in current
            if not target or target == key(item["title"])
        ]
        if not selected:
            rows.notices.append(f"{name} no identifica ese título el {day}. {url}")
            continue
        for item in selected:
            if label := item.pop("check_language", None):
                notice = f"Confirma el idioma de {item['title']} en {name}. La ficha indica gallego y el botón {label}."
                if notice not in rows.notices:
                    rows.notices.append(notice)
        if cinema_id == _BABEL:
            _merge_babel(rows, selected, day)
        elif cinema_id == _TENERIFE:
            _merge_tenerife(rows, selected, day, reference)
        else:
            programacion.merge(rows, selected, cinema_id, rows.notices)
        if any(
            row["cinema_id"] == cinema_id
            and row.get("date") == day
            and row.get("source_url") != url
            and (not target or target == key(row["title"]))
            for row in rows
        ):
            rows.notices.append(f"Hay pases del proveedor sin confirmar en la web de {name}. {url}")
    return confirmed
