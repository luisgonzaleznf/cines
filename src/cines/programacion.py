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
    # La portada contiene una ventana entera. Se filtra por día al leerla para
    # evitar una descarga por cada fecha y título consultados en la misma sesión.
    rows, when = _read(site, "pases:" + site["recinto_id"], 1800, lambda: connector.schedule(today))
    target = planes.key(film)
    selected = []
    details = {}
    if getattr(connector, "NOTICE", None):
        notices.append(connector.NOTICE)
    matches = [dict(raw) for raw in rows if raw["date"] == day]
    if hasattr(connector, "normalize"):
        for raw in matches:
            connector.normalize(raw)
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
        if not target or target in {planes.key(row["title"]), planes.key(row.get("original", ""))}:
            selected.append(row)
    if not selected:
        dates = {r["date"] for r in rows}
        if dates and day > max(dates):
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


def merge(rows, local, cinema_id, notices):
    """Solo enriquecer si hay un pase único, mismo cine, fecha, título y hora."""

    def identity(r):
        return r["date"], r["hour"][:5], planes.key(r["title"])

    existing = {}
    slots = {}
    for row in rows:
        if row["cinema_id"] == cinema_id:
            existing.setdefault(identity(row), []).append(row)
            slots.setdefault(identity(row)[:2], []).append(row)
    matched = set()
    local_titles = {identity(r) for r in local}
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
        if len(matches) > 1:
            notices.append(
                "Se mantienen las distintas versiones o salas del proveedor para un mismo horario."
            )
            continue
        old = matches[0]
        if id(old) in matched:
            rows.append(official)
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
        if (
            old.get("version")
            and official.get("version")
            and planes.key(old["version"]) != planes.key(official["version"])
        ):
            notices.append("Versiones contradictorias para una sesión. Consulta la web del cine.")
            old.update(version="", url="")
        else:
            old["version"] = official.get("version") or old.get("version", "")
        for field in ("minutes", "original", "year", "source_url", "checked"):
            if official.get(field):
                old[field] = official[field]
