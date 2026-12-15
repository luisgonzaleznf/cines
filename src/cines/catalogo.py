"""Consultas de catálogo, pendientes, estrenos, tarifas y entradas para MCP."""

import re
from datetime import date, datetime, timedelta

from . import cadenas, cartelera, perfil, planes, precios, programacion, recintos, registro
from .app import App, config
from .errors import UsageError


def movie(app: App, q: dict) -> dict:
    title = q.get("pelicula", "").strip()
    year, film_id = q.get("anio", 0), q.get("pelicula_id", 0)
    if (
        not planes.key(title)
        or len(title.encode()) > 512
        or film_id < 0
        or (year and not 1800 <= year <= 3000)
    ):
        raise UsageError("indica un título y, opcionalmente, un año o identificador válidos")
    info = app.source.movie(title)
    if (year and year != info.get("anio")) or (film_id and film_id != info.get("pelicula_id")):
        raise UsageError(
            "la ficha no coincide con el año o el identificador solicitado. Prueba con el título original"
        )
    return info


def cinema(app: App, q: dict) -> dict:
    name, ident = planes.key(q.get("cine", "")), q.get("cine_id", 0)
    if ident < 0 or (not name and ((not ident and not q.get("recinto_id")) or q.get("cine"))):
        raise UsageError("indica cine o cine_id de la zona solicitada")
    area, now, day = app.area(q)
    matches = [c for c in area["cines"] if (not ident or c["id"] == ident) and recintos.selected(q, c)]
    notices = area.get("avisos", []).copy()
    out = dict(fuente=area["fuente"], fecha=day, zona=str(now.tzinfo), cines=matches, avisos=notices)
    if len(matches) != 1:
        notices.append(
            "Hay varias coincidencias. Repite con cine_id para consultar la ficha."
            if matches
            else "No se ha encontrado el cine en ese radio."
        )
        return out
    selected = matches[0]
    try:
        rows = recintos.scoped(app.source, matches).listings(
            recintos.query_city(selected), day, "", False
        )
        notices.extend(getattr(rows, "notices", ()))
    except (RuntimeError, ValueError, OSError):
        notices.append("No se pudo confirmar la programación de ese día.")
    else:
        shows = [s for s in rows if s["cinema_id"] == selected["id"] and s["date"] == day]
        if selected["id"] not in getattr(rows, "unconfirmed", ()):
            out["sesiones_publicadas"] = len({planes.show_key(s) for s in shows})
        formats = sorted({s["version"] for s in shows if s.get("version")})
        if formats:
            out["versiones_publicadas"] = formats
    rooms, url = ([], "") if app.demo else cartelera.rooms(selected)
    if site := recintos.site_of(selected):
        try:
            if facilities := programacion.facilities(site):
                out["instalaciones"] = facilities
        except registro.Unavailable:
            notices.append("No se pudo actualizar la información de instalaciones del cine.")
    if (
        not app.demo
        and not rooms
        and "instalaciones" not in out
        and (building := cadenas.building(selected, day))
    ):
        out["fuente_salas"] = building["fuente"]
        if "numero_salas" in building:
            out["instalaciones"] = building
    if url:
        out["fuente_salas"] = url
    if rooms:
        out["salas"] = rooms
        notices.append(
            "La cartelera no identifica la sala de cada pase. Comprueba la accesibilidad de la sesión con el cine."
        )
    elif "instalaciones" in out:
        notices.append(
            "Información general del cine. Comprueba la sala y la accesibilidad de cada pase."
        )
    else:
        notices.append(
            "Instalaciones sin confirmar. Las versiones de los pases no acreditan el equipamiento de cada sala."
        )
    return out


