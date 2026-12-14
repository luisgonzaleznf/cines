"""Contraste de las dos fichas de Van Dyck Salamanca con el cine.

Se conserva el directorio del proveedor. Solo una sesión única y compatible
en la web del exhibidor permite agrupar dos filas de una misma película.
"""

import json
import re
import time
from collections import defaultdict
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .. import registro
from ..coincidencias import key
from ..errors import SchemaError
from ..plazo import budget, remaining
from ..tiempos import parse_local, rfc3339, stamp
from .util import DAYS, MONTHS, fetch, listing, text

DOMAIN = "salamanca.cinesvandyck.com"
ROOT = "https://" + DOMAIN
INDEX = ROOT + "/cartelera"
PRIMARY = 17103630
SECOND = 17103631
NAMES = {PRIMARY: "Van Dyck", SECOND: "Van Dyck 7_10"}
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_HOUR = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9](?::00)?")
_SUFFIX = re.compile(r"(.+)\s+\(([^()]+)\)")
_ZONE = ZoneInfo("Europe/Madrid")
_MAX_DETAILS = 24
_TICKET = re.compile(r"https://vandyck\.admit-one\.eu/\?p=tickets&perfCode=[1-9][0-9]{0,13}")


def applies(cinemas):
    return (
        sum(c["id"] in NAMES for c in cinemas) == 2
        and {
            c["id"]
            for c in cinemas
            if c["id"] in NAMES
            and key(c["nombre"]) == key(NAMES[c["id"]])
            and key(c["localidad_nombre"]) == "salamanca"
            and c.get("codigo_postal", "37005") == "37005"
        }
        == NAMES.keys()
    )


def _require(condition):
    if not condition:
        raise SchemaError("No se pudo confirmar la cartelera de Van Dyck Salamanca.")


def _url(slug):
    _require(isinstance(slug, str) and len(slug) <= 120 and _SLUG.fullmatch(slug))
    return ROOT + "/" + slug


def parse_index(html):
    doc = BeautifulSoup(html, "html.parser")
    _require(key(text(doc.title)) == "cartelera cines van dyck salamanca")
    items = doc.select("main ul.collection li article a.group[href]")
    _require(0 < len(items) <= 100)
    entries = defaultdict(list)
    for item in items:
        title = key(text(item.select_one("figcaption h2")))
        slug = item["href"].removeprefix("/")
        _require(title and len(title) <= 512 and ROOT + item["href"] == _url(slug))
        entries[title].append(slug)
    # No adivinar la ficha de dos películas con el mismo título.
    return {title: slugs[0] for title, slugs in entries.items() if len(slugs) == 1}


def _visible(doc):
    """El día, la hora y la versión se contrastan con los enlaces visibles."""
    records = defaultdict(list)
    _require(len(doc.select("section.performances-vert")) == 1)
    for header in doc.select("section.performances-vert > div > time"):
        weekday, number, month, year = key(text(header)).split()
        day = date(int(year), [m[:3] for m in MONTHS].index(month) + 1, int(number))
        _require(DAYS[day.weekday()] == weekday)
        block = header.parent.find_next_sibling("div")
        _require(block)
        for node in block.find_all(recursive=False):
            hour = text(node.select_one("time"))
            _require(len(hour) == 5 and _HOUR.fullmatch(hour))
            language = key(text(node.select_one("small")))
            version = (
                "VOSE"
                if language.split()[:1] == ["vose"]
                else {
                    "doblada": "Doblada",
                    "castellano": "Castellano",
                }.get(language, "")
            )
            active = "agotadas" not in key(text(node)) and "sold-out" not in node.get("class", [])
            href = node.get("href", "")
            _require((node.name == "a" or not active) and (not href or _TICKET.fullmatch(href)))
            if node.has_attr("x-show"):
                token = day.strftime("%Y%m%d") + hour.replace(":", "") + "00"
                _require(node["x-show"] == f"!isPast('{token}')")
            records[day.isoformat(), hour].append((version, active, href))
    return records


