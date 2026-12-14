"""Cruza fuentes de exhibidores con el proveedor sin inferir pases, detalles o enlaces."""

import re
from datetime import UTC, date, datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from . import planes, registro


def _read(site, key, ttl, fetch):
    domain = urlsplit(site.get("fuente_pases", site["url_cartelera"])).hostname
    return registro.cached(key, ttl, fetch, domain=domain)


def source_for(site):
    name = site.get("adaptador")
    if name == "tucine":
        from .exhibidores import tucine

        return tucine.Guide(site)
    if name == "donostia":
        from .exhibidores import donostia

        return donostia
    if name == "cineteca":
        from .exhibidores import cineteca

        return cineteca
    if name == "filmoteca":
        from .exhibidores import filmoteca

        return filmoteca
    if name == "bejar":
        from .exhibidores import bejar

        return bejar
    if name == "broadway":
        from .exhibidores import broadway

        return broadway
    if name == "ocine":
        from .exhibidores import ocine

        return ocine
    return None


def checked(value):
    return planes.stamp(datetime.fromtimestamp(value, UTC))


def site_prices(site, day):
    connector = source_for(site)
    if not connector or not hasattr(connector, "price"):
        return None
    try:
        # La fecha se conserva porque las promociones pueden cambiar incluso entre dos martes.
        values, when = _read(
            site,
            f"tarifa:{site['recinto_id']}:{day}",
            86400,
            lambda: connector.price(date.fromisoformat(day)),
        )
        return {**values, "comprobado_en": checked(when)}
    except registro.Unavailable as exc:
        return {
            "fuente": site["url_cartelera"],
            "condiciones": f"{exc}. Comprueba la tarifa en la web del cine.",
        }


def facilities(site):
    connector = source_for(site)
    if connector and hasattr(connector, "facility"):
        details, when = _read(site, f"salas:{site['recinto_id']}", 30 * 86400, connector.facility)
        return {**details, "comprobado_en": checked(when)}
    return site.get("instalaciones")


def programmed(site, venue_id, day, film, notices):
    connector = source_for(site)
    if not connector or not hasattr(connector, "schedule"):
        return None
    today = datetime.now(ZoneInfo(site.get("zona", "Europe/Madrid"))).date()
    cache_key = "pases:" + site["recinto_id"]
    # Una fuente con índice y fichas individuales solo abre las del día solicitado.
    # Cuando la portada contiene la semana, reutilizar la misma lectura para todas las fechas.
    if hasattr(connector, "schedule_result"):
        result, when = _read(
            site,
            f"{cache_key}:{day}",
            900,
            lambda: connector.schedule_result(today, date.fromisoformat(day)),
        )
        rows = result["rows"]
        notices.extend(result["notices"])
    elif site.get("adaptador") in {"filmoteca", "cineteca"}:
        rows, when = _read(
            site, f"{cache_key}:{day}", 900, lambda: connector.schedule(today, date.fromisoformat(day))
        )
    else:
        rows, when = _read(site, cache_key, 1800, lambda: connector.schedule(today))
    target = planes.key(film)
    selected = []
    details = {}
    if getattr(connector, "NOTICE", None):
        notices.append(connector.NOTICE)
    matches = [dict(raw) for raw in rows if raw["date"] == day]
    if hasattr(connector, "normalize"):
        for raw in matches:
            getattr(connector, "prepare", connector.normalize)(raw)
        if target:
            # Reservar el presupuesto de fichas para la película solicitada.
            exact = [
                r
                for r in matches
                if target in {planes.key(r["title"]), planes.key(r.get("original", ""))}
            ]
            if exact:
                matches = exact
    for raw in matches:
        row = dict(
            raw,
            cinema_id=venue_id,
            checked=checked(when),
            source_url=site.get("fuente_pases", site["url_cartelera"]),
        )
        slug = row.get("slug")
        if (
            slug
            and not row.get("minutes")
            and hasattr(connector, "details")
            and (slug in details or len(details) < 6)
        ):
            if slug not in details:
                try:
                    details[slug], _ = _read(
                        site,
                        f"ficha:{site['recinto_id']}:{slug}",
                        86400,
                        lambda slug=slug: connector.details(slug),
                    )
                except registro.Unavailable:
                    details[slug] = {}
            row.update(
                {k: v for k, v in details[slug].items() if v and k in {"minutes", "year", "original"}}
            )
        if not target or any(
            target in planes.key(value) for value in (row["title"], row.get("original", ""))
        ):
            selected.append(row)
    if not selected:
        dates = {r["date"] for r in rows}
        if site.get("adaptador") == "tucine" and not matches:
            notices.append(
                f"Tu Cine no muestra pases de {site['nombre']} el {day}. "
                f"Puede que la programación esté incompleta. {site['url_cartelera']}"
            )
        elif site.get("adaptador") in {"filmoteca", "cineteca", "donostia"} and not matches:
            notices.append(
                f"Sin proyecciones verificadas en {site['nombre']} para el {day}. {site['url_cartelera']}"
            )
        elif dates and day > max(dates):
            notices.append(
                f"{site['nombre']} todavía no publica programación para esa fecha. {site['url_cartelera']}"
            )
        elif target:
            notices.append(f"{site['nombre']} no anuncia ese título el {day}.")
        else:
            notices.append(f"{site['nombre']} no anuncia pases para el {day}. {site['url_cartelera']}")
    return selected


