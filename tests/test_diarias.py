"""Carteleras sintéticas. No se lee la red ni se abre la taquilla."""

import json
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

from cines import recintos, registro
from cines.coincidencias import check_format, has_tags
from cines.errors import SchemaError
from cines.exhibidores import diarias
from cines.exhibidores.util import listing

TODAY = date(2027, 12, 31)
DAY = "2028-01-01"
GOLEM = dict(
    id=17097802,
    nombre="Golem Yamaguchi",
    localidad_nombre="Pamplona",
    direccion="Plaza Yamaguchi, 9 bajo",
    codigo_postal="31008",
)
NUMAX = dict(
    id=16746220,
    nombre="Numax",
    localidad_nombre="Santiago de Compostela",
    direccion="Concepción Arenal, 9, Baixo",
    codigo_postal="15702",
)
CRISTAL = dict(
    id=689,
    nombre="Cines Cristal",
    localidad_nombre="Lugo",
    direccion="Calle Monteros Río, 25-27",
    codigo_postal="27002",
)
G_URL = "https://www.golem.es/golem/golem-yamaguchi/20280101"
N_URL = "https://www.numax.org/cinema?locale=es"
C_URL = "https://www.cristalcines.com/peliculas/cartelera"
TENERIFE = dict(
    id=17226228,
    recinto_id="cc-17226228",
    nombre="Multicines Tenerife",
    codigo_postal="38208",
    direccion="CC Alcampo, Camino de la Hornera s/n",
    localidad_nombre="San Cristóbal de La Laguna",
)
T_URL = "https://multicinestenerife.com/cartelera-tenerife"


def tenerife_page(first=TODAY):
    week = [(first + timedelta(days=n)) for n in range(7)]
    labels = "lunes martes miércoles jueves viernes sábado domingo".split()
    head = "".join(
        f'<div class="amy-movie-showtimews-cell"><h5>{labels[d.weekday()]}</h5>'
        f'<div class="showtimes-day">{d:%d/%m/%Y}</div></div>'
        for d in week
    )

    def card(title, slug, lang, times):
        url = f"https://multicinestenerife.com/pelicula/{slug}"
        cells = ""
        for day, slots in zip(week, times + [()] * (7 - len(times)), strict=True):
            hours = "".join(f'<div class="amy-movie-intro-times"><span>{h}</span></div>' for h in slots)
            cells += f"""<div class="amy-movie-showtimews-cell">
            <div class="intro-date-time"><div class="th">{labels[day.weekday()]}</div>
            <div class="date">{day:%d/%m/%Y}</div></div>
            <div class="amy-movie-intro-list">{hours}<a href="https://venta.example/">Entradas</a></div>
            </div>"""
        return f"""<div class="amy-movie-showtimews-row">
        <div class="amy-movie-showtimews-cell"><div class="amy-movie-item">
        <div class="amy-movie-item-poster"><a href="{url}"><img alt="{title}"></a></div>
        <h3 class="amy-movie-field-title"><a href="{url}">{title}</a></h3>
        <div class="amy-movie-field-language"><div class="amy-movie-custom-field-content">{lang}</div></div>
        <span class="amy-movie-field-duration">01 horas 35 minutos</span>
        <div class="amy-movie-field-release_date">30/12/2030</div></div></div>{cells}</div>"""

    return (
        f"""<title>Cartelera Tenerife - Multicines Tenerife - Cartelera - Tu cine en Alcampo La Laguna</title>
        <link rel="canonical" href="{T_URL}-2"><meta property="og:url" content="{T_URL}-2">
        <div class="amy-movie-showtimews-wrapper"><div class="amy-movie-showtimews-row header">
        <h3 class="showtimes-title">Horario semanal</h3>{head}</div>"""
        + card("Charlas de Cine: Faro &amp; Piedra (VOSE)", "ciclo-faro", "", [(), ("19:00",)])
        + card("Faro &amp; Piedra", "faro", "Castellano", [("16:45",), ("21:15", "22:30")])
        + "</div>"
    )


G_PAGE = """
<title>Cartelera Golem Yamaguchi</title>Plaza Yamaguchi, 9 · 31008 Pamplona
<a href="/golem/golem-yamaguchi"><span class="txtNegNoDia">Viernes<br>31/12/2027</span></a>
<a href="/golem/golem-yamaguchi/20280101"><span class="txtNegDia">Sábado<br>01/01/2028</span></a>
<table><tr><td bgcolor="#ffffff">
<a href="/golem/pelicula/El-faro" class="txtNegXXL m5">El faro</a>
<a href="/golem/urlcheck.php?idCine=2&amp;perfCode=123&amp;eventCode=456" class="horaXXXL">16:05</a>
</td><td bgcolor="#ffffff">
<a href="/golem/pelicula/El-faro-(V.O.S.E.)" class="txtNegXXL m5">El faro (V.O.S.E.)</a>
<a class="horaXXXL" href="/golem/urlcheck.php?idCine=2&perfCode=124&eventCode=457">16:05</a>
</td></tr></table><a class="txtNegXXL" href="/golem/ciclos/uno">Un ciclo</a>
<script><a class="horaXXXL">12:00</a></script>"""


