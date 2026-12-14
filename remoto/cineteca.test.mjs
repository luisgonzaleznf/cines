import test from "node:test";
import assert from "node:assert/strict";
import { calendar, sessions, validate } from "./consulta.mjs";
import { cineteca, parse, parseDetails } from "./cineteca.mjs";

const root = "https://www.cinetecamadrid.com/";
const page = root + "programacion/";
const home = root + "programacion?to=today";
const site = {
  id: 2000000003,
  recinto_id: "es-madrid-cineteca",
  adaptador: "cineteca",
  nombre: "Cineteca Madrid",
  url_cartelera: home,
};
const q = { cal: calendar("28", Date.parse("2026-12-31T12:00Z")), date: "2026-12-31", tags: [] };
const website = `<script type="application/ld+json">{"@context":"https://schema.org",
"@graph":[{"@type":"WebSite","alternateName":"Cineteca Madrid",
"url":"https://www.cinetecamadrid.com/"}]}</script>`;
const duration = `<div class="field field-name-field-duration"><span>(85')</span></div>`;

function card(slug = "bruma", title = "Bruma + Nubes") {
  const link = `<a href="/programacion/${slug}">`;
  return `<div class="views-row">
    <div class="field field-name-field-outstanding-image">${link}<img></a></div>
    <div class="field field-name-node-title"><h2 class="title">${link}${title}</a></h2></div>
    ${duration}
    <div class="field field--name-field-dias-de-proyeccion">
      <div><strong>Diciembre</strong>: Jue-31 (19:30)</div>
      <div><strong>Enero</strong>: Sáb-2 (20:00)</div>
    </div></div>`;
}
function index(...cards) {
  return (
    website + `<title>Programación | Cineteca</title><div class="view-id-schedule">${cards.join("")}</div>`
  );
}
function detail(slug = "bruma", title = "Bruma + Nubes", room = "Sala Borau") {
  const url = page + slug;
  const event = {
    "@context": "https://schema.org",
    "@type": "VisualArtsEvent",
    url,
    name: title,
    organizer: { url: root },
    startDate: "2026-12-31T19:30:00+0100",
    endDate: "2027-01-02T20:00:00+0100",
    location: {
      name: "Cineteca Madrid",
      address: {
        streetAddress: "Plaza de Legazpi, 8",
        addressLocality: "Madrid",
        postalCode: "28045",
        addressCountry: "ES",
      },
    },
  };
  const meta = {
    entityBundle: "activity",
    primaryCategory: "programacion",
    subCategory1: slug,
    entityTaxonomy: { category_md: { 452: "Cine" }, area: { 401: "Sala Azcona", 402: room } },
  };
  function show(month, day, hour, where) {
    return `<h2 class="sb-sessions__date-month">${month}</h2>
      <h4 class="sb-sessions__date-day">${day}</h4>
      <ul class="sb-sessions__date-hours">
        <li class="sb-sessions__date-hours-hour">${hour} h</li>
        <li class="sb-sessions__date-hours-space">${where}</li>
      </ul>`;
  }
  return (
    website +
    `<link rel="canonical" href="${url}">
    <script type="application/ld+json">${JSON.stringify(event)}</script>
    <script>window.dataLayer.push(${JSON.stringify(meta)});</script>
    <div class="node node--type-aviso node--view-mode-full">Aviso</div>
    <div class="node node--type-activity node--view-mode-full">
    <div class="field field-name-node-title"><h2 class="title">${title}</h2></div>
    ${duration}
    <div class="field field--name-field-director">Ana Ruiz</div>
    <div class="field field-name-field-language"><div>Idioma:</div> V.O.S.E.I.</div>
    <div class="field field-name-field-format"><div>Formato:</div> DCP</div>
    <div class="sb-sessions__items">${show("Diciembre", "Jueves 31", "19:30", room)}
    ${show("Enero", "Sábado 2", "20:00", "Sala Azcona")}</div>
    <a href="https://invalid.invalid/venta">Comprar entradas</a></div>
    <div class="view-related">${card("otra", "Otra película")}</div>`
  );
}

