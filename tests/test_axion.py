"""Carteleras sintéticas de Axion. Sin red, cookies ni datos de venta reales."""

import json
import unittest
from unittest.mock import Mock, patch

from cines import recintos, registro
from cines.errors import SchemaError
from cines.exhibidores import axion

SITE = dict(
    id=706,
    nombre="Cines Axion Cordoba",
    localidad_nombre="Córdoba",
    direccion="Avenida Arcángel S/N",
    codigo_postal="14010",
)
URL = "https://cordoba.cinesaxion.com/index?pag=cartelera"
DAY = "2026-12-15"
SPIDER = "Spider-Man: Brand New Day (Reestreno)"


def script(data):
    return f"<script>addToJSON('s', {json.dumps(data, ensure_ascii=False)})</script>"


def card(movie, title, days):
    summary = {}
    grid = ""
    for label, shows in days:
        grid += f'<div class="fch-format">{label}</div><div class="sesiones-dia">'
        items = {}
        for number, hour, room, version in shows:
            tag = f"({version})" if version else ""
            grid += f'<div class="grupo cont-ses" id-ses="{number}"><div>{hour}h<p>{tag}</p></div></div>'
            items[f"175-{number}"] = dict(
                Id=number,
                IdRecinto="175",
                Fecha=label,
                FechaSesion=label,
                Horatxt=hour,
                Hora=f"{tag} {hour}",
                Formato=tag,
                PasePrivado=0,
                NombreEvento=title,
                Sala=str(room),
                IdSala=room,
            )
        summary.update([next(iter(items.items()))])
        grid += script(items) + "</div>"
    return f"""<div class="cartelera columna2">
        <div class="cartelera-titulo"><b><div class="ver-ficha" id-ficha="{movie}">{title}</div></b></div>
        <div class="cartelera-imagen"><a href="https://cordoba.cinesaxion.com/index?pag=ficha&evento={movie}">
        <img id-ficha="{movie}"></a></div>
        <div class="scroll lista-sesiones">{grid}</div>{script(summary)}</div>"""


def page(cards):
    return f"""<title>Córdoba | Cines Axion</title>
        <div class="titulo-slider"><div class="ver-ficha" id-ficha="11">Comprar</div></div>
        {cards}<div class="cartelera columna2 to-delete">#titulo-2#</div>
        <div id="proximamente">Dune: Parte Tres 19:15h</div>
        <!-- <div class="cont-ses">17:50h</div> -->
        <input id="idPag" value="cartelera"><input id="idRecinto" value="175">"""


PAGE = page(
    card(
        11,
        "El faro",
        [
            ("31/12/2027", [(101, "17:15", 2, "")]),
            ("01/01/2028", [(102, "20:30", 9, "VOSE"), (103, "20:30", 4, "")]),
        ],
    )
)


def old(title, hour):
    return dict(
        cinema_id=706, date=DAY, film_id=35, title=title, hour=hour + ":00", url="venta", minutes=94
    )