def numax_card(title, slug, label):
    return f"""<article class="at-product-summary-featured-film">
    <a class="product-link" href="https://www.numax.org/cine/ficha/{slug}">
    <h1 class="product-title">{title}</h1><p class="date-hour">{label}</p></a></article>"""


def golem_card(title, poster, code):
    path = "/golem/pelicula/" + title.replace(" ", "-")
    return f"""<td bgcolor="#ffffff">
    <a href="{path}" class="txtNegXXL">{title}</a>
    <a href="{path}"><img src="/golem/carteles/2026/{poster}.jpg"></a>
    <a href="/golem/urlcheck.php?idCine=2&amp;perfCode={code}&amp;eventCode=456" class="horaXXXL">16:05</a>
    </td>"""


N_PAGE = (
    """<title>Cine - NUMAX</title>Concepción Arenal, 9 bajo 15702 Santiago de Compostela
    <time class="day-date" datetime="2027-12-31T12:50:00+01:00">31 Dic</time>
    <dl class="event"><time class="date-hour" datetime="31-12-2027 12:50">12:50</time>
    <h1 class="product-title"><a href="https://www.numax.org/cine/ficha/la-isla">La isla</a></h1>
    <p class="product-lang-version">VOSE</p></dl>"""
    + numax_card("La isla", "la-isla", "hoy 31 a las 12:50")
    + numax_card("La islaLa isla", "la-isla", "sábado 01 a las 14:15 y a las 20:40")
    + numax_card("Ruido (Sesión de escucha)", "ruido", "domingo 02 a las 18:25")
)


def cristal_tab(day, month, label):
    active = " active" if label == "Hoy" else ""
    return f"""<div class="tmb-day-item" data-tag="{day}{month}">
        <div class="tmb-day-content{active}"><span class="tmb-day-name">{label}</span>
        <strong>{day}</strong><span class="tmb-day-month">{month[:3]}</span></div></div>"""


C_PAGE = (
    f"""<title>Cartelera Cristal Cines Lugo</title><link rel="canonical" href="{C_URL}">
    <h1>Cartelera de Cristal Cines – Lugo</h1>"""
    + cristal_tab("31", "Diciembre", "Hoy")
    + cristal_tab("01", "Enero", "Sáb")
    + """<article class="tmb-movie-row 31Diciembre 01Enero" style="display:none">
    <a class="tmb-movie-link" data-movie-id="101" data-movie-title="Dos caminos"
    href="https://www.cristalcines.com/ficha/pelicula/101-dos-caminos">
    <h3 class="tmb-movie-title">Dos caminos</h3></a>
    <div class="tmb-type-row 31Diciembre" data-day="31Diciembre">
    <a class="tmb-showtime-btn" data-showtime="Sin función"><strong>Sin función</strong></a></div>
    <div class="tmb-type-row 01Enero" data-day="01Enero">
    <a class="tmb-showtime-btn" data-showtime="20:55" data-format="vose"
    href="https://www.reservaentradas.com/entrada/lugo/cinescristal/dos-caminos/1/?step=1">
    <span>VOSE</span><strong>20:55</strong></a></div></article>"""
)


KIRO_URL = "https://www.cristalcines.com/ficha/pelicula/2852-kiro-version-galego"
KIRO_POSTER = "https://www.cristalcines.com/assets/uploads/22d4c-kiro-cartel-13612.jpg"
KIRO_TITLE = "Kiro ( Versión Galego)"
ICAA = "https://sede.mcu.gob.es/CatalogoICAA/es-es/Peliculas/Detalle?Pelicula=142624"
KIRO_PAGE = (
    C_PAGE.replace("Dos caminos", KIRO_TITLE)
    .replace('data-movie-id="101"', 'data-movie-id="2852"')
    .replace("101-dos-caminos", "2852-kiro-version-galego")
    .replace("/dos-caminos/", "/kiro/")
    .replace("vose", "normal")
    .replace("VOSE", "CAST")
)


def kiro_details():
    movie = {
        "@type": "Movie",
        "name": KIRO_TITLE,
        "image": KIRO_POSTER,
        "url": KIRO_URL,
        "duration": "PT0M",
    }
    poster = f"""<a class="tmb-poster-link" data-movie-id="2852" data-movie-title="{KIRO_TITLE}"
        href="{KIRO_URL}"><img src="{KIRO_POSTER}"></a>"""
    page = KIRO_PAGE.replace('<a class="tmb-movie-link"', poster + '<a class="tmb-movie-link"')
    return (
        page
        + '<script type="application/ld+json">'
        + json.dumps({"@graph": [movie]}, ensure_ascii=False)
        + "</script>"
    )