function source(t) {
  const pages = new Map([
    [home, index(card())],
    [page + "bruma", detail()],
  ]);
  const notices = [],
    urls = [],
    delays = [],
    cache = new Map();
  t.mock.method(globalThis, "fetch", async (address, init) => {
    urls.push(address);
    assert.equal(init.redirect, "manual");
    assert.ok(pages.has(address));
    const value = pages.get(address);
    return value instanceof Response
      ? value
      : new Response(value, { headers: { "Content-Type": "text/html" } });
  });
  t.mock.method(Date, "now", () => Date.parse("2026-12-31T12:00Z"));
  t.mock.method(globalThis, "setTimeout", (done, ms) => {
    delays.push(ms);
    done();
  });
  async function cached(label, ttl, load) {
    assert.equal(ttl, 900);
    if (!cache.has(label)) cache.set(label, await load());
    return cache.get(label);
  }
  const run = (params = {}, venue = site) => cineteca(venue, { ...q, ...params }, cached, notices);
  return { pages, notices, urls, delays, run };
}

test("Cineteca mantiene el programa doble junto y respeta los días sin proyección al cambiar de año", async (t) => {
  const { run, urls, notices } = source(t);
  assert.deepEqual(await run({ date: "2027-01-01" }), []);
  assert.deepEqual(await run({ desde: "19:31" }), []);
  assert.deepEqual(await run({ pelicula: "Luna" }), []);
  assert.deepEqual(urls, [home]);
  const rows = [...(await run()), ...(await run({ date: "2027-01-02" }))];
  assert.deepEqual(urls, [home, page + "bruma"]);
  assert.deepEqual(
    rows.map((r) => [r.date, r.hour, r.room]),
    [
      ["2026-12-31", "19:30", "Sala Borau"],
      ["2027-01-02", "20:00", "Sala Azcona"],
    ],
  );
  for (const row of rows) {
    assert.deepEqual(
      [row.id, row.title, row.film, row.year, row.minutes, row.version],
      [site.id, "Bruma + Nubes", 8227620230872312, 0, 85, "V.O.S.E.I."],
    );
    assert.deepEqual(
      [row.film_page, row.duration_source, row.source],
      [page + "bruma", page + "bruma", home],
    );
    assert.ok(!row.ticket);
  }
  assert.ok(
    notices.some(
      (s) =>
        s.includes("Información obtenida del Sitio Web. Cineteca Madrid") &&
        s.includes("CC BY 4.0") &&
        s.includes(home),
    ),
  );
});

test("Cineteca comunica al buscador la sala, la hora local y el origen de la duración", async (t) => {
  const { run } = source(t);
  const query = validate(
    "buscar_sesiones",
    { ciudad: "Madrid", fecha: q.date, pelicula: "Nubes" },
    false,
    Date.now(),
  );
  const result = sessions(
    query,
    await run(query),
    [{ ...site, localidad_nombre: "Madrid", distancia_km: 3 }],
    [],
  );
  assert.equal(result.sesiones.length, 1);
  const [row] = result.sesiones;
  assert.deepEqual([row.sala, row.inicio, row.duracion_min], ["Sala Borau", "2026-12-31T19:30:00+01:00", 85]);
  assert.deepEqual(
    [row.fuente_sesion, row.fuente_duracion, row.ficha_cine],
    [home, page + "bruma", page + "bruma"],
  );
  assert.ok(!row.entrada);
});

test("Cineteca rechaza sedes ajenas y contrasta dos salas a la misma hora con lecturas espaciadas", async (t) => {
  const { run, pages, urls, delays } = source(t);
  await assert.rejects(run({}, { ...site, id: 1 }));
  assert.deepEqual(urls, []);
  pages.set(home, index(card(), card(), card("luna", "Luna")));
  pages.set(page + "luna", detail("luna", "Luna", "Sala Plató"));
  assert.deepEqual(
    (await run()).map((r) => r.room),
    ["Sala Borau", "Sala Plató"],
  );
  assert.deepEqual(urls, [home, page + "bruma", page + "luna"]);
  assert.deepEqual(delays, [1000, 1000]);
});

