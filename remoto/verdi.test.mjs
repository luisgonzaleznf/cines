import assert from "node:assert/strict";
import test from "node:test";
import { parseVerdi, parseVerdiIndex, parseVerdiCard, verdi } from "./verdi.mjs";
import { sessions, validate } from "./consulta.mjs";

const url = "https://madrid.cines-verdi.com/la-bola-negra";
const profile = { title: "La bola negra", year: 2026, url };
const cinema = {
  id: 16988770,
  nombre: "Cines Verdi Madrid",
  localidad_nombre: "Madrid",
  codigo_postal: "28015",
  direccion: "Bravo Murillo 28",
};
const body = `<meta property="og:url" content="${url}"><meta property="og:site_name" content="Cinemes Verdi Madrid">
<h1>La bola negra</h1><dt>Año</dt><dd>2026</dd><dt>Duración</dt><dd>159 min.</dd>
<section class="performances-vert"><div><time><span>martes</span><strong>15 DIC</strong><small>2026</small></time></div><div><a href="https://verdimadrid.admit-one.eu/seats/1/" x-show="!isPast(&#039;20261215222000&#039;)"><time>22:20</time><small>V.O. SUB. INGLÉS</small></a></div></section>`;
const q = { date: "2026-12-15" };
const row = {
  id: cinema.id,
  title: profile.title,
  film: 9935,
  year: 2026,
  hour: "20:20",
  ticket: "otra-sesion",
  room: "1",
};
test("Verdi contrasta día, título, año, subtítulos y hora de venta con la hora visible", async () => {
  const parsed = parseVerdi(body, profile);
  for (const [a, b] of [
    ["martes", "lunes"],
    ["22:20", "18:00"],
    ["20261215", "20261216"],
    ["15 DIC", "17 DIC"],
    ["<h1>La", "<h1>Otra"],
    ["Madrid", "Barcelona"],
    ["<dd>2026", "<dd>1950"],
  ])
    assert.throws(() => parseVerdi(body.replace(a, b), profile));
  const rows = [row];
  assert(await verdi(rows, [cinema], q, async (name) => (name.endsWith("portada") ? [] : parsed), []));
  assert.equal(rows[0].hour, "22:20");
  assert.equal(rows[0].minutes, 159);
  assert.equal(rows[0].version, "V.O. SUB. INGLÉS");
  assert.equal(rows[0].source, url);
  assert(!rows[0].ticket && !rows[0].room);
  assert.equal(row.hour, "20:20");
});
test("no corregir datos de otra sala o de una sesión ambigua", async () => {
  const parsed = parseVerdi(body, profile);
  for (const [venues, rows] of [
    [[{ ...cinema, codigo_postal: "08001" }], [row]],
    [[cinema], [row, row]],
    [[cinema], [{ ...row, year: 1960 }]],
  ]) {
    assert.equal(
      await verdi(rows, venues, q, async (name) => (name.endsWith("portada") ? [] : parsed), []),
      false,
    );
    assert.equal(rows[0].hour, "20:20");
  }
  const rows = [row];
  assert.equal(
    await verdi(
      rows,
      [cinema],
      { date: "2026-12-16" },
      async (name) => (name.endsWith("portada") ? [] : parsed),
      [],
    ),
    false,
  );
  assert(rows[0].unverified);
});