def cast_details(*, galego=False, repeated=False):
    root = "https://www.cristalcines.com/"
    name = KIRO_TITLE if galego else "Dos caminos"
    movie_url = KIRO_URL if galego else root + "ficha/pelicula/101-dos-caminos"
    sale = "https://www.reservaentradas.com/entrada/lugo/cinescristal/"
    sale += ("kiro" if galego else "dos-caminos") + "/1/?step=1"
    venue = {
        "@type": "MovieTheater",
        "@id": root + "#movietheater",
        "name": "Cristal Cines",
        "url": root,
        "address": {"addressLocality": "Lugo", "postalCode": "27002", "addressCountry": "ES"},
    }
    movie = {
        "@type": "Movie",
        "@id": root + "#movie-" + movie_url.split("/")[-1],
        "url": movie_url,
        "name": name,
    }
    event = {
        "@type": "ScreeningEvent",
        "name": name,
        "location": {"@id": venue["@id"]},
        "workPresented": {"@id": movie["@id"]},
        "startDate": DAY + "T20:55:00+01:00",
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "eventStatus": "https://schema.org/EventScheduled",
        "offers": {"@type": "Offer", "url": sale},
        "inLanguage": "es-ES",
    }
    graph = [venue, movie, event]
    if repeated:
        graph.append(dict(event, inLanguage="gl-ES"))
    page = KIRO_PAGE if galego else C_PAGE.replace("vose", "normal").replace("VOSE", "CAST")
    return (
        page
        + '<script type="application/ld+json">'
        + json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
        + "</script>"
    )


BABEL = {
    "id": 593,
    "nombre": "Cines Babel",
    "localidad_nombre": "Valencia",
    "direccion": "C/ Vte Sancho Tello, 10",
    "codigo_postal": "46021",
}
B_URL = "https://cinesbabel.com/cartelera/"
B_PAGE = """<title>Cartelera - Cines Babel</title>
<link rel="canonical" href="https://cinesbabel.com/cartelera/">
<meta property="article:modified_time" content="2027-12-30T12:00:00+00:00">
<div class="pelicula-content">
  <div class="pelicula-title"><h2>Cine Club &#8211; El puente</h2>
  <div>Duración: 96 min.</div><div>Idioma: Francés</div><div>Subtítulos: Castellano</div></div>
  <div class="pelicula-aviso">¡Entradas agotadas! 01/01 y 02/01</div>
  <table class="tabla-sesiones">
    <tr><td>Vie 31 Dic</td><td><a href="https://www.reservaentradas.com/sesiones/valencia/cinesbabel/cine-club---el-puente/12/">16:25</a></td></tr>
    <tr><td>Sáb 1 Ene</td><td></td><td><a href="https://www.reservaentradas.com/sesiones/valencia/cinesbabel/cine-club---el-puente/12/">20:25</a></td></tr>
  </table>
  <div class="pelicula-actions"><a href="https://cinesbabel.com/cine-club-el-puente/">Ver ficha</a>
  <a href="https://www.reservaentradas.com/sesiones/valencia/cinesbabel/cine-club---el-puente/12/">Comprar entradas</a></div>
</div>"""


