// Pruebas sin conexión. Los títulos, carteleras y horas son ficticios.
import assert from "node:assert/strict";
import test from "node:test";
import worker from "./worker.mjs";
import { calendar, data, Invalid, matchesCinema, sessions, townFor, validate } from "./consulta.mjs";
import { cacheFor, directory, normalize, page, parseShows } from "./fuentes.mjs";
import { guideFilm, parseBejar, parseGuide, siteShows } from "./exhibidores.mjs";
import { reconcile } from "./vandyck.mjs";

const origin = "https://cines.invalid";
const limit = { limit: async () => ({ success: true }) };
const env = { LECTURAS: limit, CONSULTAS: limit };
const send = (path, options = {}, bindings = env) =>
  worker.fetch(new Request(origin + path, options), bindings, {});
const rpc = (method, params = {}, headers = {}) =>
  send("/mcp", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify({ jsonrpc: "2.0", method, id: 17, params }),
  });
const now = Date.parse("2026-12-14T01:00:00+01:00");
const query = (args = {}) => validate("buscar_sesiones", { ciudad: "Salamanca", ...args }, false, now);
const site = data.venues.find((v) => v.id === 17103632);

test("una sesión se puede buscar por su título en español o en inglés", async () => {
  const cached = async () => ({
    rows: [
      {
        slug: "3893-a-mouse-hunt-for-christmas",
        title: "A Mouse Hunt for Christmas",
        hour: "16:15",
        version: "",
      },
    ],
  });
  for (const pelicula of ["Ratones al ataque", "A Mouse Hunt for Christmas"]) {
    const q = query({ pelicula });
    const items = await siteShows(site, q, cached, []);
    const result = sessions(q, items, [site], []);
    assert.equal(result.total_encontrado, 1);
    assert.equal(result.sesiones[0].pelicula, "Ratones al ataque: Operación Navidad");
    assert.equal(result.sesiones[0].duracion_min, 80);
  }
});

test("MCP de lectura, sin cookies ni sesión obligatoria", async () => {
  const init = await rpc("initialize", { protocolVersion: "2025-11-25" });
  assert.equal(init.headers.has("Mcp-Session-Id"), false);
  assert.equal(init.headers.has("set-cookie"), false);
  const hello = (await init.json()).result;
  assert.equal(hello.serverInfo.name, "cines");
  assert.equal(hello.serverInfo.version, data.version);
  assert.equal(hello.protocolVersion, "2025-11-25");
  const reply = await rpc("tools/list");
  const list = (await reply.json()).result.tools;
  assert.deepEqual(
    list.map((t) => t.name),
    [
      "cines_cerca",
      "buscar_sesiones",
      "get_movie",
      "get_cinema",
      "get_releases",
      "plan_movie",
      "compare_sessions",
      "get_prices",
      "get_ticket_link",
    ],
  );
  for (const t of list) {
    assert.equal(t.annotations.readOnlyHint, true);
    assert.equal(t.inputSchema.additionalProperties, false);
    for (const blocked of ["perfil", "pendientes", "url", "api_key", "token", "letterboxd"])
      assert(!Object.hasOwn(t.inputSchema.properties, blocked));
  }
  assert.equal(
    (
      await send("/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }),
      })
    ).status,
    202,
  );
  assert.equal((await send("/mcp")).status, 405);
  assert.equal(
    (await rpc("tools/call", { name: "guardar_perfil" }).then((r) => r.json())).error.code,
    -32602,
  );
});