const root = "https://madrid.cines-verdi.com";
const nowShowing = { title: "La casa", slug: "la-casa" };
const date = "2026-12-17";
function poster(items) {
  const links = items
    .map(
      (x) =>
        `<li><article><a href="/${x.slug}" class="group"><figure><figcaption><h2>${x.title}</h2></figcaption></figure></a></article></li>`,
    )
    .join("");
  return (
    '<title>Cartelera - Cinemes Verdi Madrid</title><main><ul class="collection">' + links + "</ul></main>"
  );
}
function detail(
  item,
  version = "V.O. SUB. CASTELLANO",
  { hour = "18:00", minutes = 107, year = 2026, release = "2026-11-20" } = {},
) {
  const url = root + "/" + item.slug;
  const theater = {
    "@type": "MovieTheater",
    "@id": root + "#cinema",
    name: "Cinemes Verdi Madrid",
    address: { postalCode: "28015", addressLocality: "Madrid", streetAddress: "C/ Bravo Murillo, 28" },
  };
  const link = "https://verdimadrid.admit-one.eu/seats/1234/";
  const event = {
    "@type": "ScreeningEvent",
    startDate: date + "T" + hour + ":00+01:00",
    workPresented: { "@id": url },
    location: { "@id": theater["@id"] },
    offers: { url: link, availability: "https://schema.org/InStock" },
  };
  if (version === "V.O. SUB. CASTELLANO") event.subtitleLanguage = "Castellano";
  const film = {
    "@type": "Movie",
    "@id": url,
    url,
    name: item.title,
    datePublished: release,
    duration: "PT" + minutes + "M",
    event: [event],
  };
  return `<script type="application/ld+json">${JSON.stringify({ "@graph": [theater, film] })}</script>
    <meta property="og:url" content="${url}"><h1>${item.title}</h1>
    <dl><dt>Año</dt><dd>${year}</dd><dt>Duración</dt><dd>${minutes} min.</dd><dt>Título original</dt><dd>${item.title}</dd></dl>
    <section class="performances-vert"><div><time><span>jueves</span><strong>17 DIC</strong><small>2026</small></time></div><div><a href="${link}" x-show="!isPast(&#039;20261217${hour.replace(":", "")}00&#039;)"><time>${hour}</time><small>${version}</small></a></div></section>`;
}

test("El programa doble de Verdi no hereda duración, año ni estreno del primer corto", async () => {
  const item = { title: "El chico", slug: "el-chico-los-naufragos-del-destino" };
  const [full] = parseVerdiIndex(poster([item]));
  const name = "El chico + Los náufragos del destino";
  const page = detail({ ...item, slug: "el-chico" }, "SIN DIÁLOGOS").replace(
    "<h1>El chico</h1>",
    "<h1>" + name + "</h1>",
  );
  const film = await parseVerdiCard(page, full);
  assert.deepEqual(
    [film.title, film.minutes, film.year, film.release, film.events[0].version, film.source],
    [name, 0, 0, "", "Sin diálogos", root + "/" + item.slug],
  );
  for (const bad of [page.replace(name, "El chico"), page.replaceAll("/el-chico", "/otrapelicula")])
    await assert.rejects(parseVerdiCard(bad, full));
});

test("La ficha dinámica de Verdi distingue idioma, fecha, película y ubicación", async () => {
  const [item] = parseVerdiIndex(poster([nowShowing]));
  for (const [lang, expected] of [
    ["V.O. SUB. CASTELLANO", "V.O.S.E."],
    ["CASTELLANO", "Castellano"],
    ["V.O. SUB. INGLÉS", "V.O. SUB. INGLÉS"],
  ]) {
    const movie = await parseVerdiCard(detail(item, lang), item);
    assert.equal(movie.events[0].version, expected);
    assert(!JSON.stringify(movie).includes("admit-one"));
  }
  for (const [old, value] of [
    ["Madrid", "Barcelona"],
    ["28015", "08001"],
    ["madrid.cines-verdi.com", "barcelona.cines-verdi.com"],
    ["verdimadrid.admit-one.eu", "verdibarcelona.admit-one.eu"],
    ["jueves", "lunes"],
    ["Castellano", "Inglés"],
    ["18:00:00+01:00", "18:00:00+02:00"],
    ["20261217180000", "20261217190000"],
  ])
    await assert.rejects(parseVerdiCard(detail(item).replace(old, value), item));
  assert.throws(() => parseVerdiIndex(poster([item]).replace("Madrid", "Barcelona")));
  assert.throws(() => parseVerdiIndex(poster([{ ...item, slug: "//otra.invalid" }])));
  assert.deepEqual(parseVerdiIndex(poster([item, item])), []);
});

