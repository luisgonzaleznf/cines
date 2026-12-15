// Pruebas de contrato sin red. Las obras, tarifas, direcciones y enlaces son ficticios.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import worker, { consult } from "./worker.mjs";
import { data, Invalid, validate, tools, sessions } from "./consulta.mjs";
import { parseMovie, releases, ticket } from "./catalogo.mjs";
import { parseShows, normalize, directory } from "./fuentes.mjs";
import { parseRooms, parsePrice, parseFacility, prices } from "./salas.mjs";
import { parseBroadway, mergeSchedule } from "./broadway.mjs";

const now = Date.parse("2026-12-14T09:00:00Z");
const query = (name, patch = {}) =>
  validate(name, { ciudad: "Madrid", fecha: "mañana", ...patch }, false, now);
const sample = [
  { id: 70001, nombre: "Mar", localidad_nombre: "Madrid", distancia_km: 2, recinto_id: "cc-70001" },
  { id: 70002, nombre: "Sol", localidad_nombre: "Madrid", distancia_km: 1, recinto_id: "cc-70002" },
];
const base = { id: 70001, title: "Faro", film: 812, minutes: 120, version: "V.O.S.E.", hour: "17:30" };
const options = [base, { ...base, id: 70002, version: "", hour: "18:05", minutes: 60 }];
const choose = (patch = {}, name = "plan_movie") => sessions(query(name, patch), options, sample, []);
const ticketURL = "https://www.carteleracines.es/tickets/click/demo-1/";
const json = async (response) => (await response).json();
const quota = () => ({ limit: async () => ({ success: true }) });
const env = { LECTURAS: quota(), CONSULTAS: quota() };
const send = (path, bindings = env) =>
  worker.fetch(new Request("https://cines.invalid" + path), bindings, {});
const fixture = readFileSync(new URL("../src/cines/tools.json", import.meta.url), "utf8");

test("Las nueve operaciones y sus filtros proceden del contrato local salvo la lista privada", async () => {
  const local = JSON.parse(fixture).tools.filter((t) => !["create_alert", "get_watchlist"].includes(t.name));
  assert.deepEqual(tools.map((t) => t.name).sort(), local.map((t) => t.name).sort());
  for (const entry of local) {
    const tool = tools.find((t) => t.name === entry.name);
    for (const k of Object.keys(entry.inputSchema.properties)) {
      if (k === "pendientes") continue;
      assert(Object.hasOwn(tool.inputSchema.properties, k), entry.name + " " + k);
    }
    assert.throws(() => validate(entry.name, { ciudad: "Madrid", pendientes: true }), Invalid);
  }
  const api = await json(send("/openapi.json"));
  assert.equal(Object.keys(api.paths).length, 9);
  for (const path of Object.values(api.paths)) {
    const { operationId, parameters } = path.get;
    const required = parameters.filter((p) => p.required).map((p) => p.name);
    assert.equal(required.includes("ciudad"), operationId !== "get_movie");
    assert.equal(required.includes("pelicula"), ["get_movie", "get_ticket_link"].includes(operationId));
    for (const p of parameters) {
      assert(!["coords", "agenda", "ocupado", "modo", "trayectos"].includes(p.name));
      if (p.schema.type === "array") assert.equal(p.explode, false);
    }
  }
});

