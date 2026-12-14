// Páginas inventadas. La caché y las descargas se sustituyen en memoria.
import test from "node:test";
import assert from "node:assert/strict";
import { calendar } from "./consulta.mjs";
import { boundedCache } from "./fuentes.mjs";
import { vanDyck, parseFilm } from "./vandyck.mjs";

const root = "https://salamanca.cinesvandyck.com";
const area = ["Van Dyck", "Van Dyck 7_10"].map((nombre, i) => ({
  id: 17103630 + i,
  nombre,
  localidad_nombre: "Salamanca",
  codigo_postal: "37005",
}));
const q = { date: "2026-12-14", cal: calendar("37", Date.parse("2026-12-13T10:00:00Z")) };
const film = { title: "El faro azul", slug: "el-faro-azul" };
function index(items) {
  const cards = items.map(({ slug, title, release }) => {
    const date = release ? `<time class="hidden">${release}</time>` : "";
    return `<li><article><a class="group" href="/${slug}">
      <figcaption><h2>${title}</h2></figcaption>${date}</a></article></li>`;
  });
  return `<title>Cartelera - Cines Van Dyck Salamanca</title><main><ul class="collection">
 ${cards.join("")}</ul></main>`;
}
function page(item = film, versions = ["VOSE"]) {
  const cinema = {
    "@type": "MovieTheater",
    "@id": root + "#cinema",
    name: "Cines Van Dyck Salamanca",
    address: {
      addressLocality: "Salamanca",
      postalCode: "37005",
      streetAddress: "P.º del Dr. Torres Villarroel, 40",
    },
  };
  const url = root + "/" + item.slug;
  const ticket = (i) => "https://vandyck.admit-one.eu/?p=tickets&perfCode=" + (1000 + i);
  const event = versions
    .map((v, i) => ({
      "@type": "ScreeningEvent",
      startDate: "2026-12-14T20:10:00+01:00",
      location: { "@id": cinema["@id"] },
      workPresented: { "@id": url },
      offers: { availability: "https://schema.org/InStock", url: ticket(i) },
      ...(v === "VOSE"
        ? { subtitleLanguage: "Castellano", inLanguage: "Inglés" }
        : { inLanguage: "Castellano" }),
    }))
    .reverse();
  const data = {
    "@type": "Movie",
    "@id": url,
    url,
    name: item.title,
    datePublished: "2026-11-02",
    duration: "PT94M",
    event,
  };
  const links = versions
    .map(
      (v, i) =>
        `<a href="${ticket(i).replace("&", "&amp;")}" x-show="!isPast('20261214201000')"><time>20:10</time><small>${v}</small></a>`,
    )
    .join("");
  return `<h1>${item.title}</h1><script type="application/ld+json">${JSON.stringify({ "@graph": [cinema, data] })}</script>
 <dl><dt>Año</dt><dd>2025</dd><dt>Título original</dt><dd>Blue Lighthouse</dd></dl>
 <section class="performances-vert"><div><time>lunes 14 DIC 2026</time></div><div>${links}</div></section>`;
}
function mock(t, items = [film], render = page, latency = 0) {
  const calls = [],
    saved = new Map();
  let now = Date.now();
  t.mock.method(Date, "now", () => now);
  t.mock.method(globalThis, "setTimeout", (fn, delay) => {
    now += delay;
    fn();
  });
  t.mock.method(globalThis, "fetch", async (url) => {
    now += latency;
    calls.push(url);
    const item = items.find((x) => url === root + "/" + x.slug);
    assert(url === root + "/cartelera" || item);
    return new Response(item ? render(item) : index(items), { headers: { "Content-Type": "text/html" } });
  });
  const cache = async (label, ttl, load) => {
    if (!saved.has(label)) saved.set(label, structuredClone(await load()));
    return structuredClone(saved.get(label));
  };
  return { calls, saved, cache };
}
test("recupera un título ausente de las dos fichas, sin heredar entradas o salas ajenas", async (t) => {
  const { cache, calls } = mock(t);
  const other = { id: 77, title: film.title, ticket: "externa", room: "7" };
  const nextDay = { id: area[0].id, date: "2026-12-15", title: film.title, ticket: "otro día" };
  const rows = await vanDyck([other, nextDay], area, q, cache, []);
  assert.equal(rows.length, 3);
  assert(rows.includes(other) && rows.includes(nextDay));
  const x = rows[2];
  assert.deepEqual(
    [x.title, x.film, x.version, x.hour, x.minutes, x.year, x.original],
    [film.title, 8221418795691504, "VOSE", "20:10", 94, 2025, "Blue Lighthouse"],
  );
  assert(x.checked && x.source === root + "/" + film.slug);
  assert(!x.ticket && !x.room && !x.refs);
  const existing = { id: area[0].id, film: 12, title: "Otra película", hour: "20:10", ticket: "otro pase" };
  const more = await vanDyck([existing], area, q, cache, []);
  assert.equal(more.length, 2);
  assert.equal(more[1].film, x.film);
  assert.equal(calls.length, 2);
});
test("la versión de cada pase simultáneo se contrasta con su código sin guardar enlaces de venta", async (t) => {
  const { cache, saved } = mock(t, [film], (x) => page(x, ["DOBLADA", "VOSE"]));
  const results = await vanDyck([], area, q, cache, []);
  assert.deepEqual(results.map((x) => x.version).sort(), ["Doblada", "VOSE"]);
  assert(results.every((x) => !x.ticket));
  assert(!JSON.stringify([...saved]).includes("perfCode"));
  for (const [a, b] of [
    ["perfCode=1000", "perfCode=2000"],
    ["37005", "37008"],
    ["lunes 14", "domingo 13"],
    ["14201000", "14202000"],
    ["<small>VOSE", "<small>Doblada"],
  ])
    assert.throws(() => parseFilm(page().replace(a, b), film.slug, "el faro azul", q), a);
});
test("horario agotado o de otra fecha no añade un pase", async (t) => {
  const { cache, calls } = mock(t, [film], (x) => page(x).replace("InStock", "SoldOut"));
  assert.deepEqual(await vanDyck([], area, q, cache, []), []);
  assert.deepEqual(await vanDyck([], area, { ...q, date: "2026-12-15" }, cache, []), []);
  assert.equal(calls.length, 2);
});
test("en frío caben el índice y 19 fichas, incluido un preestreno, con margen para otras fuentes", async (t) => {
  const items = [
    { ...film, release: "12/01/2027" },
    ...Array.from({ length: 18 }, (_, i) => ({ slug: "ensayo-" + i, title: "Ensayo " + i })),
  ];
  const { cache, calls, saved } = mock(t, items, (item) =>
    item.release ? page(item).replace("2026-11-02", "2027-01-12") : page(item),
  );
  const notices = [],
    shared = boundedCache(cache),
    start = Date.now();
  const rows = await vanDyck([], area, q, shared, notices);
  assert.deepEqual(notices, []);
  assert.equal(rows.length, 19);
  assert.equal(rows.at(-1).title, film.title);
  assert.equal(calls.at(-1), root + "/" + film.slug);
  assert.equal(calls.length, 20);
  assert.equal(Date.now() - start, 19000);
  assert.equal(shared.remaining(), 18);
  assert.equal(saved.size, 5);
  const warm = boundedCache(cache, 5);
  assert.deepEqual(await vanDyck([], area, q, warm, notices), rows);
  assert.deepEqual(notices, []);
  assert.equal(calls.length, 20);
  assert.equal(warm.remaining(), 0);
});
test("se prioriza el título y el filtro no contamina el resultado general", async (t) => {
  const items = [
    ...Array.from({ length: 20 }, (_, i) => ({ slug: "ensayo-" + i, title: "Ensayo " + i })),
    film,
  ];
  const { cache, calls, saved } = mock(t, items);
  const filtered = await vanDyck([], area, { ...q, pelicula: "FÁRO AZUL" }, boundedCache(cache, 40), []);
  assert.equal(filtered.length, 1);
  assert.deepEqual(calls, [root + "/cartelera", root + "/" + film.slug]);
  assert(
    !JSON.stringify([...saved.keys()])
      .toLowerCase()
      .includes("faro"),
  );
  const notices = [],
    before = calls.length;
  const first = await vanDyck([], area, q, boundedCache(cache, 40), notices);
  assert.equal(calls.length - before, 19);
  assert.equal(first.length, 19);
  assert.match(notices.join(" "), /parcial/);
  const remaining = [];
  const second = await vanDyck([], area, q, boundedCache(cache, 40), remaining);
  assert.deepEqual(remaining, []);
  assert.equal(calls.length - before, items.length);
  assert.equal(second.length, items.length);
  assert.equal(new Set(second.map((x) => x.title)).size, items.length);
});
test("un fragmento del título original solo contrasta la película buscada", async (t) => {
  const other = { id: area[0].id, film: 86, title: "Otro título", hour: "20:10", year: 2026 };
  const requested = { ...other, film: 14, title: film.title, original: "Blue Lighthouse" };
  const { cache, calls } = mock(t, [film, { title: other.title, slug: "otro-titulo" }]);
  const notices = [];
  const rows = await vanDyck(
    [requested, other],
    area,
    { ...q, pelicula: "LÍGHT" },
    boundedCache(cache, 6),
    notices,
  );
  assert.deepEqual(notices, []);
  assert.deepEqual(calls, [root + "/cartelera", root + "/" + film.slug]);
  assert.equal(rows.length, 2);
  assert(rows.includes(other));
  assert.equal(rows.find((x) => x.film === requested.film).source, root + "/" + film.slug);
});
test("una ficha ilegible no congela media hora los otros pases de la tanda", async (t) => {
  const { cache } = mock(t, [film, { slug: "otra", title: "Otra" }], (item) =>
    item.slug === "otra" ? "<main></main>" : page(item),
  );
  const lifetimes = [],
    notices = [];
  const tracked = async (label, ttl, load) => {
    const value = await cache(label, ttl, load);
    if (label.startsWith("vandyck-fichas")) lifetimes.push(typeof ttl === "function" ? ttl(value) : ttl);
    return value;
  };
  const rows = await vanDyck([], area, q, tracked, notices);
  assert.equal(rows.length, 1);
  assert.match(notices.join(" "), /parcial/);
  assert.deepEqual(lifetimes, [30]);
});
test("el límite durante un grupo conserva lo verificado y no cachea una cartelera parcial", async (t) => {
  const { cache, calls, saved } = mock(t, [film, { slug: "otro", title: "Otro" }]);
  const notices = [];
  const start = Date.now();
  const rows = await vanDyck([], area, q, boundedCache(cache, 6), notices);
  assert.equal(rows.length, 1);
  assert.equal(calls.length, 2);
  assert.equal(Date.now() - start, 1000);
  assert.equal(saved.size, 1);
  assert.match(notices.join(" "), /parcial/);
  const fresh = await vanDyck([], area, q, boundedCache(cache, 8), []);
  assert.equal(fresh.length, 2);
  assert.equal(saved.size, 2);
});
test("una fuente lenta no prolonga el plazo ni impide completar la cartelera al reintentar", async (t) => {
  const items = Array.from({ length: 19 }, (_, i) => ({ slug: "ensayo-" + i, title: "Ensayo " + i }));
  const { cache, calls, saved } = mock(t, items, page, 1500);
  const notices = [],
    start = Date.now();
  const rows = await vanDyck([], area, q, boundedCache(cache), notices);
  assert.equal(rows.length, 14);
  assert.equal(calls.length, 15);
  assert.equal(saved.size, 3); // Índice y dos grupos completos.
  assert.equal(notices.length, 1);
  assert.match(notices[0], /parcial/);
  assert(Date.now() - start < 28500);
  const retryNotices = [];
  const retry = await vanDyck([], area, q, boundedCache(cache), retryNotices);
  assert.deepEqual(retryNotices, []);
  assert.equal(retry.length, items.length);
  assert.equal(saved.size, 5);
});
test("no se completa una sede distinta ni se clasifican estrenos por la portada", async (t) => {
  const { cache, calls } = mock(t);
  for (const venues of [
    [area[0]],
    [...area, area[1]],
    [area[0], { ...area[1], nombre: "Otro" }],
    [area[0], { ...area[1], codigo_postal: "09001" }],
  ])
    assert.deepEqual(await vanDyck([], venues, q, cache, []), []);
  assert.deepEqual(await vanDyck([], area, { ...q, estrenos: true }, cache, []), []);
  assert.deepEqual(calls, []);
});