test("Verdi amplía la programación al pedir una sala inequívoca o una película", async () => {
  const movie = await parseVerdiCard(detail(nowShowing), nowShowing);
  const names = [];
  const cached = async (name) => {
    names.push(name);
    return name.endsWith("portada") ? [nowShowing] : [movie];
  };
  const elsewhere = { ...cinema, id: 15 };
  const unknown = { ...row, film: 93, title: "Otra película" };
  for (const [rows, venues] of [
    [[{ ...unknown, id: 15 }], [cinema, elsewhere]],
    [[], [{ ...cinema, localidad_nombre: "Barcelona" }]],
    [[], [cinema, cinema]],
  ])
    assert.equal(await verdi(rows, venues, { date }, cached, []), false);
  assert.equal(names.length, 0);
  const rows = [];
  assert(await verdi(rows, [cinema], { date }, cached, []));
  assert.equal(names.length, 2);
  assert.equal(rows.length, 1);
  assert(!rows[0].ticket && !rows[0].room && rows[0].source === root + "/la-casa");
  const mixed = [unknown];
  assert(await verdi(mixed, [cinema, elsewhere], { date, pelicula: nowShowing.title }, cached, []));
  assert.equal(mixed.length, 2);
  assert.equal(mixed[0].ticket, row.ticket);
  assert(!mixed[1].ticket);
  const partial = [];
  assert(await verdi(partial, [cinema], { date, pelicula: "casa" }, cached, []));
  assert.equal(partial.length, 1);
  assert(!partial[0].ticket);
  assert.equal(await verdi(partial, [cinema], { date, pelicula: "casa" }, cached, []), false);
  assert.equal(partial.length, 1);
  assert.equal(names.length, 6);
  const incomplete = [unknown];
  const other = { title: unknown.title, slug: "otra" };
  const added = await parseVerdiCard(detail(other), other);
  const loadMissing = async (name) => {
    names.push(name);
    return name.endsWith("portada") ? [nowShowing, other] : [movie, added];
  };
  assert(await verdi(incomplete, [cinema], { date }, loadMissing, []));
  assert.equal(names.length, 8);
  assert.deepEqual(
    incomplete.map((r) => r.title),
    [unknown.title, nowShowing.title, unknown.title],
  );
  assert.equal(incomplete[0].ticket, row.ticket);
  assert.equal(incomplete[2].film, unknown.film);
  assert.equal(incomplete[2].hour, "18:00");
  assert(!incomplete[2].ticket);
  assert(names.every((n) => !n.includes("La casa") && !n.includes("la-casa")));
});

test("la película ya anunciada usa la duración del cine y respeta el límite de vuelta", async () => {
  const film = { title: "Ahora los suegros son ellos", slug: "ahora-los-suegros-son-ellos" };
  const movie = await parseVerdiCard(detail(film, undefined, { minutes: 106, hour: "16:00" }), film);
  const raw = { ...row, film: 11662, title: film.title, hour: "16:00", minutes: 90, version: "V.O.S.E." };
  const rows = [raw];
  const places = [cinema, { ...cinema, id: 1 }];
  const names = [];
  const cached = async (name) => {
    names.push(name);
    return name.endsWith("portada") ? [film, nowShowing] : [movie];
  };
  assert.equal(await verdi(rows, places, { date }, cached, []), false);
  assert.equal(names.length, 0);
  assert(await verdi(rows, places, { date, pelicula: "suegros" }, cached, []));
  assert.equal(names.length, 2);
  assert.equal(raw.minutes, 90);
  assert.equal(rows[0].minutes, 106);
  const now = Date.parse("2026-12-14T11:00:00+01:00");
  const run = (args) =>
    sessions(
      validate("plan_movie", { ciudad: "Madrid", fecha: date, ida: 0, vuelta: 0, ...args }, false, now),
      rows,
      [{ ...cinema, distancia_km: 2.2 }],
      [],
    );
  const [show] = run({}).sesiones;
  assert.equal(show.fuente_duracion, movie.source);
  assert.equal(show.fin_estimado, date + "T18:01:00+01:00");
  assert.equal(show.entrada, raw.ticket);
  assert.equal(run({ antes_de: "18:00" }).total_encontrado, 0);
});