test("selección, fechas, límites y listas no confunden GET con parámetros JSON de MCP", () => {
  assert.equal(query("plan_movie").limite, 3);
  assert.equal(query("compare_sessions").limite, 10);
  assert.equal(query("get_releases").limite, 20);
  assert.deepEqual(validate("get_prices", { ciudad: "Madrid", cines: "5,8" }, true, now).cines, [5, 8]);
  assert.equal(
    validate("get_releases", { ciudad: "Madrid", solo_proximos: "false" }, true, now).solo_proximos,
    false,
  );
  for (const [name, args] of [
    ["get_prices", { cines: [-1] }],
    ["get_cinema", {}],
    ["get_releases", { dias: 15 }],
    ["get_ticket_link", { pelicula: "Faro", hora: "25:31" }],
    ["plan_movie", { max_ida_min: 10 }],
    ["plan_movie", { criterio: "regreso" }],
    ["plan_movie", { cines: [1.1] }],
    ["buscar_sesiones", { agenda: true }],
    ["buscar_sesiones", { ocupado: ["09:00-09:00"] }],
    ["buscar_sesiones", { ocupado: ["2026-02-31T12:00:00+01:00/2026-03-01T10:00:00+01:00"] }],
    ["buscar_sesiones", { modo: "pie" }],
    [
      "buscar_sesiones",
      { modo: "pie", trayectos: [{ cine_id: 1, ida: 10, vuelta: 5, origen: "dirección" }] },
    ],
    ["buscar_sesiones", { estrenos: true, pelicula: "Faro" }],
    ["buscar_sesiones", { coords: "40.41,-3.70" }],
    ["buscar_sesiones", { limite: 101 }],
    ["plan_movie", { formato_preferido: "sala vip" }],
  ])
    assert.throws(() => query(name, args), Invalid, JSON.stringify(args));
  assert.throws(() => validate("cines_cerca", { coords: "40.4,-3.7" }, true, now), Invalid);
  assert.throws(() => validate("cines_cerca", { coords: "0,0" }, false, now), Invalid);
  assert.throws(() => validate("get_movie", { anio: 2025 }, false, now), Invalid);
  assert.equal(validate("buscar_sesiones", { coords: "28.1,-15.4" }, false, now).cal.zone, "Atlantic/Canary");
});

test("planifica con la misma preferencia, desempate, antelación y diferencias de la CLI", () => {
  assert.equal(choose().sesiones[0].cine, "Sol");
  assert.equal(choose({ criterio: "inicio" }).sesiones[0].cine, "Mar");
  assert.equal(choose({ criterio: "regreso", vuelta: 0 }).sesiones[0].cine, "Sol");
  const p = choose({ ida: 12, vuelta: 17, antelacion: 8, formato_preferido: "VOSE" }, "compare_sessions");
  assert.equal(p.sesiones[0].cine, "Mar");
  assert.equal(p.sesiones[0].salir.slice(11, 16), "17:10");
  assert.equal(p.sesiones[0].regreso_estimado.slice(11, 16), "20:02");
  assert.equal(p.sesiones[1].cumple_preferencia, false);
  assert.deepEqual(p.sesiones[1].diferencia_con_primera, {
    km: -1,
    inicio_min: 35,
    fin_min: -25,
    regreso_min: -25,
    trayecto_min: 0,
  });
  assert.equal(choose({ formato: "VOSE", antes_de: "20:01", vuelta: 17 }).sesiones.length, 0);
  assert.equal(choose({ peliculas: [813] }).total_encontrado, 0);
  assert.equal(
    choose({ cines: [70001], ida: 0, vuelta: 0, criterio: "trayecto" }).sesiones[0].trayecto_min,
    0,
  );
  assert(!("regreso_estimado" in choose().sesiones[0]));
  assert(!("salir" in choose().sesiones[0]));
  assert.equal(choose({ max_vuelta_min: 10, vuelta: 11 }).total_encontrado, 0);
});

test("agenda mínima, extremos abiertos e intervalos absolutos sin transmitir el calendario al proveedor", () => {
  assert.equal(choose({ agenda: true, ocupado: [] }).total_encontrado, 2);
  assert.equal(choose({ ocupado: ["17:00-17:30"] }).total_encontrado, 2);
  assert.equal(choose({ ida: 1, ocupado: ["17:00-17:30"] }).total_encontrado, 1);
  assert.equal(choose({ ocupado: ["2026-12-15T16:30:00Z/2026-12-15T16:45:00Z"] }).total_encontrado, 1);
  assert.equal(choose({ ocupado: ["19:46-00:30"], vuelta: 2 }).total_encontrado, 1);
  assert.equal(choose({ agenda: true, ocupado: ["17:00-20:30"] }).total_encontrado, 0);
  const a = choose({
    modo: "pie",
    criterio: "trayecto",
    trayectos: [
      { cine_id: 70001, ida: 5, vuelta: 8 },
      { cine_id: 70001, hora: "17:30", ida: 9, vuelta: 8 },
      { cine_id: 70002, ida: 9, vuelta: 10 },
    ],
  });
  assert.equal(a.sesiones[0].trayecto_min, 17);
  assert.equal(
    choose({ modo: "coche", trayectos: [{ cine_id: 70001, ida: 0, vuelta: 1 }] }).total_encontrado,
    1,
  );
});

