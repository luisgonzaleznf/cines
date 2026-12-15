"""Orden y explicación de las opciones en plan_movie y compare_sessions."""

from datetime import datetime

from . import planes
from .app import App
from .errors import UsageError

ORDERS = {
    "cercania": "Menor distancia al cine.",
    "inicio": "Inicio más temprano.",
    "regreso": "Regreso estimado más temprano. Las horas desconocidas van al final de cada grupo.",
    "trayecto": "Menor suma de ida y vuelta.",
}


def plan(app: App, q: dict, *, compare=False) -> dict:
    preferred = q.get("formato_preferido", "")
    tags = planes.check_format(preferred)
    criterion = planes.key(q.get("criterio", "")) or "cercania"
    if criterion not in ORDERS:
        raise UsageError("criterio no válido. Usa cercania, inicio, regreso o trayecto")
    for ids in (q.get("cines", []), q.get("peliculas", [])):
        if len(ids) > 100 or any(v <= 0 for v in ids):
            raise UsageError("usa hasta 100 IDs positivos en cines y peliculas")
    for key in ("max_ida_min", "max_vuelta_min"):
        if key in q and not 0 <= q[key] <= 600:
            raise UsageError("usa máximos de ida y vuelta de 0 a 600 minutos")
    if q.get("modo") and ("ida" in q or "vuelta" in q):
        raise UsageError("modo es incompatible con ida o vuelta manuales")
    known_out = bool(q.get("modo")) or "ida" in q
    known_back = bool(q.get("modo")) or "vuelta" in q
    if not known_out and ("max_ida_min" in q or criterion == "trayecto"):
        raise UsageError("indica ida o solicita una ruta con modo")
    if not known_back and ("max_vuelta_min" in q or criterion in ("trayecto", "regreso")):
        raise UsageError("indica vuelta o solicita una ruta con modo")
    limit = q.get("limite", 10 if compare else 3)
    if not 1 <= limit <= 100:
        raise UsageError("límite de 1 a 100")
    query = dict(q, cine_ids=q.get("cines", []), pelicula_ids=q.get("peliculas", []), limite=limit)
    data = app.find(query, all_results=True)
    if not known_back and (q.get("antes_de") or known_out):
        data.setdefault("avisos", []).append(
            "Sin tiempo de vuelta, solo se comprueba el horario hasta el fin estimado."
        )
    if not known_out and known_back:
        data.setdefault("avisos", []).append(
            "Sin tiempo de ida, solo se comprueba el horario desde el inicio."
        )
    options = []
    omitted = False
    for session in data["sesiones"]:
        if session.get("fuente_sesion") and not session.get("fin_estimado"):
            omitted = True
            continue
        s = session.copy()
        if s["ida_min"] > q.get("max_ida_min", float("inf")) or s["vuelta_min"] > q.get(
            "max_vuelta_min", float("inf")
        ):
            continue
        if not known_out:
            s.pop("ida_min", None)
            s.pop("salir", None)
        if not known_back:
            s.pop("vuelta_min", None)
            s.pop("regreso_estimado", None)
        if known_out and known_back:
            s["trayecto_min"] = s["ida_min"] + s["vuelta_min"]
        if tags:
            s["cumple_preferencia"] = planes.has_tags(s["version"], tags)
        options.append(s)

    if omitted:
        data.setdefault("avisos", []).append(
            "Se omiten del plan los pases del exhibidor sin duración confirmada."
        )

    def rank(s):
        # La búsqueda ya ordenó los empates por inicio, distancia y cine.
        if criterion == "regreso":
            value = (
                datetime.fromisoformat(s["regreso_estimado"]).timestamp()
                if s.get("regreso_estimado")
                else float("inf")
            )
        elif criterion == "trayecto":
            value = s["trayecto_min"]
        else:
            value = s["km"] if criterion == "cercania" else 0
        return not s.get("cumple_preferencia", False), value

    options.sort(key=rank)
    order = (f"Primero las sesiones con {preferred}. " if tags else "") + ORDERS[criterion]
    order += " En caso de empate, primero el inicio más temprano y después la menor distancia."
    data.update(planes.page(options, q, limit), orden=order, criterio=criterion)
    if data["sesiones"]:
        first = data["sesiones"][0]
        if compare:
            for option in data["sesiones"]:
                option["diferencia_con_primera"] = difference(option, first)
        else:
            data["recomendacion"] = explain(first, criterion)
    return data


def difference(session, first):
    delta = {"km": round(session["km"] - first["km"], 3)}
    for field, dest in (
        ("inicio", "inicio_min"),
        ("fin_estimado", "fin_min"),
        ("regreso_estimado", "regreso_min"),
    ):
        if session.get(field) and first.get(field):
            t = datetime.fromisoformat(session[field]) - datetime.fromisoformat(first[field])
            delta[dest] = int(t.total_seconds() / 60)
    if "trayecto_min" in session and "trayecto_min" in first:
        delta["trayecto_min"] = session["trayecto_min"] - first["trayecto_min"]
    return delta


def explain(s, criterion):
    hour = datetime.fromisoformat(s["inicio"]).strftime("%H:%M")
    prefix = f"{s['pelicula']} en {s['cine']} a las {hour}. "
    if s.get("sin_confirmar"):
        prefix += "Confirma el pase con el cine antes de desplazarte. "
    if s.get("llegar_antes_de") and s.get("salir"):
        start = datetime.fromisoformat(s["inicio"])

        def clock(field):
            when = datetime.fromisoformat(s[field])
            return when.strftime("%H:%M" if when.date() == start.date() else "%H:%M del %d/%m")

        prefix += f"Sal a las {clock('salir')} para estar en el cine a las {clock('llegar_antes_de')}. "
        if s.get("regreso_estimado") and criterion != "regreso":
            prefix += f"Estarías de vuelta hacia las {clock('regreso_estimado')}. "
    group = "las sesiones compatibles"
    if s.get("cumple_preferencia"):
        group = "las sesiones con el formato preferido"
    elif "cumple_preferencia" in s:
        prefix += "Ninguna sesión compatible cumple el formato preferido. "
    if criterion == "inicio":
        return prefix + f"Es la primera de {group}."
    if criterion == "regreso":
        if not s.get("regreso_estimado"):
            return prefix + "Falta la duración para estimar la vuelta."
        when = datetime.fromisoformat(s["regreso_estimado"]).strftime("%H:%M del %d/%m")
        return prefix + f"Entre {group}, es la que permite volver antes, hacia las {when}."
    if criterion == "trayecto":
        return (
            prefix
            + f"Entre {group}, tiene el trayecto más corto, {s['trayecto_min']} minutos de ida y vuelta."
        )
    return prefix + f"Entre {group}, es la del cine más cercano, a {s['km']:g} km."