test("Cineteca excluye charlas, socios, música y cancelaciones", async () => {
  assert.deepEqual(
    parse(
      index(
        card("foro", "Mesa redonda"),
        card("club", "Solo para socios"),
        card("voz", "Sesión de escucha"),
        card("baja", "Cancelado"),
        card().replace(duration, ""),
      ),
    ),
    [],
  );
  const [item] = parse(index(card()));
  for (const [a, b] of [
    ['"452":"Cine"', '"455":"Música"'],
    ["Ana Ruiz", "Solo socios"],
    ['"name":"Bruma', '"eventStatus":"https://schema.org/EventCancelled","name":"Bruma'],
  ]) {
    assert.deepEqual(await parseDetails(detail().replace(a, b), item, q), []);
  }
});

test("Cineteca rechaza enlaces ajenos y fechas incompletas", () => {
  for (const [a, b] of [
    ["/programacion/bruma", "//otro.es/x"],
    ["bruma", "../cine"],
    ["bruma", "cine?otro"],
    ["Jue-31 (19:30)", "Jue-31 (19:30"],
    ["Sáb-2 (20:00)", "Sáb-2 (26:00)"],
  ]) {
    assert.throws(() => parse(index(card().replaceAll(a, b))));
  }
});

test("Cineteca no mezcla fichas ni infiere horas a partir del intervalo", async () => {
  const [item] = parse(index(card()));
  for (const [a, b] of [
    ["28045", "28044"],
    ["Plaza de Legazpi", "Calle Otra"],
    ["Sala Borau", "Vestíbulo"],
    ["Sábado 2", "Domingo 2"],
    ["+0100", "+0200"],
    ["19:30 h", "19:31 h"],
    ["2027-01-02", "2028-01-02"],
    ["(85')", "(88')"],
    ["bruma", "otra"],
  ]) {
    await assert.rejects(parseDetails(detail().replaceAll(a, b), item, q));
  }
  item.slots[0][3] = "18:30";
  await assert.rejects(parseDetails(detail(), item, q));
});

test("Cineteca limita a cuatro fichas y conserva los pases verificados si falla una", async (t) => {
  const { pages, run, urls, notices } = source(t);
  const items = Array.from({ length: 5 }, (_, i) => ["x-" + i, "X " + i]);
  pages.set(home, index(...items.map(([slug, title]) => card(slug, title))));
  for (const [slug, title] of items) pages.set(page + slug, detail(slug, title));
  pages.set(page + "x-1", "<html>La ficha está incompleta</html>");
  assert.deepEqual(
    (await run()).map((r) => r.title),
    ["X 0", "X 2", "X 3"],
  );
  assert.equal(urls.length, 5);
  assert.match(notices.at(-1), /todas las fichas/);
});

test("Cineteca respeta la pausa de la fuente", async (t) => {
  const { pages, run, urls } = source(t);
  pages.set(home, index(card(), card("luna", "Luna")));
  pages.set(page + "bruma", new Response("", { status: 429, headers: { "Retry-After": "120" } }));
  await assert.rejects(run(), { retryAfter: 120 });
  assert.deepEqual(urls, [home, page + "bruma"]);
});

test("Cineteca descarta horas inexistentes y repetidas en Madrid", async () => {
  for (const [month, name, day, before, after] of [
    [3, "Marzo", 29, "+0100", "+0200"],
    [10, "Octubre", 25, "+0200", "+0100"],
  ]) {
    const base = "2026-" + String(month).padStart(2, "0") + "-";
    const html = detail()
      .replace("2026-12-31T19:30:00+0100", base + day + "T01:30:00" + before)
      .replace("2027-01-02T20:00:00+0100", base + (day + 1) + "T20:00:00" + after)
      .replace("Diciembre", name)
      .replace("Enero", name)
      .replace("Jueves 31", "Domingo " + day)
      .replace("Sábado 2", "Lunes " + (day + 1))
      .replace("19:30 h", "01:30 h");
    const [item] = parse(index(card()));
    item.slots = [
      [month, day, "dom", "01:30"],
      [month, day + 1, "lun", "20:00"],
    ];
    assert.equal((await parseDetails(html, item, q)).length, 2);
    item.slots[0][3] = "02:30";
    await assert.rejects(parseDetails(html.replaceAll("01:30", "02:30"), item, q));
  }
});