test("ficha exacta, sinopsis sin HTML e identificador y año comprobados", () => {
  const row = {
    titulo: "El Faro",
    titulo_original: "Lighthouse",
    id: 12,
    ano: "2022",
    duracion: "98",
    fecha_estreno: "2023-02-28",
    sinopsis: "<br>Hoy &amp; mañana",
    calificacion: 0,
    directores_texto: "A",
  };
  const film = parseMovie(row, { pelicula: "Lighthouse", anio: 2022 });
  assert.equal(film.sinopsis, "Hoy & mañana");
  assert.equal(film.calificacion, "0");
  assert.equal(film.duracion_min, 98);
  assert.equal(film.direccion, "A");
  for (const patch of [
    { pelicula: "El" },
    { pelicula: "El Faro", anio: 2021 },
    { pelicula: "El Faro", pelicula_id: 33 },
  ])
    assert.throws(() => parseMovie(row, patch), Invalid);
  const bad = parseMovie({ ...row, fecha_estreno: "2023-02-29", duracion: 9999 }, { pelicula: "El Faro" });
  assert(!bad.fecha_estreno && !bad.duracion_min);
});

test("estrenos agrupados y fecha de estreno separada del primer pase", () => {
  const q = query("get_releases", { dias: 4 });
  const first = { ...base, release: "2026-12-18", date: "2026-12-15" };
  const rows = [
    first,
    first,
    { ...first, id: 70002, date: "2026-12-16" },
    { ...base, film: 999 },
    { ...first, date: "2026-12-19" },
  ];
  const r = releases(q, rows, []);
  assert.equal(r.hasta, "2026-12-18");
  assert.equal(r.total_encontrado, 2);
  const f = r.peliculas.find((x) => x.pelicula_id === 812);
  assert.equal(f.estado, "proximo");
  assert.equal(f.sesiones, 2);
  assert.deepEqual(f.cines, [70001, 70002]);
  assert.equal(f.primera_sesion.slice(0, 10), "2026-12-15");
  assert.equal(releases({ ...q, solo_proximos: true }, rows, []).total_encontrado, 1);
});

test("enlaces estrictos y una sola sesión antes de revelar la entrada", () => {
  const q = query("get_ticket_link", { pelicula: "Faro" });
  const parsed = (url) =>
    parseShows(
      {
        localidad: { nombre: "Madrid" },
        peliculas: [
          {
            id: 812,
            titulo: "Faro",
            cines: {
              a: { id: 70001, sesiones: [{ fecha: q.date, hora: "17:30", urlticket: url }] },
            },
          },
        ],
      },
      "Madrid",
      q.date,
    );
  const result = (rows) => ticket(sessions(q, rows, sample, []), []);
  assert.equal(result([]).estado, "sin_sesiones");
  for (const url of [
    "https://example.org/",
    ticketURL + "?dest=foo",
    ticketURL + "../riesgo",
    ticketURL + "#a",
    ticketURL + "\n",
    "http://www.carteleracines.es/tickets/click/a",
  ])
    assert.equal(result(parsed(url)).estado, "sin_enlace");
  const single = result(parsed(ticketURL));
  assert.equal(single.entrada, ticketURL);
  assert(!("entrada" in single.sesiones[0]));
  const many = result([...parsed(ticketURL), options[1]]);
  assert.equal(many.estado, "varias_sesiones");
  assert(!JSON.stringify(many).includes(ticketURL));
  assert.equal(result([{ ...base, unverified: true, ticket: ticketURL }]).estado, "sin_enlace");
});