test("rechaza orígenes ajenos, cuerpos grandes, métodos de escritura y parámetros personales", async () => {
  assert.equal((await rpc("tools/list", {}, { Origin: "https://otro.invalid" })).status, 403);
  assert.equal((await rpc("tools/list", {}, { Origin: "https://instinct.com.otro.invalid" })).status, 403);
  const preflight = await send("/mcp", {
    method: "OPTIONS",
    headers: { Origin: "https://app.instinct.com" },
  });
  assert.equal(preflight.status, 204);
  assert.equal(preflight.headers.get("Access-Control-Allow-Origin"), "https://app.instinct.com");
  assert.equal(preflight.headers.get("Access-Control-Allow-Credentials"), null);
  const web = await rpc("tools/list", {}, { Origin: "https://instinct.com" });
  assert.equal(web.headers.get("Access-Control-Allow-Origin"), "https://instinct.com");
  assert.equal((await rpc("tools/list", {}, { "MCP-Protocol-Version": "1900" })).status, 400);
  assert.equal((await send("/mcp", { method: "POST", body: "x" })).status, 415);
  assert.equal((await rpc("tools/list", { dato: "a".repeat(16500) })).status, 413);
  assert.equal((await send("/v1/cines", { method: "DELETE" })).status, 405);
  assert.equal((await send("/v1/cines?ciudad=Madrid&ciudad=Vigo")).status, 400);
  assert.equal((await send("/v1/cines?ciudad=Sevilla&coords=1,2")).status, 400);
  assert.equal((await send("/v1/sesiones?ciudad=Vigo&__proto__=x")).status, 400);
  assert.equal((await send("/v1/sesiones?ciudad=Vigo&limite=20", {}, { LECTURAS: limit })).status, 429);
  assert.equal((await send("/__datos/salamanca")).status, 404);
  assert.equal((await send("/.env")).status, 404);
  const res = await rpc("tools/call", {
    name: "buscar_sesiones",
    arguments: { ciudad: "Vigo", agenda: "valor-privado" },
  });
  const body = await res.json();
  assert.equal(body.result.isError, true);
  assert(!JSON.stringify(body).includes("valor-privado"));
  assert.throws(() => page("https://tucine.app/pelicula/1-faro/../../otra/"));
});

test("municipios, fechas, límites y zona horaria en Canarias y la Península", () => {
  assert.equal(townFor("bejar").ine, "37046");
  assert.equal(townFor("Santa Marta de Tormes, Salamanca").ine, "37294");
  assert.throws(() => townFor("Béjar, Toledo"), Invalid);
  assert.throws(() => townFor("constructor"), Invalid);
  for (const args of [
    { fecha: "2026-02-31" },
    { fecha: "2026-12-28" },
    { desde: "25:01" },
    { cine: "" },
    { hasta: "19:30", desde: "19:31" },
    { limite: 0 },
    { ida: 1.6 },
    { formato: "VIP" },
    { radio: 201 },
    { agenda: true },
  ])
    assert.throws(() => query(args), Invalid);
  const midnight = Date.parse("2026-12-13T23:30Z");
  const canary = calendar("35016", midnight),
    madrid = calendar("28079", midnight);
  assert.equal(canary.today, "2026-12-13");
  assert.equal(madrid.today, "2026-12-14");
  assert.equal(madrid.local("2026-03-29", "02:30"), null);
  assert.equal(madrid.local("2026-10-25", "02:30"), null);
  assert.equal(canary.local("2026-10-25", "01:30"), null);
  assert.equal(canary.stamp(canary.local("2026-06-01", "21:00")), "2026-06-01T21:00:00+01:00");
});

test("mantiene la identidad del cine al corregir una marca y verifica la huella", async () => {
  const row = {
    id: 17103632,
    nombre: "Van Dyck Tormes",
    localidad_nombre: "Tormes",
    direccion: "C.C. El Tormes",
    codigo_postal: "37900",
  };
  const normalized = await normalize(row);
  assert.equal(normalized.nombre, "OCINE Tormes");
  assert.equal(normalized.localidad_nombre, "Santa Marta de Tormes");
  assert(matchesCinema(normalized, "Van Dyck Tormes"));
  assert(matchesCinema(normalized, "O Cine Tormes"));
  assert(!matchesCinema(normalized, "Van Dyck"));
  assert.equal((await normalize({ ...row, localidad_nombre: "Blanes" })).nombre, row.nombre);
  const old = {
    id: 2617728,
    nombre: "Cinesa La Maquinista",
    localidad_nombre: "Barcelona",
    codigo_postal: "08030",
    direccion: "C/ de Potosí, 2",
  };
  assert.equal(await normalize(old), null);
  assert(await normalize({ ...old, direccion: "Otro edificio" }));
  assert.throws(() =>
    parseShows({ localidad: { nombre: "Blanes" }, peliculas: [] }, "Santa Marta de Tormes", query().date),
  );
});