def parse_film(html, slug, title):
    """Reduce los datos estructurados públicos a hechos de la sesión, sin enlaces de taquilla."""
    url = _url(slug)
    doc = BeautifulSoup(html, "html.parser")
    display = text(doc.select_one("h1"))
    _require(0 < len(display) <= 512 and key(display) == title)
    try:
        (script,) = doc.select('script[type="application/ld+json"]')
        graph = json.loads(script.string)["@graph"]
        (cinema,) = [x for x in graph if x["@type"] == "MovieTheater"]
        (film,) = [x for x in graph if x["@type"] == "Movie"]
        address = cinema["address"]
        _require(
            cinema["@id"] == ROOT + "#cinema"
            and key(address["addressLocality"]) == "salamanca"
            and ("name" not in cinema or key(cinema["name"]) == "cines van dyck salamanca")
            and address.get("postalCode", "37005") == "37005"
            and (
                "streetAddress" not in address
                or key(address["streetAddress"]).endswith("torres villarroel 40")
            )
            and film["@id"] == film["url"] == url
            and key(film["name"]) == title
        )
        release = date.fromisoformat(film["datePublished"])
        fields = {key(text(dt)): text(dt.find_next_sibling("dd")) for dt in doc.select("dl dt")}
        original = fields.get("titulo original", "")
        year = fields.get("ano", "")
        _require(not year or re.fullmatch(r"[12][0-9]{3}", year))
        length = re.fullmatch(r"PT([1-9]\d{0,3})M", film["duration"])
        _require(length and int(length[1]) <= 1440)
        _require(
            len(original) <= 512
            and ("duracion" not in fields or fields["duracion"] == f"{length[1]} min.")
        )
        visible = _visible(doc)
        events = []
        _require(len(film["event"]) <= 500)
        tickets = set()
        for item in film["event"]:
            _require(
                item["@type"] == "ScreeningEvent"
                and item["location"]["@id"] == cinema["@id"]
                and item["workPresented"]["@id"] == url
            )
            start = rfc3339(item["startDate"])
            _require(
                start.utcoffset() == start.astimezone(_ZONE).utcoffset()
                and not start.second
                and not start.microsecond
            )
            token = start.date().isoformat(), start.strftime("%H:%M")
            _require(visible.get(token) and parse_local(*token, _ZONE) == start)
            candidates = visible[token]
            # El código de la oferta vincula versiones simultáneas aun si la
            # web y el JSON las ordenan de manera diferente. No se guarda.
            offer = item.get("offers", {})
            ticket = offer.get("url", "")
            if ticket:
                _require(_TICKET.fullmatch(ticket) and ticket not in tickets)
                tickets.add(ticket)
                exact = [pair for pair in candidates if pair[2] == ticket]
                candidates = exact or [pair for pair in candidates if not pair[1] and not pair[2]]
            else:
                candidates = [pair for pair in candidates if not pair[2]]
            _require(candidates)
            if len(candidates) != 1:
                sub = key(item.get("subtitleLanguage", ""))
                dubbed = key(item.get("inLanguage", "")) == "castellano" and not sub
                label = "VOSE" if sub == "castellano" else "Doblada" if dubbed else ""
                candidates = [pair for pair in candidates if label and pair[0] == label]
            _require(len(candidates) == 1)
            version, active, _ = candidates[0]
            visible[token].remove(candidates[0])
            if version == "VOSE":
                _require(key(item.get("subtitleLanguage", "")) == "castellano")
            elif version in {"Doblada", "Castellano"}:
                _require(
                    not item.get("subtitleLanguage")
                    and key(item.get("inLanguage", "Castellano")) == "castellano"
                )
            if active and offer.get("availability") == "https://schema.org/InStock":
                events.append(dict(date=token[0], hour=token[1], version=version))
        _require(not any(visible.values()))
        _require(len({(e["date"], e["hour"], e["version"]) for e in events}) == len(events))
        return dict(
            title=title,
            display=display,
            original=key(original),
            original_text=original,
            year=int(year or 0),
            release=release.isoformat(),
            minutes=int(length[1]),
            events=events,
        )
    except (
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        ValueError,
        RecursionError,
        OverflowError,
    ) as exc:
        raise SchemaError("Ficha de Van Dyck incompleta o con formato inesperado.") from exc


def _version(label):
    norm = key(label)
    return {"v o s e": "vose", "doblado": "doblada"}.get(norm, norm)


def _compatible(row, event):
    version = _version(row.get("version", ""))
    return not version or version == _version(event["version"])


def _title(row, index):
    name = key(row["title"])
    if name not in index:
        # Solo es una hipótesis para localizar la ficha. _identity exige que
        # el cine publique el texto entre paréntesis como título original.
        short = _SUFFIX.fullmatch(row["title"])
        if short and key(short[1]) in index:
            return key(short[1])
    return name