class Axion(unittest.TestCase):
    def test_duration_requires_matching_poster_and_link(self):
        doc = (
            page(card(11, "DOS + DOS", [("15/12/2026", [(104, "17:15", 3, "")])]))
            .replace("evento=11", "evento=1537")
            .replace(
                "<img id-ficha",
                '<img src="https://cordoba.cinesaxion.com/obj/LCinesD_dat/eventos/JPg001ky.jpg" id-ficha',
            )
        )
        self.assertEqual(axion.parse_schedule(706, doc)[0]["minutes"], 85)
        self.assertFalse(axion.parse_schedule(706, doc.replace("JPg001ky", "otro"))[0].get("minutes"))

    def setUp(self):
        self.saved = {}
        self.read = self.enterContext(patch.object(axion, "fetch", return_value=PAGE))
        self.enterContext(patch.object(registro, "cached", side_effect=self.cached))

    def cached(self, label, seconds, load, *, domain):
        self.assertEqual((seconds, domain), (1800, "cordoba.cinesaxion.com"))
        if label not in self.saved:
            self.saved[label] = load(), 1797271200
        return self.saved[label]

    def test_same_page_two_years_and_two_rooms(self):
        rows = recintos.Rows()
        self.assertTrue(axion.reconcile(rows, [SITE], "2028-01-01", "El faro"))
        self.assertEqual(
            [(r["hour"], r["version"], r["room"]) for r in rows],
            [("20:30:00", "VOSE", "9"), ("20:30:00", "", "4")],
        )
        self.assertTrue(all(r["source_url"] == URL and r["checked"] and not r["url"] for r in rows))
        previous = recintos.Rows()
        self.assertTrue(axion.reconcile(previous, [SITE], "2027-12-31"))
        self.assertEqual(
            [(r["hour"], r["film_id"]) for r in previous], [("17:15:00", rows[0]["film_id"])]
        )
        self.assertFalse(any("IdRecinto" in str(v) or "id-ses" in str(v) for v in self.saved.values()))
        self.read.assert_called_once_with(URL)

    def test_full_day_corrects_guide_and_keeps_other_dates_and_venues(self):
        hours = [f"{n}:00" for n in range(14, 23)]
        self.read.return_value = page(
            card(11, "El faro", [("15/12/2026", [(i, h, 5, "") for i, h in enumerate(hours, 101)])])
            + card(12, SPIDER, [("15/12/2026", [(120, "22:10", 4, "")])])
        )
        other = [
            dict(old("Otra", "19:15"), cinema_id=680),
            dict(old("Otra", "19:15"), date="2026-12-16"),
        ]
        rows = recintos.Rows([old("El faro", h) for h in hours] + [old("Dune", "19:15")] + other)
        self.assertTrue(axion.reconcile(rows, [SITE], DAY))
        self.assertEqual([r for r in rows if r["title"] == "Otra"], other)
        selected = [r for r in rows if r["cinema_id"] == 706 and r["date"] == DAY]
        self.assertEqual(len(selected), 10)
        self.assertTrue(all(r["source_url"] == URL for r in selected))
        self.assertEqual(
            [(r["title"], r["hour"], r["url"]) for r in selected if r["title"] != "El faro"],
            [(SPIDER, "22:10:00", "")],
        )
        self.assertEqual(
            [(r["film_id"], r["url"]) for r in selected if r["title"] == "El faro"],
            [(35, "venta")] * len(hours),
        )
        self.assertIn("discrepancias", rows.notices[0])

    def test_missing_day_partial_sale_or_failed_read_preserves_provider(self):
        original = old("La isla", "19:30")
        for value in (PAGE, PAGE.replace('id-ses="102"', 'id-ses="104"'), ""):
            self.saved.clear()
            self.read.return_value = value
            rows = recintos.Rows([original.copy()])
            self.assertFalse(axion.reconcile(rows, [SITE], DAY))
            self.assertEqual(rows, [original])
            self.assertTrue(rows.notices)
        self.read.return_value = page(card(11, SPIDER, [("15/12/2026", [(120, "22:10", 4, "")])]))
        rows = recintos.Rows([original.copy()])
        self.assertTrue(axion.reconcile(rows, [SITE], DAY))
        self.assertIn(original, rows)
        self.assertIn("sin confirmar", rows.notices[0])

    def test_expired_shows_can_disappear_from_one_card_only(self):
        self.read.return_value = page(
            card(
                11,
                "El faro",
                [
                    ("14/12/2026", [(101, "22:15", 2, "")]),
                    ("15/12/2026", [(102, "18:15", 2, "")]),
                ],
            )
            + card(12, SPIDER, [("15/12/2026", [(103, "22:10", 4, "")])])
        )
        rows = recintos.Rows()
        self.assertTrue(axion.reconcile(rows, [SITE], DAY))
        self.assertEqual([(r["date"], r["hour"]) for r in rows], [(DAY, "18:15:00"), (DAY, "22:10:00")])

    def test_nearly_complete_page_without_replacement_keeps_provider(self):
        hours = [f"{n}:00" for n in range(14, 23)]
        self.read.return_value = page(
            card(11, "El faro", [("15/12/2026", [(i, h, 5, "") for i, h in enumerate(hours, 101)])])
        )
        missing = old("La isla", "19:15")
        rows = recintos.Rows([old("El faro", h) for h in hours] + [missing.copy()])
        self.assertTrue(axion.reconcile(rows, [SITE], DAY))
        self.assertEqual(len(rows), 10)
        self.assertIn(missing, rows)
        self.assertIn("sin confirmar", rows.notices[0])

    def test_fallback_requires_a_replacement_and_keeps_its_source(self):
        # La consulta pública falló antes de llegar al cruce de la cartelera oficial.
        # Las guías coincidían en 28 de 29 pases, con una discrepancia en cada una.
        common = [old(f"Obra {i}", f"{15 + i // 4}:{15 * (i % 4):02}") for i in range(28)]
        extra = old("Dune", "19:15")
        replacement = old("Spider-Man", "22:10")
        provider = Mock()
        provider.listings.return_value = common + [extra]

        def consult(items):
            def cached(label, seconds, load, *, domain):
                if domain == "cordoba.cinesaxion.com":
                    raise registro.Unavailable()
                self.assertEqual(domain, "tucine.app")
                return [dict(item, url="") for item in items], 1797271200

            with patch.object(registro, "cached", side_effect=cached):
                return recintos.Combined(provider, [SITE]).listings("Córdoba", DAY)

        rows = consult(common + [replacement])
        self.assertEqual(len(rows), 29)
        self.assertNotIn(extra, rows)
        (found,) = [r for r in rows if r["title"] == "Spider-Man"]
        self.assertTrue(found["unverified"] and not found["url"])
        self.assertEqual(found["source_url"], "https://tucine.app/cine/1968-cines-axion-cordoba/")
        self.assertTrue(any("Dune 19:15" in n for n in rows.notices))
        self.assertIn("no está disponible", rows.notices[0])
        self.assertIn(extra, consult(common))
        self.assertIn(extra, consult(common[:-1] + [replacement]))

    def test_unreadable_html_has_a_different_notice_from_an_unavailable_site(self):
        self.read.return_value = "<html></html>"
        rows = recintos.Rows()
        self.assertFalse(axion.reconcile(rows, [SITE], DAY))
        self.assertIn("no permite validar", rows.notices[0])

    def test_rejects_mixed_incomplete_or_private_showings(self):
        for a, b in (
            ("Córdoba |", "Reus |"),
            ('value="175"', 'value="176"'),
            ('value="cartelera"', 'value="proximamente"'),
            ("cordoba.cinesaxion", "reus.cinesaxion"),
            ('id-ficha="11"', 'id-ficha="30"'),
            ('id-ses="102"', 'id-ses="101"'),
            ("20:30h", "20:35h"),
            ("(VOSE)</p>", "</p>"),
            ("01/01/2028</div>", "02/01/2028</div>"),
            ('"PasePrivado": 0', '"PasePrivado": 1'),
            ('"IdRecinto": "175"', '"IdRecinto": "140"'),
            ('"NombreEvento": "El faro"', '"NombreEvento": "Otra"'),
            ('"IdSala": 2', '"IdSala": 3'),
            ("addToJSON('s', {", "addToJSON('s', {bad"),
            ('class="sesiones-dia"', 'class="otra"'),
            ("</div><script>", "</div><div></div><script>"),
        ):
            with self.subTest(a=a), self.assertRaises(SchemaError):
                axion.parse_schedule(706, PAGE.replace(a, b, 1))

    def test_invalid_or_ambiguous_madrid_time(self):
        for label in ("31/02/2028", "26/03/2028", "29/10/2028"):
            with self.subTest(label=label), self.assertRaises(SchemaError):
                axion.parse_schedule(706, page(card(11, "El faro", [(label, [(101, "02:30", 4, "")])])))

    def test_another_site_or_duplicate_identity_does_not_fetch(self):
        for sites in (
            [SITE, SITE],
            [dict(SITE, codigo_postal="14011")],
            [dict(SITE, recinto_id="cc-680")],
            [dict(SITE, direccion="Otra calle")],
            [dict(SITE, id=680)],
        ):
            self.assertFalse(axion.reconcile(recintos.Rows(), sites, DAY))
        self.read.assert_not_called()
