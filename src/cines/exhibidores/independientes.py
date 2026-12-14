"""Pases explícitos de Cine Juventud y el Palacio de Congresos de Jaca."""

import hashlib
import json
import re
import time
from datetime import date, datetime, timedelta
from html import unescape
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .. import programacion, registro
from ..coincidencias import key
from ..errors import SchemaError
from ..plazo import remaining
from .util import DAYS, MONTHS, dated, duration_for, fetch, listing, text

_JUVENTUD = 698
_JACA = 16938825
_SITES = {
    _JUVENTUD: (
        "Cine Juventud Ciudad Rodrigo",
        "Ciudad Rodrigo",
        "Travesia Campo San Vicente",
        "37500",
        "https://cinejuventud.com/",
    ),
    _JACA: (
        "Palacio de Congresos de Jaca",
        "Jaca",
        "Avenida Juan XXIII 17",
        "22700",
        "https://congresosjaca.es/programas/cine-en-jaca/",
    ),
}
_HOUR = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
_STAMP = re.compile(rf"[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}T{_HOUR}:00(?:Z|\+0[012]:00)")
_LINE = re.compile(
    r"([a-záéíóú]+) ([0-9]{1,2}) (?:de )?([a-z]+),?\s*(?:-\s*)?([01]?[0-9]|2[0-3])(?:[:.]([0-5][0-9]))?\s*h\.?\s*(?:\((VOSE)\))?",
    re.I,
)


def _require(ok):
    if not ok:
        raise SchemaError("No se pudo confirmar la cartelera publicada por el recinto.")


def _one(items):
    items = list(items)
    _require(len(items) == 1)
    return items[0]


def _week(doc, today):
    label = _one(key(text(h)) for h in doc.select("h3") if key(text(h)).startswith("cartelera del "))
    m = re.fullmatch(
        r"cartelera del ([0-9]{1,2})(?: de ([a-z]+))? al ([0-9]{1,2}) de ([a-z]+)(?: de ([0-9]{4}))?",
        label,
    )
    _require(m and m[4] in MONTHS and (not m[2] or m[2] in MONTHS))

    def nearby(number, month):
        return dated(today, int(number), MONTHS.index(month) + 1, past=6, future=14)

    start, end = nearby(m[1], m[2] or m[4]), nearby(m[3], m[4])
    _require(0 <= (end - start).days < 7 and (not m[5] or m[5] == str(end.year)))
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return {DAYS[d.weekday()][:2]: d for d in days}