test("una petición parcial de taquilla sugiere el título sin revelar entradas ni cambiar el total", () => {
  const rows = [
    { ...base, title: "Faro: la vuelta", original: "Lighthouse Returns", ticket: ticketURL },
    { ...base, title: "Faro dos", version: "Doblada" },
    { ...base, title: "Faro tres", hour: "17:45" },
    { ...base, title: "Faro cuatro", id: 70003 },
    { ...base, title: "Faro cinco", film: 813 },
  ];
  const call = (pelicula) => {
    const q = query("get_ticket_link", { pelicula, hora: "17:30", formato: "VOSE", pelicula_id: 812 });
    const notices = [];
    return { ...ticket(sessions(q, rows, sample, notices), notices), notices };
  };
  const partial = call("FÁRO");
  assert.equal(partial.estado, "sin_sesiones");
  assert.equal(partial.total_encontrado, 0);
  assert.deepEqual(partial.sesiones, []);
  assert.deepEqual(partial.titulos_sugeridos, ["Faro: la vuelta"]);
  assert(!JSON.stringify(partial).includes(ticketURL));
  assert.match(partial.notices.join(" "), /título completo/);
  for (const exact of ["Faro, la vuelta", "Lighthouse returns"]) {
    const result = call(exact);
    assert.equal(result.entrada, ticketURL);
    assert(!("titulos_sugeridos" in result));
  }
  const none = call("Sin coincidencia");
  assert.match(none.notices.join(" "), /buscar_sesiones/);
  assert(!("titulos_sugeridos" in none));
});

test("la taquilla prioriza el título exacto y limita las sugerencias a tres películas distintas", () => {
  const q = query("get_ticket_link", { pelicula: "Faro" });
  const rows = ["C", "B", "A", "A", "D"].map((suffix) => ({
    ...base, title: "Faro " + suffix, ticket: ticketURL,
  }));
  const result = ticket(sessions(q, rows, sample, []), []);
  assert.deepEqual(result.titulos_sugeridos, ["Faro A", "Faro B", "Faro C"]);
  rows.push({ ...base, ticket: ticketURL, duplicate: true });
  const only = ticket(sessions(q, rows, sample, []), []);
  assert.equal(only.estado, "sin_enlace");
  assert.equal(only.total_encontrado, 1);
  assert(!("titulos_sugeridos" in only));
  assert(!JSON.stringify(only).includes(ticketURL));
});

test("Un recinto solo del directorio enlaza su agenda sin confirmar un cero", async () => {
  const cached = async (name) => {
    assert(name.startsWith("cines-"));
    return [];
  };
  const args = { ciudad: "Avilés", cine: "Cine de los Martes" };
  const info = await consult(query("get_cinema", args), cached);
  assert.equal(info.cines[0].recinto_id, "es-aviles-casa-de-cultura");
  assert(!Object.hasOwn(info, "sesiones_publicadas"));
  const res = await consult(query("buscar_sesiones", args), cached);
  assert.deepEqual(res.sesiones, []);
  assert(
    res.avisos.some((x) => x.includes("solo figura en el directorio") && x.includes("turismoaviles.com/")),
  );
});

