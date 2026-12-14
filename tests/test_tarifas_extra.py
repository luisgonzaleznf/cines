"""Datos sintéticos. Ninguna prueba consulta la red."""

import unittest

from cines.tarifas_extra import parse, source

CASES = [
    (
        4593,
        "Neocine Premium Myrtea",
        "Murcia",
        """<title>NEOCINE</title> NEOCINE PREMIUM MYRTEA MURCIA
        <h3>PRECIOS:</h3><p>Lunes, Martes, Jueves y Viernes: 8,25 &euro;</p>
        <p>Lunes, Martes, Jueves y Viernes (no festivos) con Carnet Joven: 2 €</p>
        Descuento diario La Verdad: 1 €
        Miércoles día del espectador (no festivo): 4,75 €
        Jueves (no festivos) con tarjeta de fidelización especial: 2 €
        Sábados, Domingos y festivos: 9,30 € PRECIOS 3D (Gafa incluida): 12 €""",
        [8.25, 8.25, 4.75, 8.25, 8.25, 9.3, 9.3],
        9.3,
        "no festivo)",
    ),
    (
        17097802,
        "Golem Yamaguchi",
        "Pamplona",
        """<title>Cartelera golem yamaguchi</title>
        <strong>Entrada </strong>: 9,10 &#8364;<br>
        Lunes y m&iacute;ercoles • Día del espectador (excepto festivo): 6,20 €
        Carnet Joven: 1 € Plaza Yamaguchi, 9 31008 Pamplona""",
        [6.2, 9.1, 6.2, 9.1, 9.1, 9.1, 9.1],
        None,
        "excepto festivo",
    ),
    (
        706,
        "Cines Axion Cordoba",
        "Córdoba",
        """<title>Córdoba | Cines Axion</title>
        PROMOCIONES <div>Tarifas</div> Tarifa ordinaria en taquilla o web 8€
        Tarifa reducida en taquilla o web: estudiantes 3€
        Matinales sábado y domingo: 4,25€ web - 5,75€ taquilla
        Miércoles día del espectador: 5€ (Excepto festivos)
        Suplemento alquiler de gafas 3D: 1,20€ #titulo-2#""",
        [8, 8, 5, 8, 8, 8, 8],
        None,
        "Excepto festivos",
    ),
    (
        16746220,
        "NUMAX",
        "Santiago de Compostela",
        """<title>Información general - NUMAX</title>
        <h1>Precio del cine</h1> Personas abonadas: 1€ Cualquier día de la semana a cualquier hora.
        Entrada reducida de lunes a jueves: 3€ Hasta las 17h para todas las personas. A cualquier hora para: menores.
        Viernes a domingo, festivos o vísperas de festivos antes de las 17h: 4,6€ Para todas las personas.
        Entrada reducida de viernes a domingo, festivos y vísperas de festivos después de las 17h: 2€ Para personas acreditadas.
        Entrada general de lunes a jueves: 7€ Después de las 17h.
        Entrada general de fin de semana: 8.6€ De viernes a domingo, festivos y vísperas de festivos.
        NUMAX, S. Coop. Galega 15702 Santiago de Compostela""",
        [7, 7, 7, 7, 8.6, 8.6, 8.6],
        8.6,
        "Hasta las 17h",
    ),
    (
        689,
        "Cines Cristal",
        "Lugo",
        """<title>Cristal Cines Lugo</title>
        Tabla de precios <h5>Entrada Normal</h5> 9,20€
        Entrada Reducida *Estudiantes 2€ Tarjeta Cristal Gold Fidelity *Socios 1€
        Día del espectador Miércoles no festivos 6,40€
        <!-- Cine Sénior 1€ --> → Comprar entradas""",
        [9.2, 9.2, 6.4, 9.2, 9.2, 9.2, 9.2],
        None,
        "Miércoles no festivos",
    ),
    (
        16940461,
        "Cines 7 Infantes",
        "Logroño",
        """<title>Precios</title><title>Precios - Cines 7infantes</title>
        Cines 7 Infantes. Entrada Estándar 9,75€ Tarifa General
        Acceso a cualquier sesión de lunes a domingo (excepto promociones especiales).
        Popular Reducida 1€ Descuento aplicado con carné. Día Especial
        6,15€ Tarifa Única Válido para los siguientes días (no festivos):
        Martes Miércoles Club 7 Infantes También disponible los Jueves para socios.
        Contacto Síguenos Logroño""",
        [9.75, 6.15, 6.15, 9.75, 9.75, 9.75, 9.75],
        None,
        "Jueves para socios",
    ),
]


class ExtraTest(unittest.TestCase):
    def test_identity(self):
        for cid, name, city, *_ in CASES:
            c = dict(id=cid, nombre=name, localidad_nombre=city)
            self.assertTrue(source(c).startswith("https://"))
            for changes in (
                {"id": -1},
                {"id": str(cid)},
                {"nombre": "Otro"},
                {"localidad_nombre": "Otra"},
            ):
                self.assertEqual(source(c | changes), "")
        self.assertEqual(source({}), "")

    def test_calendar(self):
        for cid, name, city, html, week, holiday, _ in CASES:
            url = source(dict(id=cid, nombre=name, localidad_nombre=city))
            for d, price in enumerate(week, 14):
                with self.subTest(cinema=name, day=d):
                    r = parse(url, html, f"2026-12-{d}")
                    self.assertEqual(r["euros_no_festivo"], price)
                    self.assertEqual(r.get("euros_festivo"), holiday)
                    if holiday is None:
                        self.assertNotIn("euros_festivo", r)
                    if cid == 706:
                        self.assertEqual(r["suplemento_gafas_3d_euros"], 1.2)
                        self.assertIn("5,75 € en taquilla y 4,25 € en web", r["condiciones"])
                    if cid == 16746220:
                        self.assertIn("después de las 17 h", r["condiciones"])
                        self.assertIn("4,60 €", r["condiciones"])

    def test_refuse_unverified_terms(self):
        for cid, name, city, html, _, _, condition in CASES:
            url = source(dict(id=cid, nombre=name, localidad_nombre=city))
            for bad in (
                html.replace(condition, "solo socios"),
                html + html,
                "<script>" + html + "</script>",
                html.replace("<title>", "<title>Otro "),
                html.replace("€", "USD"),
                "",
            ):
                with self.subTest(cinema=name, case=bad[:45]), self.assertRaises(ValueError):
                    parse(url, bad, "2026-12-15")
            with self.assertRaises(ValueError):
                parse(url + "?otro", html, "2026-12-15")
            with self.assertRaises(ValueError):
                parse(url, html, "2026-02-31")
