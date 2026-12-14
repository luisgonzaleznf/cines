// Ejemplos ficticios y sin red.
import { test } from "node:test";
import assert from "node:assert/strict";
import { extraUrls, source, parse } from "./tarifas_extra.mjs";

const cases = [
  [
    { id: 4593, nombre: "Neocine Premium Myrtea", localidad_nombre: "Murcia" },
    `<title>NEOCINE</title> NEOCINE PREMIUM MYRTEA MURCIA
        <h3>PRECIOS:</h3><p>Lunes, Martes, Jueves y Viernes: 8,25 &euro;</p>
        <p>Lunes, Martes, Jueves y Viernes (no festivos) con Carnet Joven: 2 €</p>
        Descuento diario La Verdad: 1 €
        Miércoles día del espectador (no festivo): 4,75 €
        Jueves (no festivos) con tarjeta de fidelización especial: 2 €
        Sábados, Domingos y festivos: 9,30 € PRECIOS 3D (Gafa incluida): 12 €`,
    [8.25, 8.25, 4.75, 8.25, 8.25, 9.3, 9.3],
    9.3,
    "no festivo)",
  ],
  [
    { id: 17097802, nombre: "Golem Yamaguchi", localidad_nombre: "Pamplona" },
    `<title>Cartelera golem yamaguchi</title>
        <strong>Entrada </strong>: 9,10 &#8364;<br>
        Lunes y m&iacute;ercoles • Día del espectador (excepto festivo): 6,20 €
        Carnet Joven: 1 € Plaza Yamaguchi, 9 31008 Pamplona`,
    [6.2, 9.1, 6.2, 9.1, 9.1, 9.1, 9.1],
    null,
    "excepto festivo",
  ],
  [
    { id: 706, nombre: "Cines Axion Cordoba", localidad_nombre: "Córdoba" },
    `<title>Córdoba | Cines Axion</title>
        PROMOCIONES <div>Tarifas</div> Tarifa ordinaria en taquilla o web 8€
        Tarifa reducida en taquilla o web: estudiantes 3€
        Matinales sábado y domingo: 4,25€ web - 5,75€ taquilla
        Miércoles día del espectador: 5€ (Excepto festivos)
        Suplemento alquiler de gafas 3D: 1,20€ #titulo-2#`,
    [8, 8, 5, 8, 8, 8, 8],
    null,
    "Excepto festivos",
  ],
  [
    { id: 16746220, nombre: "NUMAX", localidad_nombre: "Santiago de Compostela" },
    `<title>Información general - NUMAX</title>
        <h1>Precio del cine</h1> Personas abonadas: 1€ Cualquier día de la semana a cualquier hora.
        Entrada reducida de lunes a jueves: 3€ Hasta las 17h para todas las personas. A cualquier hora para: menores.
        Viernes a domingo, festivos o vísperas de festivos antes de las 17h: 4,6€ Para todas las personas.
        Entrada reducida de viernes a domingo, festivos y vísperas de festivos después de las 17h: 2€ Para personas acreditadas.
        Entrada general de lunes a jueves: 7€ Después de las 17h.
        Entrada general de fin de semana: 8.6€ De viernes a domingo, festivos y vísperas de festivos.
        NUMAX, S. Coop. Galega 15702 Santiago de Compostela`,
    [7, 7, 7, 7, 8.6, 8.6, 8.6],
    8.6,
    "Hasta las 17h",
  ],
  [
    { id: 689, nombre: "Cines Cristal", localidad_nombre: "Lugo" },
    `<title>Cristal Cines Lugo</title>
        Tabla de precios <h5>Entrada Normal</h5> 9,20€
        Entrada Reducida *Estudiantes 2€ Tarjeta Cristal Gold Fidelity *Socios 1€
        Día del espectador Miércoles no festivos 6,40€
        <!-- Cine Sénior 1€ --> → Comprar entradas`,
    [9.2, 9.2, 6.4, 9.2, 9.2, 9.2, 9.2],
    null,
    "Miércoles no festivos",
  ],
  [
    { id: 16940461, nombre: "Cines 7 Infantes", localidad_nombre: "Logroño" },
    `<title>Precios</title><title>Precios - Cines 7infantes</title>
        Cines 7 Infantes. Entrada Estándar 9,75€ Tarifa General
        Acceso a cualquier sesión de lunes a domingo (excepto promociones especiales).
        Popular Reducida 1€ Descuento aplicado con carné. Día Especial
        6,15€ Tarifa Única Válido para los siguientes días (no festivos):
        Martes Miércoles Club 7 Infantes También disponible los Jueves para socios.
        Contacto Síguenos Logroño`,
    [9.75, 6.15, 6.15, 9.75, 9.75, 9.75, 9.75],
    null,
    "Jueves para socios",
  ],
];
test("Las fuentes dependen del identificador, nombre y localidad", () => {
  assert.equal(new Set(extraUrls).size, 6);
  assert.equal(source({}), "");
  for (const [cinema] of cases) {
    assert.ok(extraUrls.includes(source(cinema)));
    for (const changes of [
      { id: -1 },
      { id: String(cinema.id) },
      { nombre: "Otro" },
      { localidad_nombre: "Otra" },
    ]) {
      assert.equal(source({ ...cinema, ...changes }), "");
    }
  }
});

for (const [cinema, html, week, holiday, condition] of cases) {
  const url = source(cinema);
  test(cinema.nombre + " · semana de adulto, descuentos y excepciones", () => {
    for (const [i, price] of week.entries()) {
      const row = parse(url, html, "2026-12-" + (i + 14));
      assert.equal(row.euros_no_festivo, price);
      if (holiday === null) assert.equal("euros_festivo" in row, false);
      else assert.equal(row.euros_festivo, holiday);
      if (cinema.id === 706) {
        assert.equal(row.suplemento_gafas_3d_euros, 1.2);
        assert.ok(row.condiciones.includes("5,75 € en taquilla y 4,25 € en web"));
      }
      if (cinema.id === 16746220) {
        assert.ok(row.condiciones.includes("después de las 17 h"));
        assert.ok(row.condiciones.includes("4,60 €"));
      }
    }
  });
  test(cinema.nombre + " · se omiten fuentes sin validar", () => {
    for (const bad of [
      html.replace(condition, "solo socios"),
      html + html,
      "<script>" + html + "</script>",
      html.replace("<title>", "<title>Otro "),
      html.replaceAll("€", "USD"),
      "",
    ]) {
      assert.throws(() => parse(url, bad, "2026-12-15"));
    }
    assert.throws(() => parse(url + "?otro", html, "2026-12-15"));
    assert.throws(() => parse(url, html, "2026-02-31"));
  });
}
