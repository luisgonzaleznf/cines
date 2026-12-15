"""Contrasta duraciones sin crear sesiones ni sustituir una ficha del cine en directo."""

import json
from importlib.resources import files

from ..coincidencias import key

NOTES = json.loads(files("cines").joinpath("datos/metrajes.json").read_bytes())


def reconcile(rows, cinemas, day):
    if not NOTES["checked"] <= day <= NOTES["until"]:
        return
    selected = {}
    for c in cinemas:
        site = NOTES["sites"].get(str(c["id"]))
        if (
            site
            and day >= site.get("checked", NOTES["checked"])
            and key(c.get("nombre") or "") == key(site["name"])
            and key(c.get("localidad_nombre") or "") == key(site["city"])
        ):
            selected[c["id"]] = site
    if not selected:
        return
    for i, row in enumerate(rows):
        site = selected.get(row["cinema_id"])
        if (
            not site
            or row.get("date", day) != day
            or row.get("duration_source")
            or row.get("after_note")
            or row.get("cycle")
            or not row.get("minutes")
        ):
            continue
        film = site["films"].get(str(row.get("film_id")))
        if not film or key(row["title"]) != key(film["title"]):
            continue
        # Una edición del cine puede diferir tanto del catálogo como de otra guía.
        # Proteger el plan de vuelta sin hacer pasar el cálculo por el metraje de la sala.
        duration = film["minutes"]
        if not row.get("durations") and duration == row["minutes"]:
            continue
        guide = row.get("minutes_from_guide") or row.get("slug")
        provider = "Tu Cine" if guide else "CarteleraCines.es"
        values = row.get("durations") or {provider: row["minutes"]}
        rows[i] = dict(
            row,
            durations={**values, "Cine": duration},
            minutes=max(duration, *values.values()),
            cinema_minutes_source=film.get("source") or site["source"],
            cinema_minutes_date=site.get("checked", NOTES["checked"]),
        )