def _alternate(provider, official):
    """Un subtítulo omitido solo concuerda con un pase único de la misma hora."""
    long = provider["title"]
    short = planes.key(official["title"])
    parenthesis = re.fullmatch(r"(.+)\s+\([^()]+\)", long)
    if parenthesis and " " in short and planes.key(parenthesis[1]) == short:
        return True
    same_length = provider.get("minutes") and provider["minutes"] == official.get("minutes")
    if ":" in long and same_length and planes.key(long.partition(":")[0]) == short:
        return True
    # Título comercial escrito con cifras o letras. No convertir otros números
    # ni usar una distancia de edición para unir secuelas.
    return (
        long == "2+2"
        and short == "dos dos"
        and "+" in official["title"]
        and provider.get("year") == official.get("year")
    )


def _agreement(left, right, fields=("version", "room", "url")):
    """Cuenta coincidencias explícitas. Una contradicción impide atribuir una entrada."""
    score = 0
    for field in fields:
        a, b = left.get(field), right.get(field)
        if not a or not b:
            continue
        if field == "version":
            a, b = (
                re.sub(r"\bdoblado\b", "doblada", planes.key(x).replace("v o s e", "vose"))
                for x in (a, b)
            )
        if str(a) != str(b):
            return -1
        score += 1
    return score


def merge(rows, local, cinema_id, notices):
    """Solo enriquecer si hay un pase único, mismo cine, fecha, título y hora."""

    def identity(r):
        return r["date"], r["hour"][:5], planes.key(r["title"])

    existing = {}
    slots = {}
    seen = set()
    distinct = []
    for row in rows:
        if row["cinema_id"] == cinema_id:
            # Una fila repetida del proveedor no representa dos candidatas
            # para el cruce con las versiones que distingue el exhibidor.
            slot = planes.show_key(row)
            if slot in seen:
                continue
            seen.add(slot)
            existing.setdefault(identity(row), []).append(row)
            slots.setdefault(identity(row)[:2], []).append(row)
        distinct.append(row)
    if len(distinct) != len(rows):
        rows[:] = distinct
    matched = set()
    local = list({planes.show_key(r): r for r in local if r["cinema_id"] == cinema_id}.values())
    local_titles = {}
    for row in local:
        local_titles.setdefault(identity(row), []).append(row)
    for official in local:
        matches = existing.get(identity(official), [])
        if not matches:
            candidates = [
                r
                for r in slots.get(identity(official)[:2], [])
                if id(r) not in matched and identity(r) not in local_titles and _alternate(r, official)
            ]
            if len(candidates) == 1:
                matches = candidates
        if not matches:
            rows.append(official)
            continue
        variants = local_titles[identity(official)]
        pairs = [(_agreement(r, official), r) for r in matches]
        best = max(score for score, _ in pairs)
        compatible = [r for score, r in pairs if score == best]
        conflict = (
            best < 0
            and len(matches) == len(variants) == 1
            and _agreement(matches[0], official, ("room", "url")) >= 0
        )
        if best < 0 and not conflict:
            rows.append(official)
            continue
        if len(compatible) > 1:
            notices.append(
                "Se mantienen las distintas versiones o salas del proveedor para un mismo horario."
            )
            continue
        old = compatible[0]
        if id(old) in matched:
            rows.append(official)
            continue
        scores = [_agreement(old, r) for r in variants]
        if best < max(scores):
            rows.append(official)
            continue
        if scores.count(best) > 1:
            # Un pase genérico no permite atribuir su entrada a la primera
            # variante que aparezca en la ficha del cine.
            if old in rows:
                rows.remove(old)
            rows.append(official)
            if (
                warning
                := "Hay varios pases del cine para un horario sin identificar. Comprueba las entradas con el cine."
            ) not in notices:
                notices.append(warning)
            continue
        matched.add(id(old))
        if old.get("year") and official.get("year") and old["year"] != official["year"]:
            if (
                warning
                := "Años distintos entre fuentes. Se conserva el pase del cine sin mezclar identificadores ni entradas."
            ) not in notices:
                notices.append(warning)
            old.clear()
            old.update(official)
            continue
        if conflict:
            notices.append("Versiones contradictorias para una sesión. Consulta la web del cine.")
            old.update(version="", url="")
        else:
            old["version"] = official.get("version") or old.get("version", "")
        # Una duración general de la obra solo rellena un dato ausente.
        # Si la sesión ya tiene minutos, no le adjuntes una fuente ajena.
        if official.get("minutes") and (not official.get("duration_source") or not old.get("minutes")):
            old["minutes"] = official["minutes"]
            old.pop("duration_source", None)
            if official.get("duration_source"):
                old["duration_source"] = official["duration_source"]
        for field in ("original", "year", "room", "cycle", "source_url", "checked"):
            if official.get(field):
                old[field] = official[field]