def _identity(rows, film):
    ids = {x.get("film_id", 0) for x in rows}
    if len(ids) != 1 or not all(type(i) is int and i > 0 for i in ids):
        return False
    year = film["release"][:4]
    for row in rows:
        if (row.get("release") or str(row.get("year") or ""))[:4] != year:
            return False
        if row.get("year") and str(row["year"]) != year:
            return False
        if key(row["title"]) != film["title"]:
            suffix = _SUFFIX.fullmatch(row["title"])
            if (
                not suffix
                or key(suffix[1]) != film["title"]
                or not film.get("original")
                or key(suffix[2]) != film["original"]
            ):
                return False
    return True


def _pair(rows):
    return {r["cinema_id"] for r in rows} == NAMES.keys()


def _can_group(rows, event):
    return (
        len(rows) == 2
        and _pair(rows)
        and len({r.get("room") or "" for r in rows}) == 1
        and len({r["url"] for r in rows if r.get("url")}) <= 1
        and all(_compatible(row, event) for row in rows)
    )


def _merge(rows, day, verified):
    groups = defaultdict(list)
    output = []
    events = {}
    versions = defaultdict(set)
    if verified:
        for event in verified["events"]:
            if event["date"] == day:
                hour, version = event["hour"], _version(event["version"])
                events[hour, version] = event
                versions[hour].add(version)
    for row in rows:
        if not _HOUR.fullmatch(row["hour"]):
            output.append(dict(row, unverified=True))
            continue
        hour = row["hour"][:5]
        options = versions[hour]
        version = _version(row.get("version", ""))
        if len(options) > 1 and not version:
            # Sin versión no se puede atribuir una entrada a un pase simultáneo.
            continue
        groups[hour, version if len(options) > 1 else next(iter(options), "")].append(row)
    for slot, group in groups.items():
        event = events.pop(slot, None)
        if event and len(group) == 1 and _compatible(group[0], event):
            output.append(_confirmed(group[0], verified, event))
        elif event and _can_group(group, event):
            chosen = min(group, key=lambda x: (not x.get("url"), x["cinema_id"] != PRIMARY))
            session = _confirmed(chosen, verified, event)
            session["references"] = [dict(cine_id=ident, cine=name) for ident, name in NAMES.items()]
            output.append(session)
        else:
            for row in group:
                output.append(dict(row, possible_duplicate=_pair(group), unverified=True))
    for event in events.values():
        # Solo añadir pases de la misma película y el mismo día. No reutilizar
        # el enlace de compra de otro horario ni su versión o sala.
        src = rows[0]
        record = {k: src[k] for k in ("film_id", "title", "year", "original", "release") if k in src}
        record.update(date=day, hour=event["hour"] + ":00", cinema_id=PRIMARY, url="")
        output.append(_confirmed(record, verified, event))
    return output


def _confirmed(row, film, event):
    return dict(
        row,
        minutes=film["minutes"],
        version=event["version"] or row.get("version", ""),
        source_url=film["url"],
        checked=film["checked"],
    )


def _read(titles, target):
    """Lectura acotada y secuencial. Solo se cachean hechos públicos y rutas validadas."""
    next_request = 0.0
    downloads = 0

    def load(key_, url, parser):
        def read():
            nonlocal next_request, downloads
            delay = next_request - time.monotonic()
            if delay > 0:
                time.sleep(remaining(delay))
            remaining()
            next_request = time.monotonic() + 1
            # La caché permite continuar una consulta truncada sin gastar el
            # límite de descargas en las fichas que ya se habían contrastado.
            if url != INDEX:
                downloads += 1
            return parser(fetch(url))

        return registro.cached("vandyck:v2:" + key_, 1800, read, domain=DOMAIN)

    index, verified = {}, {}
    partial = False
    try:
        with budget(34):
            index, _ = load("cartelera", INDEX, parse_index)
            targets = defaultdict(list)
            for row in titles:
                targets[_title(row, index)].append(row)
            # El índice también puede incluir películas que faltan por completo
            # en las dos fichas. Ni el filtro ni el proveedor forman la clave.
            names = [name for name in index if not target or target in name or name in targets]
            priority = sorted(
                names, key=lambda t: (t != target, t not in targets, not _pair(targets.get(t, [])))
            )
            for name in priority:
                batch = targets.get(name, [])
                if batch and len({r.get("film_id") for r in batch}) != 1:
                    continue
                if downloads >= _MAX_DETAILS or remaining() < 1.5:
                    partial = True
                    break
                slug = index[name]
                url = _url(slug)
                try:
                    film, checked = load(
                        "ficha:" + slug, url, lambda html, s=slug, n=name: parse_film(html, s, n)
                    )
                except registro.Unavailable as exc:
                    partial = True
                    if isinstance(exc.__cause__, SchemaError) or exc.__cause__ is None:
                        # Una ficha incompleta o en espera no invalida las demás.
                        continue
                    raise
                if film["title"] == name and (not batch or _identity(batch, film)):
                    verified[name] = dict(
                        film, slug=slug, url=url, checked=stamp(datetime.fromtimestamp(checked, UTC))
                    )
    except (registro.Unavailable, OSError, RuntimeError, ValueError):
        # Ante error de red, cuota o cambio de formato conservar las fichas sin completar.
        partial = True
    return index, verified, partial