class Daily(unittest.TestCase):
    def setUp(self):
        self.cache = {}
        self.pages = {G_URL: G_PAGE, N_URL: N_PAGE, C_URL: C_PAGE, B_URL: B_PAGE}
        self.read = self.enterContext(patch.object(diarias, "fetch", side_effect=self.pages.__getitem__))
        clock = self.enterContext(patch.object(diarias, "datetime", wraps=datetime))
        clock.now.return_value = datetime(2027, 12, 31, 8)
        self.enterContext(patch.object(registro, "cached", side_effect=self.cached))

    def cached(self, label, seconds, load, *, domain):
        self.assertEqual(seconds, 1800)
        self.assertIn(
            domain,
            (
                "www.golem.es",
                "www.numax.org",
                "www.cristalcines.com",
                "cinesbabel.com",
                "multicinestenerife.com",
            ),
        )
        if label not in self.cache:
            self.cache[label] = load(), 1800000000
        return self.cache[label]

    def test_golem_keeps_both_versions_at_same_time_without_copying_sale(self):
        original = dict(
            cinema_id=GOLEM["id"],
            date=DAY,
            hour="16:05:00",
            title="El faro",
            minutes=96,
            year=2027,
            version="V.O.S.E.",
            film_id=87,
            url="venta-vo",
        )
        rows = recintos.Rows([original])
        self.assertTrue(diarias.reconcile(rows, [GOLEM], DAY, "El faro"))
        self.assertEqual(len(rows), 2)
        vo, plain = sorted(rows, key=lambda x: x["version"], reverse=True)
        self.assertEqual(
            (vo["minutes"], vo["year"], vo["url"], vo["film_id"]), (96, 2027, "venta-vo", 87)
        )
        self.assertFalse(plain["url"] or plain["version"] or plain["minutes"])
        self.assertTrue(all(x["source_url"] == G_URL and x["checked"] for x in rows))
        self.read.assert_called_once_with(G_URL)

    def test_golem_minutes_require_the_exact_edition_and_poster(self):
        prefix = G_PAGE.partition("<table>")[0]
        plain = golem_card("Cartas de Estado", "October/1792585634", 123)
        sub = golem_card("Cartas de Estado (V.O.S.E.)", "October/1792585698", 124)
        other = golem_card("Lejos de los árboles", "November/1795608436", 125)
        self.pages[G_URL] = prefix + "<table><tr>" + plain + sub + other + "</tr></table>"
        rows = recintos.Rows()
        self.assertTrue(diarias.reconcile(rows, [GOLEM], DAY, ""))
        self.assertEqual(
            {(r["title"], r["version"], r["minutes"]) for r in rows},
            {
                ("Cartas de Estado", "", 128),
                ("Cartas de Estado", "VOSE", 128),
                ("Lejos de los árboles", "", 99),
            },
        )
        self.assertEqual(len({r["duration_source"] for r in rows}), 3)
        self.read.assert_called_once_with(G_URL)
        for before, after in (
            ("1792585698", "1792585634"),
            ("Cartas-de-Estado-(", "cartas-de-estado-("),
            ("Cartas de Estado (", "CARTAS DE ESTADO ("),
        ):
            page = self.pages[G_URL].replace(before, after)
            items = diarias.parse_schedule(GOLEM["id"], page, date.fromisoformat(DAY))
            self.assertEqual([x["minutes"] for x in items if x["version"]], [0])
            self.assertEqual([x["minutes"] for x in items if not x["version"]], [128, 99])

    def test_numax_minutes_match_the_film_link_title_and_director(self):
        card = numax_card("Kiro", "kiro", "sábado 01 a las 17:20")
        author = '<p class="product-author">María Yáñez Anllo</p>'
        page = N_PAGE[: N_PAGE.index("<article ")] + numax_card(
            "La isla", "la-isla", "hoy 31 a las 12:50"
        )
        self.pages[N_URL] = page + card.replace("</h1>", "</h1>" + author)
        rows = recintos.Rows()
        self.assertTrue(diarias.reconcile(rows, [NUMAX], DAY, ""))
        self.assertEqual([(r["minutes"], r["version"], r["url"]) for r in rows], [(92, "", "")])
        self.assertEqual(rows[0]["duration_source"], "https://www.numax.org/cine/ficha/kiro")
        self.read.assert_called_once_with(N_URL)
        twice = diarias.parse_schedule(
            NUMAX["id"], self.pages[N_URL].replace(">Kiro<", ">KiroKiro<"), TODAY
        )
        self.assertEqual([(x["title"], x["minutes"]) for x in twice if x["date"] == DAY], [("Kiro", 92)])
        for before, after in (
            (author, ""),
            (author, author * 2),
            ("María Yáñez Anllo", "Otra persona"),
            ("/ficha/kiro", "/ficha/kiro-2"),
            (">Kiro<", ">Otra cinta<"),
        ):
            items = diarias.parse_schedule(NUMAX["id"], self.pages[N_URL].replace(before, after), TODAY)
            self.assertFalse(any(x["minutes"] for x in items))

    def test_numax_after_last_session_points_to_next_listing_without_shifting_dates(self):
        page = N_PAGE.replace("hoy 31", "viernes 31")
        items = diarias.parse_schedule(NUMAX["id"], page, date(2027, 12, 30))
        self.assertEqual(
            [(x["date"], x["version"]) for x in items],
            [("2027-12-31", "VOSE"), ("2028-01-01", ""), ("2028-01-01", "")],
        )
        for bad in (
            N_PAGE,
            page.replace("2027-12-31T", "2027-12-30T"),
            page.replace("viernes 31", "martes 31"),
        ):
            with self.assertRaises(SchemaError):
                diarias.parse_schedule(NUMAX["id"], bad, date(2027, 12, 30))

    def test_numax_year_and_multiple_hours_use_one_page(self):
        rows = recintos.Rows()
        self.assertTrue(diarias.reconcile(rows, [NUMAX], DAY, "la isla"))
        self.assertEqual([(x["hour"], x["version"]) for x in rows], [("14:15:00", ""), ("20:40:00", "")])
        self.assertEqual({x["title"] for x in rows}, {"La isla"})
        today = recintos.Rows()
        self.assertTrue(diarias.reconcile(today, [NUMAX], TODAY.isoformat(), ""))
        self.assertEqual(today[0]["version"], "VOSE")
        self.assertEqual(today[0]["film_id"], rows[0]["film_id"])
        self.assertEqual(
            today[0]["film_id"], listing("numax", "la-isla", "La isla", TODAY, "12:50")["film_id"]
        )
        self.assertFalse(diarias.reconcile(recintos.Rows(), [NUMAX], "2028-01-02", ""))
        self.read.assert_called_once_with(N_URL)

    def test_cristal_omits_placeholders_and_does_not_infer_ticket_or_language(self):
        rows = recintos.Rows()
        self.assertTrue(diarias.reconcile(rows, [CRISTAL], DAY, ""))
        self.assertEqual(
            [(x["date"], x["hour"], x["version"], x["url"]) for x in rows],
            [(DAY, "20:55:00", "VOSE", "")],
        )
        missing = recintos.Rows()
        self.assertFalse(diarias.reconcile(missing, [CRISTAL], TODAY.isoformat(), ""))
        self.assertFalse(missing)
        self.assertIn("Sin horarios confirmados", missing.notices[0])
        self.read.assert_called_once_with(C_URL)

    def test_cristal_coinciden_idioma_y_boton_sin_inferir_doblaje(self):
        self.pages[C_URL] = cast_details()
        rows = recintos.Rows(
            [
                dict(
                    cinema_id=689,
                    date=DAY,
                    hour="20:55:00",
                    title="Dos caminos",
                    film_id=108,
                    minutes=96,
                    version="",
                    url="venta-original",
                )
            ]
        )
        self.assertTrue(diarias.reconcile(rows, [CRISTAL], DAY, ""))
        self.assertEqual(
            [(r["version"], r["url"]) for r in rows], [("Castellano (CAST)", "venta-original")]
        )
        self.assertFalse(has_tags(rows[0]["version"], check_format("doblada")))
        self.assertFalse(rows.notices)
        self.read.assert_called_once_with(C_URL)

    def test_cristal_idioma_requiere_un_unico_evento_del_mismo_pase(self):
        page = cast_details()
        for html in [
            page.split("<script")[0],
            cast_details(repeated=True),
            *(
                page.replace(old, new)
                for old, new in [
                    ("es-ES", "en-ES"),
                    ("es-ES", "gl-ES"),
                    ("inLanguage", "idioma"),
                    ("T20:55:00", "T20:56:00"),
                    ("2028-01-01", "2027-01-01"),
                    ("+01:00", "+02:00"),
                    ("EventScheduled", "EventCancelled"),
                    ("OfflineEvent", "OnlineEvent"),
                    ('"postalCode": "27002"', '"postalCode": "27003"'),
                    (
                        '"location": {"@id": "https://www.cristalcines.com/#movietheater"',
                        '"location": {"@id": "otra"',
                    ),
                    ("#movie-101-", "#movie-999-"),
                    ('"name": "Dos caminos"', '"name": "Otras"'),
                    ('/1/?step=1"}', '/9/?step=1"}'),
                    ('"@type": "Offer"', '"@type": "Otro"'),
                    ('"@graph"', '"otro"'),
                    ('"@context":', ""),
                ]
            ),
        ]:
            with self.subTest(data=html[-300:]):
                (item,) = diarias.parse_schedule(CRISTAL["id"], html, TODAY)
                self.assertEqual((item["date"], item["hour"], item["version"]), (DAY, "20:55:00", ""))

    def test_cristal_titulo_en_gallego_contradice_incluso_evento_y_boton_en_castellano(self):
        self.pages[C_URL] = cast_details(galego=True)
        rows = recintos.Rows()
        self.assertTrue(diarias.reconcile(rows, [CRISTAL], DAY, ""))
        self.assertEqual([(r["title"], r["version"]) for r in rows], [("Kiro", "")])
        self.assertRegex(rows.notices[0], r"Kiro.*gallego.*CAST")
        alternate = (
            self.pages[C_URL]
            .replace("Versión Galego", "Versión en gallego")
            .replace("version-galego", "version-en-gallego")
        )
        (row,) = diarias.parse_schedule(CRISTAL["id"], alternate, TODAY)
        self.assertEqual((row["title"], row["version"]), ("Kiro", ""))

    def test_cristal_conflicting_language_does_not_copy_numax_duration(self):
        self.pages[C_URL] = KIRO_PAGE
        rows = recintos.Rows()
        self.assertTrue(diarias.reconcile(rows, [CRISTAL], DAY, "Kiro"))
        self.assertEqual((rows[0]["title"], rows[0]["version"], rows[0]["minutes"]), ("Kiro", "", 0))
        self.assertIn("gallego", rows.notices[0])

    def test_cristal_icaa_needs_the_exact_listing_title_and_poster(self):
        self.pages[C_URL] = kiro_details()
        rows = recintos.Rows()
        self.assertTrue(diarias.reconcile(rows, [CRISTAL], DAY, "Kiro"))
        (item,) = rows
        self.assertEqual((item["minutes"], item["duration_source"], item["version"]), (92, ICAA, ""))
        self.assertIn("gallego", rows.notices[0])
        self.read.assert_called_once_with(C_URL)
        for before, after in (
            ("2852", "9852"),
            (KIRO_TITLE, "KIRO ( Versión Galego)"),
            ("22d4c-kiro", "otro-cartel-kiro"),
            ("PT0M", "PT3000M"),
            ('"@graph"', '"otro"'),
        ):
            with self.subTest(field=before):
                (other,) = diarias.parse_schedule(
                    CRISTAL["id"], self.pages[C_URL].replace(before, after), TODAY
                )
                self.assertEqual(other["minutes"], 0)
                self.assertNotIn("duration_source", other)

    def test_cristal_original_minutes_have_priority_over_icaa(self):
        page = kiro_details()
        (item,) = diarias.parse_schedule(CRISTAL["id"], page.replace("PT0M", "PT96M"), TODAY)
        self.assertEqual((item["minutes"], item["duration_source"]), (96, C_URL))
        self.pages[C_URL] = page
        rows = recintos.Rows(
            [
                dict(
                    cinema_id=CRISTAL["id"],
                    date=DAY,
                    hour="20:55:00",
                    title="Kiro",
                    film_id=19,
                    minutes=94,
                    version="",
                    url="",
                )
            ]
        )
        self.assertTrue(diarias.reconcile(rows, [CRISTAL], DAY, "Kiro"))
        self.assertEqual([r["minutes"] for r in rows], [94])
        self.assertNotIn("duration_source", rows[0])

    def test_babel_family_cycle_matches_full_title_only_on_verified_page(self):
        slug = "cine-familiar-momonsters-pelicula-de-navidad"
        self.pages[B_URL] = (
            B_PAGE.replace(
                "Cine Club &#8211; El puente", "Cine familiar &#8211; Momonsters. Película de navidad."
            )
            .replace("cine-club-el-puente", slug)
            .replace("cine-club---el-puente", slug)
            .replace("96 min.", "72 min.")
            .replace("Francés", "Castellano (doblada)")
        )
        rows = recintos.Rows(
            [
                dict(
                    cinema_id=BABEL["id"],
                    film_id=42,
                    date=DAY,
                    hour="20:25:00",
                    title="Momonsters. La película de Navidad",
                    minutes=72,
                    version="",
                    url="",
                )
            ]
        )
        self.assertTrue(diarias.reconcile(rows, [BABEL], DAY, ""))
        self.assertEqual([(r["film_id"], r["version"]) for r in rows], [(42, "Doblada")])
        other = diarias.parse_schedule(
            BABEL["id"], self.pages[B_URL].replace("72 min.", "82 min."), TODAY
        )
        self.assertEqual(other[0]["title"], "Momonsters. Película de navidad.")

    def test_babel_cycle_rollover_and_sold_out_notice(self):
        rows = recintos.Rows(
            [
                dict(
                    cinema_id=BABEL["id"],
                    film_id=42,
                    date=DAY,
                    hour="20:25:00",
                    title="El puente",
                    minutes=91,
                    version="VOSE",
                    url="venta",
                )
            ]
        )
        self.assertTrue(diarias.reconcile(rows, [BABEL], DAY, "El puente"))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["minutes"], rows[0]["version"], rows[0]["url"]), (96, "VOSE", ""))
        self.assertTrue(any("agotadas" in n for n in rows.notices))
        self.assertTrue(any("duraciones" in n for n in rows.notices))
        self.assertFalse(diarias.reconcile(recintos.Rows(), [BABEL], "2028-01-02", ""))
        today = recintos.Rows()
        self.assertTrue(diarias.reconcile(today, [BABEL], TODAY.isoformat(), ""))
        self.assertFalse(today.notices)
        self.assertEqual(today[0]["version"], "Francés · Subtítulos en Castellano")
        self.assertEqual(today[0]["source_url"], B_URL)
        self.read.assert_called_once_with(B_URL)

    def test_babel_does_not_read_promotional_or_cancelled_times(self):
        self.pages[B_URL] = B_PAGE.replace("Entradas agotadas", "Sesiones canceladas")
        rows = recintos.Rows()
        self.assertFalse(diarias.reconcile(rows, [BABEL], DAY, ""))
        self.assertFalse(rows)
        self.assertIn("contrastar", rows.notices[0])

    def test_rejects_mixed_dates_links_or_sites(self):
        for venue, page, before, after in (
            (GOLEM, G_PAGE, "idCine=2", "idCine=3"),
            (GOLEM, G_PAGE, "perfCode=124", "perfCode=123"),
            (GOLEM, G_PAGE, "pelicula/El-faro", "pelicula/Otra"),
            (GOLEM, G_PAGE, "01/01/2028", "01/01/2029"),
            (GOLEM, G_PAGE, "Sábado", "Domingo"),
            (GOLEM, G_PAGE, "16:05", "27:05"),
            (NUMAX, N_PAGE, "sábado 01", "martes 01"),
            (NUMAX, N_PAGE, "31-12-2027", "01-01-2028"),
            (NUMAX, N_PAGE, "15702", "15703"),
            (NUMAX, N_PAGE, "T12:50:00", "T12:40:00"),
            (NUMAX, N_PAGE, "/cine/ficha/", "/otra/"),
            (NUMAX, N_PAGE, "+01:00", "+02:00"),
            (CRISTAL, C_PAGE, "01Enero", "02Enero"),
            (CRISTAL, C_PAGE, "/lugo/", "/otra/"),
            (CRISTAL, C_PAGE, "dos-caminos/1/", "otra/1/"),
            (CRISTAL, C_PAGE, "101-dos", "101-otras"),
            (CRISTAL, C_PAGE, 'data-showtime="20:55"', 'data-showtime="19:55"'),
            (CRISTAL, C_PAGE, "101-dos", "104-dos"),
            (BABEL, B_PAGE, "/valencia/", "/otro/"),
            (BABEL, B_PAGE, "2027-12-30", "2026-12-30"),
            (BABEL, B_PAGE, "Sáb 1 Ene", "Vie 1 Ene"),
            (BABEL, B_PAGE, "cine-club-el-puente", "otra-ficha"),
            (BABEL, B_PAGE, "20:25", "20:65"),
        ):
            with self.subTest(field=before), self.assertRaises(SchemaError):
                diarias.parse_schedule(
                    venue["id"],
                    page.replace(before, after),
                    date.fromisoformat(DAY) if venue is GOLEM else TODAY,
                )

    def test_tenerife_week_and_cycle_do_not_move_tickets_or_copy_minutes(self):
        self.pages[T_URL] = tenerife_page()
        old = dict(
            cinema_id=TENERIFE["id"],
            date=DAY,
            hour="21:15:00",
            title="Faro y Piedra",
            minutes=108,
            version="",
            film_id=42,
            url="venta",
            room=3,
        )
        other = dict(old, cinema_id=123, hour="19:00:00")
        rows = recintos.Rows([old, other])
        self.assertTrue(diarias.reconcile(rows, [TENERIFE], DAY, ""))
        self.assertEqual(diarias.datetime.now.call_args.args[0].key, "Atlantic/Canary")
        self.assertIn(other, rows)
        self.assertEqual(len(rows), 4)
        cycle, ordinary, late = sorted(
            (x for x in rows if x["cinema_id"] == TENERIFE["id"]), key=lambda x: x["hour"]
        )
        self.assertEqual(
            (cycle["hour"], cycle["version"], cycle["cycle"], cycle["url"]),
            ("19:00:00", "VOSE", "Charlas de Cine", ""),
        )
        self.assertNotEqual(cycle["film_id"], 42)
        self.assertIn("coloquio", cycle["after_note"])
        self.assertEqual(
            (ordinary["film_id"], ordinary["minutes"], ordinary["room"], ordinary["url"]),
            (42, 108, 3, "venta"),
        )
        self.assertEqual(ordinary["durations"], {"CarteleraCines.es": 108, "Cine": 95})
        self.assertEqual(ordinary["cinema_minutes_source"], T_URL)
        self.assertNotIn("duration_source", ordinary)
        self.assertEqual((late["minutes"], late["version"], late["url"]), (95, "Castellano", ""))
        self.assertEqual(old["version"], "")
        self.assertNotIn("venta.example", str(rows))
        today = recintos.Rows()
        self.assertTrue(diarias.reconcile(today, [TENERIFE], TODAY.isoformat(), ""))
        self.assertEqual([(x["hour"], x["duration_source"]) for x in today], [("16:45:00", T_URL)])
        self.assertFalse(diarias.reconcile(recintos.Rows(), [TENERIFE], "2028-01-03", ""))
        self.read.assert_called_once_with(T_URL)

    def test_tenerife_simultaneous_versions_do_not_inherit_ambiguous_sale_or_sequel(self):
        self.pages[T_URL] = tenerife_page().replace("19:00", "21:15")
        ambiguous = dict(
            cinema_id=TENERIFE["id"],
            date=DAY,
            hour="21:15:00",
            title="Faro y Piedra",
            version="",
            minutes=80,
            film_id=42,
            url="venta-sin-version",
        )
        sequel = dict(ambiguous, film_id=43, title="Faro y Piedra: El regreso", url="venta-secuela")
        rows = recintos.Rows([ambiguous, sequel])
        self.assertTrue(diarias.reconcile(rows, [TENERIFE], DAY, ""))
        matched = [x for x in rows if x.get("source_url") == T_URL]
        self.assertIn(sequel, rows)
        self.assertEqual(len(rows), 4)
        self.assertEqual(
            sorted((x["hour"], x["version"]) for x in matched),
            [("21:15:00", "Castellano"), ("21:15:00", "VOSE"), ("22:30:00", "Castellano")],
        )
        self.assertTrue(all(not x["url"] and x["minutes"] == 95 for x in matched))
        self.assertTrue(any("varios pases" in n for n in rows.notices))

    def test_tenerife_canary_clock_includes_local_two_and_rejects_gap_or_fold(self):
        for day in (date(2028, 3, 26), date(2028, 10, 29)):
            page = tenerife_page(day)
            with self.assertRaises(SchemaError):
                diarias.parse_schedule(TENERIFE["id"], page.replace("16:45", "01:30"), day)
            rows = diarias.parse_schedule(TENERIFE["id"], page.replace("16:45", "02:30"), day)
            self.assertIn("02:30:00", [x["hour"] for x in rows])

    def test_tenerife_unknown_metadata_and_explicit_languages(self):
        page = (
            tenerife_page()
            .replace("Castellano", "Catalán (sin subtítulos)")
            .replace("01 horas 35 minutos", "01 horas 66 minutos")
        )
        rows = diarias.parse_schedule(TENERIFE["id"], page, TODAY)
        self.assertEqual({x["version"] for x in rows}, {"VOSE", "Catalán (sin subtítulos)"})
        self.assertTrue(all(not x["minutes"] for x in rows))
        rows = diarias.parse_schedule(
            TENERIFE["id"], tenerife_page().replace("Castellano", "Sin confirmar"), TODAY
        )
        self.assertEqual({x["version"] for x in rows}, {"VOSE", ""})

    def test_tenerife_refuses_mixed_films_days_or_broken_tables_without_erasing_provider(self):
        page = tenerife_page()
        for before, after in (
            ("Alcampo La Laguna", "Otro cine"),
            ("cartelera-tenerife-2", "otra-pagina"),
            ('alt="Charlas', 'alt="Otra'),
            ("/pelicula/ciclo-faro", "/pelicula/otra"),
            ('class="date">01/01/2028', 'class="date">02/01/2028'),
            ("viernes", "domingo"),
            ("21:15", "24:00"),
            ('class="amy-movie-intro-times"', 'hidden class="amy-movie-intro-times"'),
            (
                'class="amy-movie-custom-field-content"></div>',
                'class="amy-movie-custom-field-content">Castellano</div>',
            ),
        ):
            with self.subTest(field=before), self.assertRaises(SchemaError):
                diarias.parse_schedule(TENERIFE["id"], page.replace(before, after, 1), TODAY)
        self.pages[T_URL] = tenerife_page(TODAY - timedelta(days=1))
        provider = dict(
            cinema_id=TENERIFE["id"], date=DAY, title="Otro título", hour="19:00:00", url="venta"
        )
        rows = recintos.Rows([provider])
        self.assertFalse(diarias.reconcile(rows, [TENERIFE], DAY, ""))
        self.assertEqual(rows, [provider])
        self.assertIn("contrastar", rows.notices[0])

    def test_identity_failures_skip_fetch(self):
        for venue in (GOLEM, NUMAX, CRISTAL, BABEL, TENERIFE):
            for field in ("nombre", "codigo_postal", "direccion", "localidad_nombre", "recinto_id"):
                other = {**venue, field: "otra"}
                self.assertFalse(diarias.reconcile(recintos.Rows(), [other], DAY, ""))
            self.assertFalse(diarias.reconcile(recintos.Rows(), [venue, venue], DAY, ""))
        for other in (
            dict(TENERIFE, zona="Europe/Madrid"),
            {k: v for k, v in TENERIFE.items() if k != "recinto_id"},
        ):
            self.assertFalse(diarias.reconcile(recintos.Rows(), [other], DAY, ""))
        self.read.assert_not_called()

    def test_partial_failures_and_unmatched_rows_are_retained(self):
        self.pages[G_URL] = "<html>Portada</html>"
        row = dict(cinema_id=NUMAX["id"], date=DAY, title="Otra cinta", hour="16:00:00", url="venta")
        rows = recintos.Rows([dict(row)])
        self.assertTrue(diarias.reconcile(rows, [GOLEM, NUMAX], DAY, ""))
        self.assertIn(row, rows)
        self.assertEqual(len(rows), 3)
        self.assertTrue(any("Golem" in n for n in rows.notices))
        self.assertTrue(any("sin confirmar" in n for n in rows.notices))
        self.read.side_effect = registro.Unavailable()
        self.assertFalse(diarias.reconcile(rows, [CRISTAL], DAY, ""))
        self.assertEqual(len(rows), 3)
        self.assertIn("Cristal", rows.notices[-1])

    def test_title_filter_does_not_restrict_cache(self):
        rows = recintos.Rows()
        diarias.reconcile(rows, [GOLEM], DAY, "Otro título")
        self.assertFalse(rows)
        diarias.reconcile(rows, [GOLEM], DAY, "")
        self.assertEqual(len(rows), 2)
        self.assertEqual(len({x["film_id"] for x in rows}), 1)
        self.read.assert_called_once_with(G_URL)