test("los dos Van Dyck se agrupan solo si hay evidencia suficiente", () => {
  const a = { id: 17103630, title: "El faro", film: 4, year: 2026, hour: "19:00", version: "" };
  const b = { ...a, id: 17103631 };
  const film = {
    name: "el faro",
    year: 2026,
    url: "https://example.invalid",
    minutes: 80,
    events: { "19:00": "VOSE", "20:45": "VOSE" },
  };
  const yes = reconcile([a, b], [film]);
  assert.equal(yes.length, 2);
  assert.equal(yes[0].refs.length, 2);
  assert.equal(yes[1].hour, "20:45");
  assert.equal(yes[1].ticket, undefined);
  assert(reconcile([a, b], []).every((r) => r.unverified && r.duplicate));
  assert(reconcile([a, { ...b, year: 1986 }], [film]).every((r) => r.unverified));
  assert(
    reconcile(
      [
        { ...a, ticket: "A" },
        { ...b, ticket: "B" },
      ],
      [film],
    )[0].unverified,
  );
});

test("filtros y recuento compatible con los tiempos de la CLI", () => {
  const base = {
    id: site.id,
    title: "El faro",
    film: 123,
    minutes: 120,
    version: "V.O.S.E.",
    hour: "19:20",
  };
  const q = query({ desde: "19:20", formato: "VOSE", limite: 1, ida: 15, vuelta: 20, antelacion: 10 });
  const result = sessions(q, [base, base, { ...base, hour: "22:00" }], [site], []);
  assert.equal(result.total_encontrado, 2);
  assert.equal(result.sesiones.length, 1);
  assert.equal(result.hay_mas, true);
  assert.equal(result.sesiones[0].salir.slice(11, 16), "18:55");
  assert.equal(result.sesiones[0].regreso_estimado.slice(11, 16), "21:55");
  const cutoff = query({ antes_de: "21:54", vuelta: 20 });
  assert.equal(sessions(cutoff, [base, { ...base, minutes: 0 }], [site], []).total_encontrado, 0);
});

test("valida la sede, el día y la hora visible de la guía", () => {
  const venue = {
    "@type": "MovieTheater",
    "@id": site.fuente_pases + "#theater",
    url: site.fuente_pases,
    name: "OCINE Tormes",
    address: {
      addressLocality: "Santa Marta de Tormes",
      streetAddress: "Centro Comercial El Tormes, 37900",
      addressCountry: "ES",
    },
  };
  const page = `<link rel="canonical" href="${site.fuente_pases}">
    <script type="application/ld+json">${JSON.stringify({ "@graph": [venue] })}</script>
    <h1><span class="page__title-em">Ocine Tormes</span></h1>
    <div class="day-panel" data-day-panel="2026-12-14">
    <h3 class="day-panel__heading">Lunes 14/12/2026</h3>
    <article class="show-block"><h3 class="show-block__title"><a href="/pelicula/1-faro/">Faro</a></h3>
    <div class="show-variant"><button class="time-chip" datetime="2026-12-14T19:00:00+01:00">19:00</button></div></article></div>`;
  assert.equal(parseGuide(page, site, query()).length, 1);
  const event = page
    .replace('class="time-chip"', 'class="time-chip" data-showtime-id="1167313"')
    .replace("1-faro", "2026-dune-parte-tres");
  assert.equal(parseGuide(event, site, query())[0].guide_event, "1167313");
  for (const [a, b] of [
    ["Santa Marta de Tormes", "Blanes"],
    ["19:00<", "20:00<"],
    ["+01:00", "+02:00"],
  ])
    assert.throws(() => parseGuide(page.replace(a, b), site, query()));
  assert.throws(() =>
    parseGuide(
      page,
      data.venues.find((v) => v.id === 591),
      query(),
    ),
  );
  assert.equal(parseGuide(page, site, query({ fecha: "mañana" })).length, 0);
});