test("una ficha por ID incluye la programación, las búsquedas ambiguas nunca eligen la primera", async () => {
  const cached = async (name) => (name.startsWith("cines-") ? sample : options);
  const r = await consult(query("get_cinema", { cine_id: 70001 }), cached);
  assert.equal(r.sesiones_publicadas, 1);
  assert.deepEqual(r.versiones_publicadas, ["V.O.S.E."]);
  const near = await consult(query("get_cinema", { cine: "Otra sala" }), async (name) =>
    name.startsWith("cines-") ? sample.map((x) => ({ ...x, nombre: "Otra sala" })) : options,
  );
  assert.equal(near.cines.length, 2);
  assert(!Object.hasOwn(near, "sesiones_publicadas"));
  const broken = await consult(query("get_cinema", { cine_id: 70001 }), async (name) => {
    if (name.startsWith("cines-")) return sample;
    throw new Error("offline");
  });
  assert(!Object.hasOwn(broken, "sesiones_publicadas"));
  assert.equal((await consult(query("get_cinema", { recinto_id: "cc-70001" }), cached)).cines.length, 1);
});

test("las coordenadas de referencia y los filtros no se usan como claves ni se guardan en la caché", async (t) => {
  const hits = [];
  t.mock.method(globalThis, "fetch", async (_url, opts) => {
    const args = JSON.parse(opts.body).params.arguments;
    hits.push(args);
    return Response.json({
      jsonrpc: "2.0",
      id: 1,
      result: { content: [{ type: "text", text: JSON.stringify({ ok: true, data: sample }) }] },
    });
  });
  const q = validate("cines_cerca", { coords: "40.4100,-3.7000" }, false, now);
  let cached = false;
  await directory(q, async () => {
    cached = true;
    return [];
  }, []);
  assert.equal(cached, false);
  assert.deepEqual(hits, [{ lat: 40.41, lng: -3.7, radio_km: 10, limit: 50 }]);
});

test("las cuotas de negociación y de consultas se consumen por separado", async (t) => {
  let cheap = 0,
    expensive = 0;
  const limiter = {
    LECTURAS: { limit: async () => ({ success: ++cheap <= 1 }) },
    CONSULTAS: { limit: async () => ({ success: ++expensive <= 1 }) },
  };
  t.mock.method(globalThis, "fetch", async () =>
    Response.json({
      jsonrpc: "2.0",
      id: 1,
      result: { content: [{ type: "text", text: JSON.stringify({ ok: true, data: sample }) }] },
    }),
  );
  assert.equal((await send("/", limiter)).status, 200);
  assert.equal((await send("/ruta-inexistente", limiter)).status, 429);
  assert.equal((await send("/v1/cines?ciudad=Madrid", limiter)).status, 200);
  const wait = await send("/v1/cines?ciudad=Madrid", limiter);
  assert.equal(wait.status, 429);
  assert.equal(wait.headers.get("Retry-After"), "60");
  assert.equal((await send("/v1/cines?ciudad=Madrid&api_key=nada", limiter)).status, 429);
  assert.deepEqual([cheap, expensive], [3, 2]);
});

test("una baja y un cambio de nombre contrastados no afectan a otra dirección", async () => {
  const old = {
    id: 654,
    nombre: "Abella Cines",
    localidad_nombre: "Lugo",
    codigo_postal: "27001",
    direccion: "Rúa Orquidea,",
  };
  assert.equal(await normalize(old), null);
  const other = { ...old, direccion: "Otra calle" };
  assert.deepEqual(await normalize(other), other);
  const current = await normalize({
    id: 2626342,
    nombre: "Cinesa Plaza Loranca 2",
    localidad_nombre: "Fuenlabrada",
    codigo_postal: "28942",
    direccion: "Av. de Pablo Iglesias, 17",
  });
  assert.equal(current.nombre, "Cinesa LUXE Plaza Loranca 2");
});