def prices(app: App, q: dict) -> dict:
    name = planes.key(q.get("cine", ""))
    if q.get("cine") and not name:
        raise UsageError("indica parte del nombre del cine")
    ids = set(q.get("cines", []))
    if any(v <= 0 for v in ids):
        raise UsageError("usa IDs positivos en cines")
    area, now, day = app.area(q, prices=True)
    selected = [c for c in area["cines"] if recintos.selected(q, c) and (not ids or c["id"] in ids)]
    notices = area.get("avisos", []).copy()
    notices.append(
        "Tarifas orientativas de adulto no socio, por importe ascendente si no es festivo. No se comprueba el calendario de festivos. Confirma el precio de la sesión en taquilla o en la web de compra."
    )
    if app.demo:
        notices.append("Cines y tarifas ficticios de demostración.")
    if not selected:
        notices.append("Ningún cine cercano coincide con los filtros.")
    return dict(
        fecha=day,
        zona=str(now.tzinfo),
        consultado_en=planes.stamp(now),
        moneda="EUR",
        fuente_cines=area["fuente"],
        precios=precios.compare(selected, day, app.demo),
        avisos=notices,
    )


def watchlist(q: dict) -> dict:
    start, limit = q.get("inicio", 0), q.get("limite", 20)
    if start < 0 or not 1 <= limit <= 100:
        raise UsageError("el inicio debe ser cero o mayor y el límite debe estar entre 1 y 100")
    title = q.get("titulo", "")
    part = planes.key(title)
    if title.strip() and not part:
        raise UsageError("incluye alguna letra o cifra en el título")
    cfg = config()
    if not cfg.get("exportacion"):
        raise RuntimeError("no hay una exportación de Letterboxd vinculada")
    try:
        rows = perfil.load(dict(cfg, titulos_es={}))["films"]
    except perfil.NoExport as exc:
        raise RuntimeError("la carpeta vinculada aún no contiene una exportación de Letterboxd") from exc
    except (ValueError, RuntimeError, OSError) as exc:
        raise RuntimeError("no se pudo leer la exportación de Letterboxd vinculada") from exc
    total = 0
    films = []
    for row in rows:
        if part and part not in planes.key(row["name"]):
            continue
        total += 1
        if total <= start or len(films) >= limit:
            continue
        if len(row["name"]) > 512:
            raise RuntimeError("la exportación contiene un título no válido o superior a 512 caracteres")
        film = {"titulo": row["name"]}
        if row.get("year"):
            film["anio"] = row["year"]
        films.append(film)
    return dict(
        inicio=start, limite=limit, total=total, peliculas=films, hay_mas=total > start + len(films)
    )


def releases(app: App, q: dict) -> dict:
    days, limit = q.get("dias", 7), q.get("limite", 20)
    if not 1 <= days <= 14 or not 1 <= limit <= 100:
        raise UsageError("usa de 1 a 14 días y un límite de 1 a 100 películas")
    area, now, first = app.area(q)
    last = (date.fromisoformat(first) + timedelta(days=days - 1)).isoformat()
    today = now.date().isoformat()
    if first < today:
        raise UsageError("elige hoy o una fecha posterior para consultar estrenos")
    notices = area.get("avisos", []).copy()
    eligible = [c for c in area["cines"] if recintos.general_source(c)]
    if len(eligible) != len(area["cines"]):
        notices.append(
            "Los exhibidores sin fecha de estreno confirmada solo figuran en la cartelera normal."
        )
    cities = list(dict.fromkeys(recintos.query_city(c) for c in eligible))
    if len(cities) > planes.MAX_CITIES:
        cities = cities[: planes.MAX_CITIES]
        notices.append("Cobertura parcial. Solo se han consultado las seis localidades más cercanas.")
    seen = set()
    failures = []
    films = {}
    for city in cities:
        ids = {c["id"] for c in eligible if recintos.query_city(c) == city}
        try:
            rows = app.source.releases(city, first, last)
        except (RuntimeError, OSError, ValueError) as exc:
            failures.append(exc)
            notices.append(f"No se pudo consultar {city}.")
            continue
        for row in rows:
            cid, mid = row["cinema_id"], row["film_id"]
            if (
                cid not in ids
                or mid <= 0
                or not row["title"].strip()
                or not first <= row["date"] <= last
            ):
                continue
            try:
                start = planes.parse_local(row["date"], row["hour"], now.tzinfo)
            except ValueError:
                continue
            key = planes.show_key(row)
            if start.timestamp() < now.timestamp() or key in seen:
                continue
            seen.add(key)
            film = films.setdefault(
                mid,
                dict(
                    pelicula_id=mid,
                    titulo=row["title"],
                    estado="sin_fecha",
                    primera_sesion=planes.stamp(start),
                    sesiones=0,
                    cines=[],
                ),
            )
            release = row.get("release") or ""
            try:
                valid = date.fromisoformat(release).isoformat() == release
            except ValueError:
                valid = False
            if valid:
                film.update(
                    fecha_estreno=release, estado="proximo" if release > today else "en_cartelera"
                )
            if start.timestamp() < datetime.fromisoformat(film["primera_sesion"]).timestamp():
                film["primera_sesion"] = planes.stamp(start)
            film["sesiones"] += 1
            if cid not in film["cines"]:
                film["cines"].append(cid)
    if failures and len(failures) == len(cities):
        raise failures[0]
    items = [f for f in films.values() if not q.get("solo_proximos") or f["estado"] == "proximo"]
    for film in items:
        film["cines"].sort()
    items.sort(
        key=lambda f: (datetime.fromisoformat(f["primera_sesion"]), f["titulo"], f["pelicula_id"])
    )
    notices.append(
        "Solo estrenos etiquetados con pases publicados en la zona. Un preestreno puede preceder a la fecha oficial."
    )
    return dict(
        fuente=area["fuente"],
        zona=str(now.tzinfo),
        desde=first,
        hasta=last,
        peliculas=items[:limit],
        total_encontrado=len(items),
        avisos=notices,
    )