test("el aviso para cada película se compone después de leer la misma jornada de la caché", async () => {
  const movie = "https://ocinetormes.es/pelicula/10771";
  const shared = Object.freeze({ rows: [], last: "2026-12-21" });
  const keys = new Set();
  const cached = async (k) => {
    keys.add(k);
    return shared;
  };
  for (const [pelicula, expected] of [
    ["Dune", movie],
    ["Dune: Parte tres", movie],
    ["Dune II", site.url_cartelera],
    ["du", site.url_cartelera],
    [undefined, site.url_cartelera],
  ]) {
    const notes = [];
    const ask = query({ fecha: "2026-12-22", ...(pelicula ? { pelicula } : {}) });
    assert.deepEqual(await siteShows(site, ask, cached, notes), []);
    assert.equal(notes.length, 1);
    assert.match(notes[0], /el 2026-12-22/);
    assert.match(notes[0], /último día con pases en esa guía es el 2026-12-21/);
    assert.ok(notes[0].endsWith(expected), notes[0]);
  }
  assert.equal(keys.size, 1);
});
test("solo añade idioma y sala al pase con identificador y hora aún vigentes", async () => {
  const item = {
    slug: "2026-dune-parte-tres",
    title: "Dune: Parte tres",
    guide_event: "1167314",
    version: "",
    hour: "19:15",
  };
  const q = query({ fecha: "2026-12-15", pelicula: "Dune", formato: "VOSE" });
  const result = await siteShows(site, q, async () => ({ rows: [item] }), []);
  const [row] = sessions(q, result, [site], []).sesiones;
  assert.equal(row.version, "VOSE · 2D");
  assert.equal(row.sala, "8");
  assert.equal(row.fuente_sesion, site.fuente_pases);
  assert.equal(row.fuente_version, "https://ocinetormes.es/pelicula/10771");
  assert.equal(row.version_comprobada_en, "2026-12-15T09:06:54Z");
  assert(!row.entrada && !item.version);
  assert.deepEqual(await siteShows(site, q, async () => ({ rows: [] }), []), []);
  for (const change of [
    { hour: "19:16" },
    { guide_event: "1167313" },
    { version: "Doblada" },
    { title: "Dune II" },
    { slug: "12-dune" },
    { room: "9" },
  ]) {
    const other = guideFilm({ ...item, ...change }, site.id, q.date);
    assert(!other.version_source && !other.version.includes("VOSE"));
  }
  assert(!guideFilm(item, 1, q.date).version_source);
  assert(!guideFilm(item, site.id, "2026-12-16").version_source);
  const regular = guideFilm({ ...item, hour: "19:00", guide_event: "1167313" }, site.id, q.date);
  assert.equal(regular.version, "2D");
  assert.equal(regular.room, "9");
  const latest = { ...item, hour: "16:00", guide_event: "1218207" };
  const monday = guideFilm(latest, site.id, "2026-12-21");
  assert.equal(monday.room, "9");
  assert.equal(monday.version, "2D");
  assert(!guideFilm(latest, site.id, "2026-12-22").version_source);
  assert(!guideFilm({ ...latest, guide_event: "1218209" }, site.id, "2026-12-21").version_source);
});
test("no traslada al lunes los pases del martes", () => {
  const site = data.venues.find((v) => v.adaptador === "bejar");
  const html = `<title>Multicines Béjar | Ejemplo</title><link rel="canonical" href="${site.url_cartelera}">
    <div id="cartelera"><section id="schedules_home"><div class="row pb-5">
    <a href="/pelicula/faro"><h3>Faro</h3></a><div class="box_ticket">
    <div class="date_schedule">mar | 15 dic</div><div class="hour_schedule">20:30h</div>
    <div class="box_vertical">Pase</div></div></div></section></div>`;
  assert.equal(parseBejar(html, site, query()).length, 0);
  assert.equal(parseBejar(html, site, query({ fecha: "mañana" }))[0].hour, "20:30");
  assert.throws(() => parseBejar(html.replace("mar |", "lun |"), site, query()));
});