test("taquilla, promociones, festivos y ausencia de precio cuando cambia la tabla", async () => {
  const url = "https://www.cinesrenoir.com/precios/madrid/";
  const header = ["", "NOMBRE", "VALIDEZ", "TAQUILLA", "PILLALAS.COM"];
  const rows = [
    header,
    ["", "Laboral", "Martes y Jueves. No festivos", "8,10 €", "7,90 €"],
    ["", "Día del espectador", "Lunes y Miércoles no festivos", "5.20 €", "4.80 €"],
    ["", "Fin de semana y festivos", "Viernes, Sábado, Domingo y festivos", "9.60 €", "9.10 €"],
    ["SOCIOS", "Laboral", "Martes y Jueves. No festivos", "2.00 €", "1.00 €"],
  ];
  const fixture =
    "<h5>Precios para no socios</h5><table><tbody>" +
    rows.map((r) => "<tr><td>" + r.join("</td><td>") + "</td></tr>").join("") +
    "</tbody></table>";
  assert.equal(parsePrice(url, fixture, "2026-12-15").euros_no_festivo, 8.1);
  assert.equal(parsePrice(url, fixture, "2026-12-16").euros_no_festivo, 5.2);
  assert.equal(parsePrice(url, fixture, "2026-12-16").euros_festivo, 9.6);
  assert.throws(() => parsePrice(url, fixture.replace("TAQUILLA", "SOCIO"), "2026-12-16"));
  const q = query("get_prices", {});
  const out = await prices(
    q,
    [sample[0], { ...sample[1], id: 16988767 }],
    async () => {
      throw new Error();
    },
    [],
  );
  assert(out.precios.every((a) => a.condiciones.startsWith("Sin dato") && !("euros_no_festivo" in a)));
});

test("Precios e instalaciones del cine se mantienen separados de la sala de un pase", () => {
  const url = "https://www.multicinesbejar.com/precios";
  const page =
    '<link rel="canonical" href="' +
    url +
    '"><h1>Precios en Multicines Béjar</h1><div class="page-description"><p>Viernes, sábados, domingos, lunes, miércoles, jueves y festivos 9€</p><p>Precio reducido día del espectador (martes) 6€</p><p>Sesiones 3D: las sesiones en 3D tendrán un incremento de 2€ por las gafas.</p></div>';
  assert.equal(parsePrice(url, page, "2026-12-15").euros_no_festivo, 6);
  assert.throws(() => parsePrice(url, page.replace("martes", "lunes"), "2026-12-15"));
  const contact =
    '<link href="https://www.multicinesbejar.com/contact">Calle Obispo Zarranz 5 Béjar 37700 Salamanca<footer>4 Salas de cine, sistema digital y 3D</footer>';
  assert.equal(parseFacility(contact).numero_salas, 4);
  const room =
    "<h5>Sala 1<span>Faro</span></h5><table><tr><td></td><td>Aforo</td><td>100</td></tr><tr><td></td><td>Sonido</td><td>Dolby</td></tr><tr><td></td><td>Personas con movilidad reducida</td><td>Accesible</td></tr></table>";
  assert.equal(parseRooms(room, "Faro")[0].aforo, 100);
  assert.throws(() => parseRooms(room, "Otro cine"));
  assert.throws(() => parseRooms(room + room, "Faro"));
});

test("Broadway respeta las excepciones semanales y no duplica el título del proveedor", async () => {
  const html =
    "<title>Broadway - Cines Broadway</title>47006 Valladolid<td>Programación del 11 al 17 de diciembre</td><table><tr><td>País: España Año: 2026 Duración: 102 min.</td><td><div><b>Faro</b></div><div>Sesiones: 16:00 - 19:00</div><div>Martes VOSE: 18:00</div><div>(excepto jueves)</div></td></tr></table>";
  const tue = await parseBroadway(html, query("buscar_sesiones", {}));
  assert.equal(tue.rows.length, 1);
  assert.equal(tue.rows[0].hour, "18:00");
  const rows = [
    { id: 610, title: "Faro", hour: "18:00", film: 811, year: 2026, minutes: 90, ticket: ticketURL },
  ];
  mergeSchedule(rows, tue.rows, []);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].minutes, 102);
  assert.equal(rows[0].film, 811);
  assert.equal(rows[0].ticket, ticketURL);
  assert.equal((await parseBroadway(html, query("buscar_sesiones", { fecha: "2026-12-17" }))).rows.length, 0);
  assert.equal((await parseBroadway(html, query("buscar_sesiones", { fecha: "2026-12-18" }))).covered, false);
});