def reconcile(rows, day, film=""):
    target = key(film)

    def included(row):
        return (
            row["cinema_id"] in NAMES
            and row["date"] == day
            and (not target or target in key(row["title"]) or target in key(row.get("original", "")))
        )

    selected = [r for r in rows if included(r)]
    index, verified, partial = _read(selected, target)
    groups = defaultdict(list)
    for row in selected:
        groups[_title(row, index)].append(row)
    others = [r for r in rows if not included(r)]
    duration_differs = False
    for name, batch in groups.items():
        info = verified.get(name)
        merged = _merge(batch, day, info)
        others.extend(merged)
        if info and any(r.get("source_url") == info["url"] for r in merged):
            duration_differs |= any(
                bool(r.get("minutes")) and r["minutes"] != info["minutes"] for r in batch
            )
    for name, info in verified.items():
        if name in groups or (target and target not in name and target not in info["original"]):
            continue
        for event in info["events"]:
            if event["date"] != day:
                continue
            item = listing(
                "vandyck",
                info["slug"],
                info["display"],
                date.fromisoformat(day),
                event["hour"],
                minutes=info["minutes"],
                year=info["year"],
                version=event["version"],
                release=info["release"],
            )
            item.update(cinema_id=PRIMARY, original=info["original_text"])
            others.append(_confirmed(item, info, event))
    if partial and hasattr(rows, "notices"):
        rows.notices.append(f"Contraste parcial de Van Dyck Salamanca. Comprueba los pases en {INDEX}.")
    if duration_differs and hasattr(rows, "notices"):
        rows.notices.append(
            "La duración de alguna película de Van Dyck Salamanca difiere de la cartelera general. "
            "La hora de fin se estima con la duración publicada en la ficha del cine."
        )
    rows[:] = others
    return any(included(r) and r.get("source_url", "").startswith(ROOT + "/") for r in rows)


def describe(sessions, notices, source, routed):
    """Explica solo los pases que superaron los filtros, antes del límite de salida."""
    relevant = [s for s in sessions if s["cine_id"] in NAMES and key(s["ciudad"]) == "salamanca"]
    if any(s.get("fichas_origen") for s in relevant):
        notices.append(
            "Los pases que Van Dyck Salamanca confirma como únicos se cuentan una vez. "
            "Las dos fichas se conservan en fichas_origen."
        )
    if any(s.get("posible_duplicado") for s in relevant):
        notices.append(
            "Posibles duplicados entre Van Dyck y Van Dyck 7_10. "
            "Los pases dudosos se muestran por separado. Comprueba la sala y la versión."
        )
    if any(s.get("sin_confirmar") for s in relevant):
        notices.append(
            f"Hay pases sin confirmar en la web de Van Dyck Salamanca. Consulta {INDEX} antes de desplazarte."
        )
    if routed and any(s["cine_id"] == SECOND or s.get("fichas_origen") for s in relevant):
        notices.append(
            "Las dos fichas de Van Dyck indican accesos distintos. La ruta usa la dirección "
            f"de la ficha seleccionada. Confirma la entrada de tu sala en {ROOT}/donde-estamos."
        )
    if any(s.get("fuente_sesion", "").startswith(ROOT + "/") for s in relevant):
        source += " y Cines Van Dyck Salamanca"
    return source
