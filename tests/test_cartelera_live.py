"""Pruebas públicas voluntarias. No usan la ubicación ni los datos del perfil."""

import os
import unittest
from datetime import UTC, datetime

from cines import cartelera, planes


class PublicProviderTest(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CINES_LIVE") == "1", "consulta pública con CINES_LIVE=1")
    def test_live(self):
        client = cartelera.Client()
        place = {"ciudad": "Madrid", "radio": 5}
        cinemas = client.nearby(place)
        self.assertTrue(cinemas)
        day = datetime.now(planes.zone(place, cinemas)).date().isoformat()
        rows = client.listings(place["ciudad"], day)
        print(f"Madrid {day} · {len(cinemas)} cines y {len(rows)} sesiones antes de filtrar")
        if rows:
            by_title = client.listings(place["ciudad"], day, rows[0]["title"])
            print(f"Sesiones por título de la primera película publicada · {len(by_title)}")

    @unittest.skipUnless(os.getenv("CINES_AUDIT") == "1", "auditoría pública con CINES_AUDIT=1")
    def test_cobertura(self):
        client = cartelera.Client()
        now = datetime.now(UTC)
        print(f"Consulta UTC {now.isoformat()} · Radio de 5 km y hasta 50 cines.")
        for city in (
            "Madrid",
            "Barcelona",
            "Valladolid",
            "Medina del Campo",
            "Las Palmas de Gran Canaria",
        ):
            with self.subTest(city=city):
                place = {"ciudad": city, "radio": 5}
                cinemas = client.nearby(place)
                ids = {c["id"] for c in cinemas}
                zone = planes.zone(place, cinemas)
                day = now.astimezone(zone).date().isoformat()
                rows = client.listings(city, day)
                shows = [r for r in rows if r["date"] == day and r["cinema_id"] in ids]
                matched = {r["cinema_id"] for r in shows}
                print(
                    f"{city} · {day} · {zone} · cercanos={len(ids)} con_sesiones={len(matched)} "
                    f"sesiones={len(shows)} versión={sum(bool(r['version']) for r in shows)} "
                    f"duración={sum(r['minutes'] > 0 for r in shows)} enlace={sum(bool(r['url']) for r in shows)}"
                )
                if rows and ids:
                    self.assertTrue(
                        shows, "ninguna sesión coincide con los cines cercanos y la fecha elegida"
                    )