test("la caché de cartelera comparte la lectura y aísla los resultados concurrentes", async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, "caches");
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, "caches", previous);
    else delete globalThis.caches;
  });
  let stored;
  const cache = {
    match: async () => stored?.clone(),
    put: async (_, response) => {
      stored = response;
    },
  };
  Object.defineProperty(globalThis, "caches", { configurable: true, value: { default: cache } });
  const writes = [];
  const read = cacheFor(origin, { waitUntil: (p) => writes.push(p) });
  let calls = 0;
  const readOnce = () =>
    read("salas-prueba", 900, async () => {
      calls++;
      return [{ id: 8, nombre: "Mirador" }];
    });
  const [a, b] = await Promise.all([readOnce(), readOnce()]);
  a[0].nombre = "A";
  assert.equal(b[0].nombre, "Mirador");
  b[0].nombre = "B";
  await Promise.all(writes);
  assert.equal((await readOnce())[0].nombre, "Mirador");
  assert.equal(calls, 1);
  stored = null;
  await read(
    "fichas",
    (entries) => (entries.length === 2 ? 1800 : 30),
    async () => [{ id: 8 }],
  );
  assert.equal(stored.headers.get("Cache-Control"), "public, max-age=30");
});

test("cines_cerca conserva homónimos y distingue la dirección y el radio", async () => {
  const target = data.venues.find((v) => v.adaptador === "bejar");
  const near = { ...target, id: 81, distancia_km: 1.5 };
  const rows = [
    near,
    { ...near, id: 82, direccion: "Calle de las Flores, 1" },
    { ...near, id: 83, codigo_postal: "37001" },
    { ...near, id: 84, codigo_postal: "37001", distancia_km: 4.1 },
    { ...near, id: 85, localidad_nombre: "Barcelona" },
  ];
  const q = validate("cines_cerca", { ciudad: "Béjar", radio: 4 }, false, now);
  const area = await directory(q, async () => rows, []);
  assert.deepEqual(area.map((x) => x.id).sort(), [target.id, 82, 83].sort());
});

test("las consultas sucesivas no comparten fecha, zona, título ni filtro", () => {
  const winter = Date.parse("2026-12-13T23:30Z");
  const summer = Date.parse("2027-06-02T22:30Z");
  const show = { id: site.id, title: "El faro", original: "Lighthouse", film: 1, hour: "20:00" };
  for (const [ciudad, t, pelicula, n, expected] of [
    ["Madrid", winter, "faro", 1, "2026-12-14T20:00:00+01:00"],
    ["Las Palmas", summer, "light", 1, "2027-06-03T20:00:00+01:00"],
    ["Madrid", summer, "Niño", 0, null],
    ["Las Palmas", winter, "El faro", 1, "2026-12-14T20:00:00Z"],
    ["Madrid", summer, "faro", 1, "2027-06-03T20:00:00+02:00"],
  ]) {
    const fecha = ciudad === "Las Palmas" ? "mañana" : "hoy";
    const q = validate("buscar_sesiones", { ciudad, fecha, pelicula }, false, t);
    const result = sessions(q, [show], [site], []);
    assert.equal(result.total_encontrado, n);
    assert.equal(result.sesiones[0]?.inicio ?? null, expected);
  }
});