def _hidden(node):
    return (
        node.has_attr("hidden")
        or node.get("aria-hidden") == "true"
        or any(c.startswith("vc_hidden-") for c in node.get("class", []))
        or re.search(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", node.get("style", ""), re.I)
    )


def _poster(card, first):
    # La leyenda y el texto alternativo del cartel son los únicos títulos de esta página.
    image = _one(card.select("img.vc_single_image-img"))
    label = image.get("alt", "")
    size = f"{image.get('width')}x{image.get('height')}"
    _require(label == image.get("title") and re.fullmatch(r"[1-9][0-9]{1,3}x[1-9][0-9]{1,3}", size))
    src = re.fullmatch(
        r"https://cinejuventud\.com/wp-content/uploads/([0-9]{4})/(0[1-9]|1[0-2])/([\w-]{1,180})\.(?:jpe?g|png|webp)",
        image.get("src", ""),
        re.I,
    )
    _require(src and re.fullmatch(re.escape(label) + r"(?:-[0-9]+)?", src[3], re.I))
    # No reciclar una semana sin año de una cartelera antigua.
    age = (first.year - int(src[1])) * 12 + first.month - int(src[2])
    _require(0 <= age <= 2 and label.endswith("-" + size))
    raw = label.removesuffix("-" + size)
    _require(re.fullmatch(r"[^\W_]+(?:-[^\W_]+)*", raw) and any(c.isalpha() for c in raw))
    title = raw.replace("-", " ")
    return title[:1].upper() + title[1:]


def _juventud(doc, today):
    _require(key(text(_one(doc.select("title")))) == "cine juventud tu cine en ciudad rodrigo")
    _require(
        "cine juventud travesia campo de san vicente 37500 ciudad rodrigo salamanca"
        in key(text(_one(doc.select("footer"))))
    )
    week = _week(doc, today)
    cards = doc.select("div.wpb_column")
    _require(0 < len(cards) <= 100)
    for card in cards:
        if _hidden(card) or any(_hidden(p) for p in card.parents):
            continue
        schedule = card.select(".qode-accordion-holder")
        if not schedule:
            continue
        group = _one(schedule)
        _require(key(text(_one(group.select("h4")))) == "horarios")
        title = _poster(card, min(week.values()))
        lines = group.select(".qode-accordion-content h3")
        _require(lines)
        for node in lines:
            m = re.fullmatch(rf"([a-záéíóú]{{2}}) ({_HOUR}(?:\s*-\s*{_HOUR})*)", text(node), re.I)
            _require(m and key(m[1]) in week)
            for hour in m[2].split("-"):
                yield listing("cine-juventud", key(title), title, week[key(m[1])], hour.strip())


def _event_url(url):
    _require(len(url) <= len("https://congresosjaca.es/evento/cine-/") + 180)
    _require(re.fullmatch(r"https://congresosjaca\.es/evento/cine-[a-z0-9]+(?:-[a-z0-9]+)*/", url))
    return url


def _venue(event):
    site = event["location"]
    addr = site["address"]
    _require(
        event["@type"] == "Event"
        and event["eventStatus"] == "https://schema.org/EventScheduled"
        and event["eventAttendanceMode"] == "https://schema.org/OfflineEventAttendanceMode"
        and key(site["name"]) == "palacio de congresos de jaca"
        and key(addr["streetAddress"]) == "av juan xxiii 17"
        and key(addr["addressLocality"]) == "jaca"
        and addr["postalCode"] == "22700"
        and key(addr["addressCountry"]) == "espana"
    )
    return site["name"]


def _card(event, links, first, last):
    venue = _venue(event)
    url = _event_url(event["url"])
    link = _one(a for a in links if a["href"] == url)
    card = link.find_parent("article")

    def field(cls):
        return text(_one(card.select("." + cls)))

    _require(text(link) == event["name"] and field("decm_venue") == venue)
    _require(field("ecs-excerpt") == " ".join(event["description"].split()))
    # La zona técnica de la agenda no es fiable. Contrastar las etiquetas civiles.
    end_month = MONTHS[last.month - 1][:3] + " " if last.month != first.month else ""
    label = f"{MONTHS[first.month - 1][:3]} {first.day} {end_month}{last.day} {last.year}"
    _require(key(field("decm_date")) == label and field("decm_time") == f"{first:%H:%M} - {last:%H:%M}")
    return card


def _children(event, links, first, last, title):
    # La tarjeta solo sirve para localizar la ficha, nunca para generar un pase.
    card = _card(event, links, first, last)
    post = re.fullmatch(r"event_article_([1-9][0-9]{0,9})", card.get("id", ""))
    poster = event["image"]
    _require(post and len(title) <= 512 and first.date() < last.date() and first.time() == last.time())
    _require(
        re.fullmatch(
            r"https://congresosjaca\.es/wp-content/uploads/[0-9]{4}/[0-9]{2}/[\w-]{1,180}\.(?:jpe?g|png|webp)",
            poster,
            re.I,
        )
    )
    _require(_one(card.select("img[src]"))["src"] == poster and not _hidden(card))
    _require(not any(_hidden(n) for n in card.select(".decm_date,.decm_time,.decm_venue,.ecs-excerpt")))
    return dict(
        title=title,
        name=event["name"],
        url=event["url"],
        post=post[1],
        poster=poster,
        dates=[str(first.date()), str(last.date())],
        hour=first.strftime("%H:%M"),
    )


def _jaca(doc, today, children):
    _require(
        key(text(_one(doc.select("title"))))
        == "cine en jaca palacio de congresos y exposiciones de jaca"
    )
    _require("avenida juan xxiii 17 jaca" in key(text(_one(doc.select("footer")))))
    script = _one(doc.select('script[type="application/ld+json"]'))
    schema = json.loads(script.string)
    events = schema["@graph"]
    _require(
        schema["@context"] == "https://schema.org"
        and isinstance(events, list)
        and 0 < len(events) <= 100
    )
    links = doc.select("article.act-post h3.entry-title a[href]")
    for event in events:
        movie = re.fullmatch(r"CINE «([^«»]+)»", event.get("name", ""), re.I)
        if not movie or event.get("eventStatus") != "https://schema.org/EventScheduled":
            continue
        _require(key(movie[1]) and all(_STAMP.fullmatch(event[k]) for k in ("startDate", "endDate")))
        first = datetime.fromisoformat(event["startDate"])
        last = datetime.fromisoformat(event["endDate"])
        start, end = first.date(), last.date()
        if end < today or (end - start).days not in range(7):
            continue
        if event["description"] == "CINE INFANTIL":
            try:
                children.append(_children(event, links, first, last, movie[1]))
            except (SchemaError, LookupError, TypeError):
                # Una ficha incompleta no invalida otros pases desglosados.
                continue
            continue
        lines = [
            _LINE.fullmatch(" ".join(line.split()))
            for line in event["description"].splitlines()
            if line.strip()
        ]
        # El intervalo de la agenda puede abarcar días sin película.
        if not lines or not all(lines):
            continue
        _card(event, links, first, last)
        url = event["url"]
        dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        shows = []
        timing = duration_for(url, movie[1], "poster", [event.get("image")])
        for m in lines:
            day = _one(
                d
                for d in dates
                if d.day == int(m[2])
                and MONTHS[d.month - 1] == key(m[3])
                and DAYS[d.weekday()] == key(m[1])
            )
            hour = f"{int(m[4]):02d}:{m[5] or '00'}"
            shows.append(
                listing(
                    "palacio-jaca", key(movie[1]), movie[1], day, hour, version="VOSE" if m[6] else ""
                )
                | timing
            )
        _require(
            shows[0]["date"] == str(start)
            and shows[-1]["date"] == str(end)
            and shows[0]["hour"] == first.strftime("%H:%M:%S")
            and shows[-1]["hour"] == last.strftime("%H:%M:%S")
        )
        yield from shows


_PAIR = re.compile(
    rf"([a-záéíóú]+) ([0-9]{{1,2}}) de ([a-z]+) y ([a-záéíóú]+) ([0-9]{{1,2}})(?: de ([a-z]+))?, ({_HOUR}) h\.?",
    re.I,
)


def _child_shows(html, item):
    url = _event_url(item["url"])
    doc = BeautifulSoup(html, "html.parser")
    for node in doc.select("svg, template, noscript, style, [hidden], [aria-hidden=true]"):
        node.decompose()
    _require(_one(doc.select('link[rel="canonical"]')).get("href") == url)
    _require(
        key(text(_one(doc.select("title"))))
        == key(item["name"]) + " palacio de congresos y exposiciones de jaca"
    )
    schema = json.loads(_one(doc.select('script[type="application/ld+json"]')).string)
    _require(isinstance(schema, list))
    event = _one(schema)
    venue = _venue(event)
    _require(
        event["@context"] in ("http://schema.org", "https://schema.org")
        and event["url"] == url
        and event["name"] == item["name"]
        and event["image"] == item["poster"]
        and unescape(event["description"]).replace(r"\n", "").strip() == "<p>CINE INFANTIL</p>"
    )
    main = _one(doc.select("#tribe-events-content.tribe-events-single"))
    _require(not _hidden(main) and not any(_hidden(p) for p in main.parents))
    _require(text(_one(main.select("h1.tribe-events-single-event-title"))) == item["name"])
    post = _one(main.select("div.tribe_events.status-publish.tribe_events_cat-cine"))
    _require(post.get("id") == "post-" + item["post"] and not _hidden(post))
    _require(_one(post.select(".tribe-events-event-image img[src]"))["src"] == item["poster"])
    _require(text(_one(post.select(".tribe-venue"))) == venue)
    _require(
        key(text(_one(post.select(".tribe-address")))) == "av juan xxiii 17 jaca huesca 22700 espana"
    )
    body = _one(post.select(".tribe-events-single-event-description"))
    lines = body.find_all("p", recursive=False)
    _require(len(lines) >= 2 and not _hidden(body) and not any(_hidden(n) for n in body.find_all()))
    _require(
        not re.search(
            r"\b(?:cancelad[ao]s?|anulad[ao]s?|aplazad[ao]s?|suspendid[ao]s?|cambio de fecha)\b",
            key(text(main)),
        )
    )
    pair = _PAIR.fullmatch(text(lines[0]))
    length = re.fullmatch(r"Duración: ([1-9][0-9]{0,3}) min\.?", text(lines[1]), re.I)
    _require(pair and length and int(length[1]) <= 1440 and pair[7] == item["hour"])
    _require(
        not any(re.search(r"\b(?:duración:|[0-9]{1,2}:[0-9]{2}\b)", text(n), re.I) for n in lines[2:])
    )
    # Los dos días deben estar escritos en la frase. Los extremos del intervalo
    # y el calendario técnico solo confirman la fecha civil y el año de cada uno.
    rows = []
    for i, (side, weekday, number, month) in enumerate(
        (("start", pair[1], pair[2], pair[3]), ("end", pair[4], pair[5], pair[6] or pair[3]))
    ):
        day = date.fromisoformat(item["dates"][i])
        _require(
            (key(weekday), int(number), key(month))
            == (DAYS[day.weekday()], day.day, MONTHS[day.month - 1])
        )
        label = f"{day.day}/{MONTHS[day.month - 1]} - {pair[7]}"
        value = _one(post.select(f"abbr.tribe-events-{side}-datetime"))
        _require(value.get("title") == str(day) and text(value) == label)
        _require(text(_one(main.select(f".tribe-events-schedule .tribe-event-date-{side}"))) == label)
        stamp = event[side + "Date"]
        _require(
            stamp[:19] == f"{day}T{pair[7]}:00" and re.fullmatch(r"Z|\+0[012]:00|\+02:30", stamp[19:])
        )
        row = listing(
            "palacio-jaca", key(item["title"]), item["title"], day, pair[7], minutes=int(length[1])
        )
        rows.append(dict(row, film_page=url, duration_source=url))
    return rows


def _index(html, venue, today):
    doc = BeautifulSoup(html, "html.parser")
    for node in doc.select("svg, template, noscript"):
        node.decompose()
    _require(_one(doc.select('link[rel="canonical"]')).get("href") == _SITES[venue][-1])
    children = []
    items = _juventud(doc, today) if venue == _JUVENTUD else _jaca(doc, today, children)
    out = []
    for item in items:
        _require(len(out) < 300)
        out.append(item)
    return out, children


def parse(html, venue, today):
    return _index(html, venue, today)[0]


def _detail(item, next_read):
    url = _event_url(item["url"])
    delay = next_read - time.monotonic()
    if delay > 0:
        time.sleep(remaining(delay))
    remaining()
    return _child_shows(fetch(url), item)


def reconcile(rows, cinemas, day, film=""):
    confirmed = False
    for venue, (name, city, street, postal, url) in _SITES.items():
        matches = [c for c in cinemas if c.get("id") == venue]
        if len(matches) != 1:
            continue
        c = matches[0]
        if (
            key(c.get("nombre") or ""),
            key(c.get("localidad_nombre") or ""),
            key(c.get("direccion") or ""),
            c.get("codigo_postal"),
        ) != (key(name), key(city), key(street), postal):
            continue
        today = datetime.now(ZoneInfo("Europe/Madrid")).date()
        next_read = 0

        def load(url=url, venue=venue, today=today):
            nonlocal next_read
            next_read = time.monotonic() + 1
            return _index(fetch(url), venue, today)

        try:
            (shows, children), checked = registro.cached(
                f"independientes:v2:{venue}:{today}", 900, load, domain=urlsplit(url).hostname
            )
        except registro.Unavailable:
            rows.notices.append(f"No se pudo validar la programación de {name}. {url}")
            continue
        selected = [
            dict(r, checked=programacion.checked(checked), source_url=url)
            for r in shows
            if r["date"] == day
        ]
        candidates = [
            item
            for item in children
            if day in item["dates"]
            and (not film or key(item["title"]) == key(film))
            and not any(
                r["hour"][:5] == item["hour"] and key(r["title"]) == key(item["title"]) for r in selected
            )
        ]
        if candidates:
            try:
                item = _one(candidates)
                fingerprint = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()
                extra, stamp = registro.cached(
                    f"jaca:infantil:{fingerprint}",
                    900,
                    lambda item=item, next_read=next_read: _detail(item, next_read),
                    domain=urlsplit(url).hostname,
                )
                selected.extend(
                    dict(r, checked=programacion.checked(stamp), source_url=item["url"])
                    for r in extra
                    if r["date"] == day
                )
            except (registro.Unavailable, SchemaError):
                rows.notices.append(f"No se pudo validar la ficha de cine infantil de Jaca. {url}")
        if not selected:
            rows.notices.append(
                f"{name} no muestra pases con fecha y hora comprobables para el {day}. {url}"
            )
            continue
        confirmed = True
        local = [
            dict(show, cinema_id=venue)
            for show in selected
            if not film or key(show["title"]) == key(film)
        ]
        if local and venue == _JUVENTUD:
            rows.notices.append(
                "Cine Juventud identifica los títulos mediante el texto alternativo de sus carteles."
            )
        programacion.merge(rows, local, venue, rows.notices)
    return confirmed
