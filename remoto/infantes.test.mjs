import assert from "node:assert/strict";
import test from "node:test";
import { infantes, parseFilm, parseIndex } from "./infantes.mjs";
import { sessions, validate } from "./consulta.mjs";

const root = "https://www.cines7infantes.com";
const venue = {
  id: 16940461,
  nombre: "Cines 7 infantes",
  localidad_nombre: "Logroño",
  codigo_postal: "26007",
  direccion: "Calle Siete Infantes de Lara, 19",
  distancia_km: 2,
};
const day = "2026-12-15";
const first = { title: "El tren del norte", slug: "el-tren-del-norte", vose: true };
const second = { title: "Una isla", slug: "una-isla", vose: false };
const row = {
  id: venue.id,
  title: first.title,
  film: 87,
  year: 2026,
  minutes: 99,
  hour: "19:15",
  version: "VOSE",
  room: "9",
  ticket: "solo-vose",
};
const q = (extra = {}) =>
  validate(
    "buscar_sesiones",
    { ciudad: "Logroño", fecha: day, ...extra },
    false,
    Date.parse("2026-12-14T12:00:00Z"),
  );

function graph(node) {
  const theater = {
    "@type": "MovieTheater",
    "@id": root + "#cinema",
    name: "Cines 7infantes",
    address: {
      streetAddress: "C. Siete Infantes de Lara, 19",
      postalCode: "26007",
      addressLocality: "La Rioja",
    },
  };
  return '<script type="application/ld+json">' + JSON.stringify({ "@graph": [theater, node] }) + "</script>";
}
function film({ title, slug }) {
  const url = root + "/" + slug;
  return { "@type": "Movie", "@id": url, url, name: title };
}
function index(items) {
  const list = items.map((x) => ({ "@type": "ListItem", item: film(x) }));
  const links = items
    .map(
      (x) =>
        `<a href="/${x.slug}" class="movie group" x-show="!filtering &amp;&amp; isVisible(&#039;${x.day ?? day}&#039;,showcase,coming_soon,vose)" title="${x.title}" data-vose="${Number(!!x.vose)}"><figure><figcaption><h2>${x.title}</h2></figcaption></figure></a>`,
    )
    .join("");
  return (
    "<title>Cines 7infantes</title>" +
    graph({ "@type": "ItemList", itemListElement: list }) +
    '<main><div class="main-grid-posters">' +
    links +
    "</div></main>"
  );
}
function page(item) {
  const movie = film(item);
  const links = [],
    events = [];
  const shows = item.vose
    ? [
        ["19:15", "DOBLADA"],
        ["19:15", "VOSE (Inglés)"],
      ]
    : [
        ["19:15", ""],
        ["21:45", "DOBLADA"],
      ];
  for (const [i, [hour, version]] of shows.entries()) {
    const ticket = "https://cines7infantes.admit-one.eu/?p=tickets&perfCode=" + i + "&lang=ESP";
    links.push(
      `<a href="${ticket.replaceAll("&", "&amp;")}" x-show="!isPast(&#039;20261215${hour.replace(":", "")}00&#039;)"><time>${hour}</time><small>${version}</small></a>`,
    );
    events.unshift({
      "@type": "ScreeningEvent",
      location: { "@id": root + "#cinema" },
      workPresented: { "@id": movie.url },
      startDate: day + "T" + hour + ":00+01:00",
      offers: { url: ticket, availability: "https://schema.org/InStock" },
      subtitleLanguage: version.startsWith("VOSE") ? "Castellano" : undefined,
    });
  }
  return (
    graph({ ...movie, datePublished: "2026-12-18", duration: "PT117M", event: events }) +
    `<meta property="og:url" content="${movie.url}"><h1>${item.title}</h1>
    <dl><dt>Año</dt><dd>2026</dd><dt>Duración</dt><dd>117 min.</dd></dl>
    <section class="performances-vert"><div><time><span>martes</span><strong>15 DIC</strong><small>2026</small></time></div><div>${links.join("")}</div></section>`
  );
}
let epoch = Date.parse("2026-12-14T12:00:00Z");
function fixture(t, items = [first, second]) {
  const saved = new Map(),
    calls = [];
  const pages = new Map([[root + "/", index(items)], ...items.map((x) => [root + "/" + x.slug, page(x)])]);
  let now = (epoch += 86400000);
  let operations = 0;
  t.mock.method(Date, "now", () => now);
  t.mock.method(globalThis, "setTimeout", (cb, ms) => {
    now += ms;
    cb();
  });
  t.mock.method(globalThis, "fetch", async (url, options) => {
    operations++;
    calls.push({ url, now });
    assert.equal(options.method, "GET");
    assert(pages.has(url));
    const value = pages.get(url);
    return value instanceof Response
      ? value
      : new Response(value, { headers: { "Content-Type": "text/html" } });
  });
  async function cached(label, ttl, load) {
    operations++;
    assert.equal(ttl, 1800);
    if (!saved.has(label)) {
      const value = await load();
      saved.set(label, structuredClone(value));
      operations++;
    }
    return structuredClone(saved.get(label));
  }
  return { calls, pages, cached, saved, operations: () => operations, time: () => now };
}