def valid_time(value: str) -> bool:
    return re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value) is not None


def ticket_available(session: dict) -> bool:
    return (
        not session.get("sin_confirmar")
        and not session.get("posible_duplicado")
        and cartelera.valid_ticket(session.get("entrada", ""))
    )


def ticket(app: App, q: dict) -> dict:
    title = q.get("pelicula", "").strip()
    cid, mid = q.get("cine_id", 0), q.get("pelicula_id", 0)
    if not planes.key(title) or cid < 0 or mid < 0 or (q.get("cine") and not planes.key(q["cine"])):
        raise UsageError("indica el título de la película y filtros válidos")
    at = q.get("hora", "")
    if at and not valid_time(at):
        raise UsageError("usa hora HH:MM")
    query = dict(
        q,
        pelicula=title,
        _titulo_exacto=True,
        desde=at,
        hasta=at,
        cine_ids=[cid] if cid else [],
        pelicula_ids=[mid] if mid else [],
    )
    data = app.find(query, all_results=True)
    matches = [
        s
        for s in data["sesiones"]
        if (not cid or s["cine_id"] == cid) and (not mid or s["pelicula_id"] == mid)
    ]
    options = [{k: v for k, v in s.items() if k != "entrada"} for s in matches[:10]]
    out = dict(
        fuente=data["fuente"], estado="sin_sesiones", total_encontrado=len(matches), sesiones=options
    )
    if data.get("avisos"):
        out["avisos"] = list(data["avisos"])
    if len(matches) > 1:
        out["estado"] = "varias_sesiones"
        out.setdefault("avisos", []).append(
            "Se muestran hasta diez opciones. Elige un cine, hora y versión antes de pedir el enlace."
        )
    elif matches:
        if ticket_available(matches[0]):
            out.update(estado="disponible", entrada=matches[0]["entrada"])
        else:
            out["estado"] = "sin_enlace"
    elif data.get("titulos_sugeridos"):
        out["titulos_sugeridos"] = data["titulos_sugeridos"]
        out.setdefault("avisos", []).append(
            "Hay coincidencias parciales. Confirma la película y vuelve a pedir la entrada con el título completo."
        )
    else:
        out.setdefault("avisos", []).append(
            "No hay coincidencias exactas con esos filtros. Comprueba el título completo, el cine y la hora en buscar_sesiones."
        )
    return out
