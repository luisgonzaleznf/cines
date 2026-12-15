"""Los datos fechados complementan un pase vigente y nunca crean horarios."""

import unittest
from datetime import UTC, datetime
from unittest.mock import patch
from urllib.parse import urlsplit

from cines import identidades, planes, precios
from cines.exhibidores import contraste, metrajes, tucine
from cines.recintos import Rows

DAY = "2026-12-15"
ISLANDS = (
    (
        17226228,
        "Multicines Tenerife",
        "San Cristóbal de La Laguna",
        "38208",
        "CC Alcampo, Camino de la Hornera s/n",
    ),
    (
        33228,
        "OCINE 7 Palmas Premium",
        "Las Palmas de Gran Canaria",
        "35019",
        "Av Pintor Felo Monzón, 44",
    ),
)
VENUE = dict(id=188, nombre="Cine Yelmo Imaginalia", localidad_nombre="Albacete", distancia_km=1.5)
ROW = dict(
    cinema_id=188,
    film_id=11755,
    title="Desposados",
    minutes=99,
    hour="19:00:00",
    date=DAY,
    version="",
    url="",
)


class EvidenceTest(unittest.TestCase):
    def test_islas_precios_sin_descargar_ni_asumir_suplementos(self):
        def prices(day, **updates):
            cinemas = [
                dict(
                    id=i,
                    recinto_id=f"cc-{i}",
                    nombre=n,
                    localidad_nombre=city,
                    codigo_postal=cp,
                    direccion=street,
                    distancia_km=1,
                )
                | updates
                for i, n, city, cp, street in ISLANDS
            ]
            with patch("cines.precios.fetch_page", side_effect=AssertionError("Lectura inesperada")):
                return precios.compare(list(identidades.apply(cinemas, [])), day)

        for day, expected in [(DAY, [8.8, 9.9]), ("2026-12-16", [6.1, 6.9])]:
            values = prices(day)
            self.assertEqual([x["euros_no_festivo"] for x in values], expected)
            tenerife, palmas = values
            self.assertIn("17:30", tenerife["condiciones"])
            self.assertNotIn("euros_festivo", tenerife)
            self.assertEqual(tenerife["suplemento_gafas_3d_euros"], 1.5)
            self.assertEqual(palmas["euros_festivo"], 9.9)
            self.assertEqual(palmas["suplemento_screen_x_euros"], 2.5)
            self.assertEqual(palmas["suplemento_dolby_atmos_euros"], 1)
            self.assertEqual(palmas["suplemento_3d_euros"], 2)
            self.assertIn("estrenos", palmas["condiciones"])
        for pair in (prices(DAY, direccion="Otra"), prices("2026-12-14"), prices("2027-01-15")):
            for item in pair:
                self.assertFalse(any("euros" in k for k in item))

    def test_return_and_provenance(self):
        class Source:
            def nearby(self, q):
                return [VENUE]

            def listings(self, city, day, film, releases):
                rows = Rows([ROW])
                metrajes.reconcile(rows, [VENUE], day)
                return rows

        now = datetime(2026, 12, 14, 9, tzinfo=UTC)
        args = dict(ciudad="Albacete", fecha=DAY, ida=0, vuelta=5)
        result = planes.search(args, Source(), now=now)
        (item,) = result["sesiones"]
        self.assertEqual(ROW["minutes"], 99)
        self.assertEqual(item["duraciones_publicadas"], {"CarteleraCines.es": 99, "Cine": 120})
        self.assertEqual(item["duracion_min"], 120)
        self.assertEqual(item["regreso_estimado"], "2026-12-15T21:20:00+01:00")
        self.assertEqual(item["fecha_duracion_cine"], "2026-12-14")
        self.assertEqual(urlsplit(item["fuente_duracion_cine"]).hostname, "cineyelmo.com")
        self.assertNotIn("fuente_contraste", item)
        self.assertIn("más larga", " ".join(result["avisos"]))
        short = planes.search(dict(args, antes_de="21:19"), Source(), now=now)
        self.assertEqual(short["sesiones"], [])

    def test_shorter_venue_estimate_cannot_reduce_the_margin(self):
        values = {"CarteleraCines.es": 140, "Tu Cine": 150}
        rows = [dict(ROW, film_id=11128, title="Dune: Parte Tres", minutes=150, durations=values)]
        metrajes.reconcile(rows, [VENUE], DAY)
        self.assertEqual(rows[0]["minutes"], 150)
        self.assertEqual(rows[0]["durations"], dict(values, Cine=120))
        self.assertNotIn("Cine", values)

    def test_no_new_shows_or_other_editions(self):
        rows = []
        metrajes.reconcile(rows, [VENUE], DAY)
        self.assertFalse(rows)
        for venue, row, day in [
            ({"nombre": "Otro"}, {}, DAY),
            ({"localidad_nombre": "Otra"}, {}, DAY),
            ({}, {"title": "Desposados 2"}, DAY),
            ({}, {"cinema_id": 217}, DAY),
            ({}, {"film_id": 123}, DAY),
            ({}, {"date": "2026-12-16"}, DAY),
            ({}, {"cycle": "Doble"}, DAY),
            ({}, {"after_note": "Debate"}, DAY),
            ({}, {"duration_source": "https://cine.example/ficha"}, DAY),
            ({}, {"date": "2027-01-14"}, "2027-01-14"),
            ({}, {"date": "2026-12-13"}, "2026-12-13"),
        ]:
            with self.subTest(row=row, venue=venue, day=day):
                original = ROW | row
                changed = [original.copy()]
                metrajes.reconcile(changed, [VENUE | venue], day)
                self.assertEqual(changed, [original])

    def test_distributed_values_are_bounded(self):
        for cid, site in metrajes.NOTES["sites"].items():
            self.assertTrue(cid.isdecimal() and site["name"] and site["city"])
            for i, film in site["films"].items():
                url = urlsplit(film.get("source") or site["source"])
                self.assertTrue(i.isdecimal() and film["title"])
                self.assertTrue(0 < film["minutes"] <= 1440)
                self.assertEqual(url.scheme, "https")
                self.assertTrue(url.hostname and not url.username)

    def test_islas_metraje_de_la_edicion_y_solo_desde_su_revision(self):
        site = dict(
            id=204, nombre="Cine Yelmo Las Arenas 3D", localidad_nombre="Las Palmas de Gran Canaria"
        )
        row = dict(
            ROW,
            cinema_id=204,
            film_id=8099655224385423,
            slug="4861-spider-man-brand-new-brand-new-day",
            title="Spider-Man: Brand New Day",
            minutes=152,
        )
        earlier = [dict(row, date="2026-12-14")]
        metrajes.reconcile(earlier, [site], "2026-12-14")
        self.assertNotIn("durations", earlier[0])
        current = [row]
        metrajes.reconcile(current, [site], DAY)
        self.assertEqual(current[0]["durations"], {"Tu Cine": 152, "Cine": 153})
        self.assertEqual(current[0]["cinema_minutes_date"], DAY)
        self.assertEqual(current[0]["minutes"], 153)

    def test_vuelta_en_canarias_con_tres_duraciones_y_un_minuto_de_diferencia(self):
        city = "Las Palmas de Gran Canaria"
        site = dict(id=33228, nombre="OCINE Premium 7 Palmas", localidad_nombre=city, distancia_km=4)
        published = {"CarteleraCines.es": 131, "Tu Cine": 135}
        show = dict(
            ROW,
            cinema_id=33228,
            film_id=11794,
            title="The Holiday (Vacaciones)",
            hour="17:15:00",
            minutes=135,
            durations=published,
        )

        class Source:
            def nearby(self, q):
                return [site]

            def listings(self, city, day, film, releases):
                shows = Rows([show])
                metrajes.reconcile(shows, [site], day)
                return shows

        now = datetime(2026, 12, 14, 9, tzinfo=UTC)
        args = dict(ciudad=city, fecha=DAY, ida=20, vuelta=20)
        result = planes.search(dict(args, antes_de="20:09"), Source(), now=now)
        self.assertEqual(result["zona"], "Atlantic/Canary")
        (item,) = result["sesiones"]
        self.assertEqual(item["duraciones_publicadas"], dict(published, Cine=139))
        self.assertEqual(item["regreso_estimado"], "2026-12-15T20:09:00Z")
        early = planes.search(dict(args, antes_de="20:08"), Source(), now=now)
        self.assertEqual(early["sesiones"], [])
        self.assertNotIn("Cine", published)

    def test_sala_acreditada_solo_para_el_evento_y_sin_pisar_otra_sala(self):
        site = dict(
            id=33228,
            nombre="OCINE Premium 7 Palmas",
            fuente_pases="https://tucine.app/cine/750-ocine-premium-7-palmas/",
        )
        ref = dict(
            ROW,
            cinema_id=33228,
            title="Dune: Parte tres",
            slug="2026-dune-parte-tres",
            guide_event="1166967",
            hour="19:15:00",
            version="Sesiones",
            checked="2026-12-15T10:00:00Z",
        )
        wrong = dict(ref, guide_event="1166966")
        tucine.enrich(wrong, 33228)
        self.assertNotIn("room", wrong)
        tucine.enrich(ref, 33228)
        for room, version in (("", "VOSE"), ("4", ""), ("8", "")):
            primary = Rows(
                [
                    dict(
                        ROW,
                        cinema_id=33228,
                        title=ref["title"],
                        hour=ref["hour"],
                        room=room,
                        version=version,
                    )
                ]
            )
            contraste.merge(primary, [ref], site, DAY)
            self.assertEqual(primary[0]["room"], room or "4")
            if room == "8":
                self.assertNotIn("version_source", primary[0])
                self.assertFalse(primary[0]["version"])
            else:
                self.assertEqual(primary[0]["version"], "VOSE · Atmos · 2D")
                self.assertEqual(primary[0]["version_source"], ref["version_source"])

    def test_version_evidence_matches_only_the_same_event_and_prior_label(self):
        def read(**changes):
            row = dict(
                ROW,
                slug="2026-dune-parte-tres",
                title="Dune: Parte tres",
                guide_event="1161257",
                hour="20:30:00",
                version="SUB ESP · 2D",
            )
            row.update(changes)
            tucine.enrich(row, 188)
            return row

        r = read()
        self.assertEqual(r["version"], "SUB ESP · 2D")
        self.assertNotIn("VOSE", r["version"])
        self.assertIn("version_source", r)
        for change in (
            {"guide_event": "1"},
            {"version": "2D"},
            {"version": "Doblada"},
            {"date": "2026-12-16"},
            {"hour": "20:31:00"},
        ):
            self.assertNotIn("version_source", read(**change))
        primary = Rows([dict(ROW, film_id=11128, title="Dune: Parte tres", hour="20:30:00")])
        r["checked"] = "2026-12-14T20:01:00Z"
        contraste.merge(
            primary, [r], dict(VENUE, fuente_pases="https://tucine.app/cine/13-imaginalia/"), DAY
        )
        self.assertEqual(primary[0]["version_source"], r["version_source"])

    def test_subtitulos_de_yelmo_solo_en_el_evento_y_titulo_verificados(self):
        labels = [
            (188, "1161283", "20:45", "4-la-odisea", "La Odisea"),
            (188, "1161272", "22:25", "3752-club-kid", "Club Kid"),
            (
                188,
                "1161260",
                "21:50",
                "3876-los-juegos-del-hambre-amanecer-en-la-cosecha",
                "Los Juegos del Hambre: Amanecer en la cosecha",
            ),
            (217, "1165020", "20:10", "4-la-odisea", "La Odisea"),
            (217, "1164991", "20:30", "2026-dune-parte-tres", "Dune: Parte tres"),
        ]
        for cid, event, hour, slug, title in labels:
            version = "SUB ESP · 2D" if cid == 188 else "SUB ESP · 2D PREM"
            row = dict(
                ROW, cinema_id=cid, title=title, hour=hour, version=version, slug=slug, guide_event=event
            )
            for change in ({"title": "Burundanga"}, {"version": "Español"}, {"date": "2026-12-16"}):
                other = row | change
                tucine.enrich(other, cid)
                self.assertNotIn("version_source", other)
            tucine.enrich(row, cid)
            self.assertIn("https://cineyelmo.com/", row["version_source"])
            self.assertEqual(row["version"], version)
            self.assertTrue(planes.has_tags(row["version"], planes.check_format("SUB ESP")))
            self.assertFalse(planes.has_tags(row["version"], planes.check_format("VOSE")))

    def test_axion_publishes_only_confirmed_rates_without_requesting_its_site(self):
        c = dict(id=706, nombre="Cines Axion Cordoba", localidad_nombre="Córdoba", distancia_km=1)
        with patch("cines.precios.fetch_page", side_effect=AssertionError("No debe descargar")):
            for day, expected in (("2026-12-15", 7), ("2026-12-16", 4.5)):
                row = precios.compare([c], day)[0]
                self.assertEqual(row["euros_no_festivo"], expected)
                self.assertNotIn("euros_festivo", row)
                self.assertEqual(row["suplemento_gafas_3d_euros"], 1.5)
            expired = precios.compare([c], "2027-01-14")[0]
            self.assertNotIn("euros_no_festivo", expired)
            self.assertNotIn("suplemento_gafas_3d_euros", expired)
            self.assertEqual(expired["fuente"], row["fuente"])

    def test_limited_tariff_does_not_make_an_automated_request(self):
        c = dict(id=4593, nombre="Neocine Premium Myrtea", localidad_nombre="Murcia", distancia_km=1)
        with patch("cines.precios.fetch_page", side_effect=AssertionError("No debe descargar")):
            row = precios.compare([c], "2026-12-16")[0]
            self.assertEqual(row["euros_no_festivo"], 5.2)
            self.assertEqual(row["euros_festivo"], 6.9)
            self.assertEqual(row["comprobado_en"][:10], "2026-12-14")
            expired = precios.compare([c], "2027-01-14")[0]
            self.assertNotIn("euros_no_festivo", expired)
            self.assertEqual(expired["fuente"], row["fuente"])