test("7 Infantes comprueba identidad, fecha y versión por el identificador de taquilla, sin conservarlo", async () => {
  const [item] = parseIndex(index([first]));
  const film = await parseFilm(page(first), item);
  assert.deepEqual(
    film.events.map((e) => e.version),
    ["VOSE", "Doblada"],
  );
  assert(!JSON.stringify(film).includes("perfCode"));
  for (const [a, b] of [
    ["martes", "lunes"],
    ["26007", "20000"],
    ["20261215191500", "20261215193000"],
    ["+01:00", "+02:00"],
    ["117 min.", "118 min."],
    ["<h1>El", "<h1>Otro"],
    ["perfCode=1", "perfCode=2"],
    ["Castellano", "Francés"],
    ["admit-one.eu", "example.invalid"],
  ])
    await assert.rejects(parseFilm(page(first).replace(a, b), item));
  assert.equal((await parseFilm(page(first).replaceAll("InStock", "SoldOut"), item)).events.length, 0);
  for (const slug of ["//mal.invalid", "../otra", "x?token=1", "https://mal.invalid/"])
    assert.throws(() => parseIndex(index([{ ...first, slug }])));
});

test("7 Infantes añade las películas ausentes y conserva la entrada solo en la versión exacta", async (t) => {
  const f = fixture(t);
  const rows = [row],
    notices = [];
  assert(await infantes(rows, [venue], q(), f.cached, notices));
  assert.equal(rows.length, 4);
  const pair = rows.filter((x) => x.title === first.title);
  assert.deepEqual(
    pair.map((x) => [x.version, x.film, x.ticket]),
    [
      ["VOSE", 87, row.ticket],
      ["Doblada", 87, undefined],
    ],
  );
  assert(pair.every((x) => x.minutes === 117 && x.source === root + "/" + first.slug && x.checked));
  assert(!pair[1].room);
  const other = rows.filter((x) => x.title === second.title);
  assert.equal(other.length, 2);
  assert(
    other[0].film > 8000000000000000 && other[0].film === other[1].film && other.every((x) => !x.ticket),
  );
  assert.equal(sessions(q({ formato: "VOSE" }), rows, [venue], []).total_encontrado, 1);
  assert.equal(sessions(q({ formato: "Doblada" }), rows, [venue], []).total_encontrado, 2);
  assert.equal(row.minutes, 99);
  assert.equal(f.calls[1].url, root + "/" + second.slug);
  const raw = JSON.stringify([...f.saved]);
  assert(!raw.includes("perfCode") && !raw.includes(row.ticket));
  const unclear = [{ ...row, version: "" }];
  assert(await infantes(unclear, [venue], q({ pelicula: "filtro privado inventado" }), f.cached, []));
  assert.equal(unclear.length, 4);
  assert(unclear.every((x) => !x.ticket && !x.room));
  assert.equal(JSON.stringify([...f.saved]), raw);
});

test("7 Infantes no consulta otra sede, estrenos ni fichas de otro día", async (t) => {
  const f = fixture(t, [{ ...first, day: "2026-12-16" }]);
  for (const changes of [
    { id: 1 },
    { codigo_postal: "08001" },
    { nombre: "Otro" },
    { direccion: "Otra" },
    { localidad_nombre: "León" },
  ]) {
    assert.equal(await infantes([], [{ ...venue, ...changes }], q(), f.cached, []), false);
  }
  assert.equal(await infantes([], [venue, venue], q(), f.cached, []), false);
  assert.equal(await infantes([], [venue], { ...q(), estrenos: true }, f.cached, []), false);
  assert.equal(f.calls.length, 0);
  assert.equal(await infantes([], [venue], q(), f.cached, []), false);
  assert.equal(f.calls.length, 1);
});

test("7 Infantes limita solicitudes y no vuelve a pedir ni esperar fichas ya guardadas", async (t) => {
  const items = Array.from({ length: 14 }, (_, i) => ({ slug: "cuento-" + i, title: "Cuento " + i }));
  const f = fixture(t, items);
  const rows = [];
  const start = f.time();
  assert(await infantes(rows, [venue], q(), f.cached, []));
  assert.equal(rows.length, 28);
  assert.equal(f.calls.length, 15);
  assert.equal(f.operations(), 25);
  assert(f.calls.slice(1).every((c, i) => c.now - f.calls[i].now >= 1000));
  const end = f.time();
  assert(end - start < 25000);
  assert(await infantes([], [venue], q(), f.cached, []));
  assert.equal(f.operations(), 30);
  assert.equal(f.calls.length, 15);
  assert.equal(f.time(), end);
});

test("7 Infantes mantiene datos ya contrastados al agotarse el presupuesto", async (t) => {
  const items = Array.from({ length: 28 }, (_, i) => ({ slug: "viaje-" + i, title: "Viaje " + i }));
  const f = fixture(t, items);
  const rows = [],
    notices = [];
  assert(await infantes(rows, [venue], q(), f.cached, notices));
  assert(f.calls.length <= 25 && f.operations() <= 26);
  assert(rows.length && rows.length < 56);
  assert(notices.some((s) => s.includes("parcial")));
});

test("7 Infantes conserva las otras fichas si el formato de una cambia", async (t) => {
  const f = fixture(t);
  f.pages.set(root + "/" + second.slug, "<html></html>");
  const rows = [],
    notes = [];
  assert(await infantes(rows, [venue], q(), f.cached, notes));
  assert.equal(rows.length, 2);
  assert(rows.every((x) => x.title === first.title));
  assert(notes.some((s) => s.includes("parcial")));
});

test("7 Infantes detiene la lectura del dominio durante Retry-After", async (t) => {
  const f = fixture(t);
  f.pages.set(root + "/" + second.slug, new Response("", { status: 429, headers: { "Retry-After": "900" } }));
  const rows = [row],
    notes = [];
  for (let n = 0; n < 2; n++) assert.equal(await infantes(rows, [venue], q(), f.cached, notes), false);
  assert.equal(f.calls.length, 2);
  assert.deepEqual(rows, [row]);
  assert(notes.some((s) => s.includes("parcial")));
});