test("solo concilia los años de estreno y producción de las fichas comprobadas", async () => {
  const meditar = { title: "Meditar", slug: "meditar" },
    primavera = { title: "Primavera", slug: "primavera" };
  const a = await parseVerdiCard(
    detail(meditar, "CASTELLANO", { hour: "11:30", year: 2025, minutes: 83, release: "2026-12-11" }),
    meditar,
  );
  const b = await parseVerdiCard(
    detail(primavera, undefined, { hour: "11:30", year: 2025, minutes: 110, release: "2026-12-04" }),
    primavera,
  );
  const load = async (name) => (name.endsWith("portada") ? [meditar, primavera] : [a, b]);
  const first = {
    ...row,
    film: 11861,
    title: "Meditar",
    version: "",
    minutes: 83,
    hour: "11:30",
    release: "2026-12-11",
  };
  const second = {
    ...first,
    film: 11672,
    title: "Primavera",
    version: "V.O.S.E.",
    minutes: 111,
    release: "2026-06-25",
    ticket: "",
  };
  const rows = [first, second],
    notes = [];
  assert(await verdi(rows, [cinema], { date }, load, notes));
  assert.deepEqual(
    rows.map((r) => [r.film, r.year, r.minutes, r.version]),
    [
      [11861, 2025, 83, "Castellano"],
      [11672, 2025, 110, "V.O.S.E."],
    ],
  );
  assert.equal(rows[0].ticket, first.ticket);
  assert.equal(rows[1].duration_source, b.source);
  assert.equal(first.year, 2026);
  assert(!notes.some((s) => s.includes("Años distintos")));
  const only = async (name) => (name.endsWith("portada") ? [meditar] : [a]);
  for (const diff of [{ film: 2 }, { release: "2026-06-01" }, { original: "Otro" }, { year: 1986 }]) {
    const other = [{ ...first, ...diff }],
      notices = [];
    await verdi(other, [cinema], { date, pelicula: "meditar" }, only, notices);
    assert(!other[0].ticket);
    assert.notEqual(other[0].film, diff.film ?? 11861);
    assert(notices.some((s) => s.includes("Años distintos")));
  }
});

test("Verdi limita el arranque en frío y completa el resto desde caché sin perder pases", async (t) => {
  const cards = Array.from({ length: 19 }, (_, i) => ({ title: "Viaje " + i, slug: "viaje-" + i }));
  const html = new Map([
    [root + "/cartelera", poster(cards)],
    ...cards.map((x) => [root + "/" + x.slug, detail(x)]),
  ]);
  const memory = new Map(),
    calls = [];
  let now = Date.parse("2026-12-14T12:00:00Z");
  t.mock.method(Date, "now", () => now);
  t.mock.method(globalThis, "setTimeout", (done, ms) => {
    now += ms;
    done();
  });
  let operations = 0;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    operations++;
    assert.equal(options.method, "GET");
    assert(html.has(url));
    calls.push({ url, now });
    return new Response(html.get(url), { headers: { "Content-Type": "text/html" } });
  });
  async function cached(label, ttl, load) {
    operations++;
    if (!memory.has(label)) {
      const data = await load();
      memory.set(label, structuredClone(data));
      operations++;
    }
    return structuredClone(memory.get(label));
  }
  for (const [expected, budget] of [
    [12, 19],
    [19, 19],
    [19, 5],
  ]) {
    const rows = [],
      notices = [];
    operations = 0;
    assert(await verdi(rows, [cinema, { ...cinema, id: 55 }], { date }, cached, notices));
    assert.equal(rows.length, expected);
    assert.equal(
      notices.some((s) => s.includes("parcial")),
      expected < 19,
    );
    assert(operations <= budget);
    assert(rows.every((x) => !x.ticket && x.id === cinema.id));
  }
  assert.equal(calls.length, 20);
  assert(calls.slice(1).every((c, i) => c.now - calls[i].now >= 1000));
  assert(!JSON.stringify([...memory]).includes("admit-one"));
});
