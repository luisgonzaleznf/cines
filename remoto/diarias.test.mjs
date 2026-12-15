// Páginas sintéticas. Las pruebas no consultan fuentes externas.
import assert from "node:assert/strict";
import test from "node:test";

import { calendar, sessions, validate } from "./consulta.mjs";
import { diarias, parseDaily } from "./diarias.mjs";
const now = Date.parse("2027-12-31T07:00:00Z");
const cal = calendar("31", now);
const day = "2028-01-01";
const q = { cal, date: day };
const GOLEM = {
  id: 17097802,
  nombre: "Golem Yamaguchi",
  localidad_nombre: "Pamplona",
  direccion: "Plaza Yamaguchi, 9 bajo",
  codigo_postal: "31008",
};
const NUMAX = {
  id: 16746220,
  nombre: "Numax",
  localidad_nombre: "Santiago de Compostela",
  direccion: "Concepción Arenal, 9, Baixo",
  codigo_postal: "15702",
};
const CRISTAL = {
  id: 689,
  nombre: "Cines Cristal",
  localidad_nombre: "Lugo",
  direccion: "Calle Monteros Río, 25-27",
  codigo_postal: "27002",
};
const G_URL = "https://www.golem.es/golem/golem-yamaguchi/20280101";
const N_URL = "https://www.numax.org/cinema?locale=es";
const C_URL = "https://www.cristalcines.com/peliculas/cartelera";
const G_PAGE = `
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
<script><a class="horaXXXL">12:00</a></script>`;
function golemCard(title, poster, code) {
  const path = "/golem/pelicula/" + title.replaceAll(" ", "-");
  return `<td bgcolor="#ffffff">
    <a href="${path}" class="txtNegXXL">${title}</a>
    <a href="${path}"><img src="/golem/carteles/2026/${poster}.jpg"></a>
    <a href="/golem/urlcheck.php?idCine=2&amp;perfCode=${code}&amp;eventCode=456" class="horaXXXL">16:05</a>
    </td>`;
}
const N_PAGE = `<title>Cine - NUMAX</title>Concepción Arenal, 9 bajo 15702 Santiago de Compostela
    <time class="day-date" datetime="2027-12-31T12:50:00+01:00">31 Dic</time>
    <dl class="event"><time class="date-hour" datetime="31-12-2027 12:50">12:50</time>
    <h1 class="product-title"><a href="https://www.numax.org/cine/ficha/la-isla">La isla</a></h1>
    <p class="product-lang-version">VOSE</p></dl><article class="at-product-summary-featured-film">
    <a class="product-link" href="https://www.numax.org/cine/ficha/la-isla">
    <h1 class="product-title">La isla</h1><p class="date-hour">hoy 31 a las 12:50</p></a></article><article class="at-product-summary-featured-film">
    <a class="product-link" href="https://www.numax.org/cine/ficha/la-isla">
    <h1 class="product-title">La islaLa isla</h1><p class="date-hour">sábado 01 a las 14:15 y a las 20:40</p></a></article><article class="at-product-summary-featured-film">
    <a class="product-link" href="https://www.numax.org/cine/ficha/ruido">
    <h1 class="product-title">Ruido (Sesión de escucha)</h1><p class="date-hour">domingo 02 a las 18:25</p></a></article>`;
const C_PAGE = `<title>Cartelera Cristal Cines Lugo</title><link rel="canonical" href="https://www.cristalcines.com/peliculas/cartelera">
    <h1>Cartelera de Cristal Cines – Lugo</h1><div class="tmb-day-item" data-tag="31Diciembre">
        <div class="tmb-day-content active"><span class="tmb-day-name">Hoy</span>
        <strong>31</strong><span class="tmb-day-month">Dic</span></div></div><div class="tmb-day-item" data-tag="01Enero">
        <div class="tmb-day-content"><span class="tmb-day-name">Sáb</span>
        <strong>01</strong><span class="tmb-day-month">Ene</span></div></div><article class="tmb-movie-row 31Diciembre 01Enero" style="display:none">
    <a class="tmb-movie-link" data-movie-id="101" data-movie-title="Dos caminos"
    href="https://www.cristalcines.com/ficha/pelicula/101-dos-caminos">
    <h3 class="tmb-movie-title">Dos caminos</h3></a>
    <div class="tmb-type-row 31Diciembre" data-day="31Diciembre">
    <a class="tmb-showtime-btn" data-showtime="Sin función"><strong>Sin función</strong></a></div>
    <div class="tmb-type-row 01Enero" data-day="01Enero">
    <a class="tmb-showtime-btn" data-showtime="20:55" data-format="vose"
    href="https://www.reservaentradas.com/entrada/lugo/cinescristal/dos-caminos/1/?step=1">
    <span>VOSE</span><strong>20:55</strong></a></div></article>`;
const KIRO_URL = "https://www.cristalcines.com/ficha/pelicula/2852-kiro-version-galego";
const KIRO_POSTER = "https://www.cristalcines.com/assets/uploads/22d4c-kiro-cartel-13612.jpg";
const KIRO_TITLE = "Kiro ( Versión Galego)";
const ICAA = "https://sede.mcu.gob.es/CatalogoICAA/es-es/Peliculas/Detalle?Pelicula=142624";
const KIRO_PAGE = C_PAGE.replaceAll("Dos caminos", KIRO_TITLE)
  .replace('data-movie-id="101"', 'data-movie-id="2852"')
  .replace("101-dos-caminos", "2852-kiro-version-galego")
  .replace("/dos-caminos/", "/kiro/")
  .replace("vose", "normal")
  .replace("VOSE", "CAST");

function kiroDetails() {
  const movie = { "@type": "Movie", name: KIRO_TITLE, image: KIRO_POSTER, url: KIRO_URL, duration: "PT0M" };
  const poster = `<a class="tmb-poster-link" data-movie-id="2852" data-movie-title="${KIRO_TITLE}"
    href="${KIRO_URL}"><img src="${KIRO_POSTER}"></a>`;
  const page = KIRO_PAGE.replace('<a class="tmb-movie-link"', poster + '<a class="tmb-movie-link"');
  return page + `<script type="application/ld+json">${JSON.stringify({ "@graph": [movie] })}</script>`;
}

function castDetails({ galego = false, repeated = false } = {}) {
  const root = "https://www.cristalcines.com/";
  const name = galego ? KIRO_TITLE : "Dos caminos";
  const url = galego ? KIRO_URL : root + "ficha/pelicula/101-dos-caminos";
  const sale =
    "https://www.reservaentradas.com/entrada/lugo/cinescristal/" +
    (galego ? "kiro" : "dos-caminos") +
    "/1/?step=1";
  const venue = {
    "@type": "MovieTheater",
    "@id": root + "#movietheater",
    name: "Cristal Cines",
    url: root,
    address: { addressLocality: "Lugo", postalCode: "27002", addressCountry: "ES" },
  };
  const movie = { "@type": "Movie", "@id": root + "#movie-" + url.split("/").at(-1), url, name };
  const event = {
    "@type": "ScreeningEvent",
    name,
    location: { "@id": venue["@id"] },
    workPresented: { "@id": movie["@id"] },
    startDate: day + "T20:55:00+01:00",
    eventAttendanceMode: "https://schema.org/OfflineEventAttendanceMode",
    eventStatus: "https://schema.org/EventScheduled",
    offers: { "@type": "Offer", url: sale },
    inLanguage: "es-ES",
  };
  const graph = [venue, movie, event];
  if (repeated) graph.push({ ...event, inLanguage: "gl-ES" });
  const page = galego ? KIRO_PAGE : C_PAGE.replace("vose", "normal").replace("VOSE", "CAST");
  return (
    page +
    '<script type="application/ld+json">' +
    JSON.stringify({ "@context": "https://schema.org", "@graph": graph }) +
    "</script>"
  );
}

const BABEL = {
  id: 593,
  nombre: "Cines Babel",
  localidad_nombre: "Valencia",
  direccion: "C/ Vte Sancho Tello, 10",
  codigo_postal: "46021",
};
const B_URL = "https://cinesbabel.com/cartelera/";
const B_PAGE = `<title>Cartelera - Cines Babel</title>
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
</div>`;

function fixture(t) {
  const pages = new Map([
    [G_URL, G_PAGE],
    [N_URL, N_PAGE],
    [C_URL, C_PAGE],
    [B_URL, B_PAGE],
  ]);
  const calls = [],
    saved = new Map();
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push(url);
    assert.equal(options.method, "GET");
    assert.equal(options.redirect, "manual");
    assert.ok(pages.has(url));
    return new Response(pages.get(url), {
      status: pages.get(url) ? 200 : 503,
      headers: { "Content-Type": "text/html" },
    });
  });
  async function cached(label, ttl, load) {
    assert.equal(ttl, 1800);
    if (!saved.has(label)) saved.set(label, await load());
    return saved.get(label);
  }
  return { calls, pages, cached };
}

test("Golem conserva la venta de la versión identificada sin duplicarla en el otro pase", async (t) => {
  const { calls, cached } = fixture(t);
  const rows = [
    {
      id: GOLEM.id,
      film: 87,
      hour: "16:05",
      title: "El faro",
      version: "V.O.S.E.",
      year: 2027,
      minutes: 96,
      ticket: "venta-vo",
    },
  ];
  const notices = [];
  assert.equal(await diarias(rows, [GOLEM], q, cached, notices), true);
  assert.deepEqual(calls, [G_URL]);
  assert.equal(rows.length, 2);
  assert.ok(rows.every((x) => x.source === G_URL && x.checked && x.hour === "16:05"));
  const vo = rows.find((x) => x.version === "VOSE"),
    plain = rows.find((x) => !x.version);
  assert.deepEqual([vo.film, vo.minutes, vo.year, vo.ticket], [87, 96, 2027, "venta-vo"]);
  assert.ok(!plain.ticket && !plain.minutes && Number.isSafeInteger(plain.film));
  const all = [];
  await diarias(all, [GOLEM], q, cached, []);
  assert.equal(new Set(all.map((x) => x.film)).size, 1);
  assert.ok(all.every((x) => !x.ticket));
  assert.deepEqual(calls, [G_URL]);
});

test("Golem solo incorpora la duración de la misma ficha, versión y cartel", async (t) => {
  const { calls, pages, cached } = fixture(t);
  const cards = [
    golemCard("Cartas de Estado", "October/1792585634", 123),
    golemCard("Cartas de Estado (V.O.S.E.)", "October/1792585698", 124),
    golemCard("Lejos de los árboles", "November/1795608436", 125),
  ];
  const html = G_PAGE.split("<table>")[0] + "<table><tr>" + cards.join("") + "</tr></table>";
  pages.set(G_URL, html);
  const rows = [];
  assert.equal(await diarias(rows, [GOLEM], q, cached, []), true);
  assert.deepEqual(
    rows.map((r) => [r.title, r.version, r.minutes]),
    [
      ["Cartas de Estado", "", 128],
      ["Cartas de Estado", "VOSE", 128],
      ["Lejos de los árboles", "", 99],
    ],
  );
  assert.deepEqual(calls, [G_URL]);
  assert.equal(new Set(rows.map((r) => r.duration_source)).size, 3);
  for (const [before, after] of [
    ["1792585698", "1792585634"],
    ["Cartas-de-Estado-(", "cartas-de-estado-("],
    ["Cartas de Estado (", "CARTAS DE ESTADO ("],
  ]) {
    const items = await parseDaily(GOLEM.id, html.replaceAll(before, after), q);
    assert.deepEqual(
      items.map((r) => r.minutes),
      [128, 0, 99],
    );
  }
});

test("NUMAX verifica la ficha, el título y la dirección sin inferir la versión del pase", async (t) => {
  const { calls, pages, cached } = fixture(t);
  const author = '<p class="product-author">María Yáñez Anllo</p>';
  const html =
    N_PAGE.split("</article>")[0] +
    `</article>
    <article class="at-product-summary-featured-film">
    <a class="product-link" href="https://www.numax.org/cine/ficha/kiro">
    <h1 class="product-title">Kiro</h1>${author}
    <p class="date-hour">sábado 01 a las 14:15 y a las 20:40</p></a></article>`;
  pages.set(N_URL, html);
  const rows = [];
  assert.equal(await diarias(rows, [NUMAX], q, cached, []), true);
  assert.equal(rows.length, 2);
  assert(rows.every((r) => r.minutes === 92 && !r.version && !r.ticket));
  assert(rows.every((r) => r.duration_source === "https://www.numax.org/cine/ficha/kiro"));
  assert.deepEqual(calls, [N_URL]);
  const twice = await parseDaily(NUMAX.id, html.replace(">Kiro<", ">KiroKiro<"), q);
  assert.equal(twice.filter((x) => x.title === "Kiro" && x.minutes === 92).length, 2);
  for (const [before, after] of [
    [author, ""],
    [author, author.repeat(2)],
    ["María Yáñez Anllo", "Otra persona"],
    ["/ficha/kiro", "/ficha/kiro-2"],
    [">Kiro<", ">Otra cinta<"],
  ]) {
    const items = await parseDaily(NUMAX.id, html.replace(before, after), q);
    assert(items.every((r) => !r.minutes));
  }
});

test("Al finalizar la jornada NUMAX muestra el próximo día con pases y sus versiones", async () => {
  const prior = { cal: calendar("31", now - 86400000), date: cal.today };
  const page = N_PAGE.replace("hoy 31", "viernes 31");
  const items = await parseDaily(NUMAX.id, page, prior);
  assert.deepEqual(
    items.map((x) => [x.date, x.version]),
    [
      ["2027-12-31", "VOSE"],
      ["2028-01-01", ""],
      ["2028-01-01", ""],
    ],
  );
  for (const bad of [
    N_PAGE,
    page.replace("2027-12-31T", "2027-12-30T"),
    page.replace("viernes 31", "martes 31"),
  ])
    await assert.rejects(parseDaily(NUMAX.id, bad, prior));
});

test("NUMAX separa dos años, varias horas y versiones de hoy, y omite sesiones de escucha", async (t) => {
  const { calls, cached } = fixture(t);
  const rows = [],
    today = [];
  assert.equal(await diarias(rows, [NUMAX], q, cached, []), true);
  assert.deepEqual(
    rows.map((x) => [x.title, x.hour, x.version]),
    [
      ["La isla", "14:15", ""],
      ["La isla", "20:40", ""],
    ],
  );
  assert.equal(await diarias(today, [NUMAX], { cal, date: cal.today }, cached, []), true);
  assert.equal(today[0].version, "VOSE");
  assert.equal(today[0].film, rows[0].film);
  assert.equal(await diarias([], [NUMAX], { cal, date: "2028-01-02" }, cached, []), false);
  assert.deepEqual(calls, [N_URL]);
});

test("Cristal no considera Sin Función un pase, ni genera una entrada", async (t) => {
  const { calls, cached } = fixture(t);
  const rows = [],
    notices = [];
  assert.equal(await diarias(rows, [CRISTAL], q, cached, notices), true);
  assert.deepEqual(
    rows.map((x) => [x.date, x.title, x.hour, x.version, x.ticket]),
    [[day, "Dos caminos", "20:55", "VOSE", undefined]],
  );
  assert.equal(await diarias([], [CRISTAL], { cal, date: cal.today }, cached, notices), false);
  assert.match(notices[0], /Sin horarios confirmados/);
  assert.deepEqual(calls, [C_URL]);
});

test("Cristal confirma el castellano sin inferir doblaje ni cambiar la entrada del proveedor", async (t) => {
  const { pages, cached, calls } = fixture(t);
  pages.set(C_URL, castDetails());
  const rows = [
      {
        id: 689,
        date: day,
        hour: "20:55",
        title: "Dos caminos",
        film: 108,
        minutes: 96,
        version: "",
        ticket: "venta-original",
      },
    ],
    notices = [];
  assert(await diarias(rows, [CRISTAL], q, cached, notices));
  assert.deepEqual(
    rows.map((r) => [r.version, r.ticket]),
    [["Castellano (CAST)", "venta-original"]],
  );
  const dubbed = validate("buscar_sesiones", { ciudad: "Lugo", fecha: day, formato: "doblada" }, false, now);
  assert.equal(sessions(dubbed, rows, [CRISTAL], []).sesiones.length, 0);
  assert.deepEqual(notices, []);
  assert.deepEqual(calls, [C_URL]);
});

test("Cristal solo usa el idioma del evento inequívoco para el mismo pase", async () => {
  const page = castDetails();
  for (const html of [
    page.split("<script")[0],
    castDetails({ repeated: true }),
    ...[
      ["es-ES", "en-ES"],
      ["es-ES", "gl-ES"],
      ["inLanguage", "idioma"],
      ["T20:55:00", "T20:56:00"],
      ["2028-01-01", "2027-01-01"],
      ["+01:00", "+02:00"],
      ["EventScheduled", "EventCancelled"],
      ["OfflineEvent", "OnlineEvent"],
      ['"postalCode":"27002"', '"postalCode":"27003"'],
      ['"location":{"@id":"https://www.cristalcines.com/#movietheater"', '"location":{"@id":"otra"'],
      ["#movie-101-", "#movie-999-"],
      ['"name":"Dos caminos"', '"name":"Otras"'],
      ['/1/?step=1"}', '/9/?step=1"}'],
      ['"@type":"Offer"', '"@type":"Otro"'],
      ['"@graph"', '"otro"'],
      ['"@context":', ""],
    ].map(([old, value]) => page.replaceAll(old, value)),
  ]) {
    const rows = await parseDaily(CRISTAL.id, html, q);
    assert.deepEqual(
      rows.map((r) => [r.date, r.hour, r.version]),
      [[day, "20:55", ""]],
    );
  }
});

test("Cristal no da por confirmado el castellano ante un título que indica gallego", async (t) => {
  const { pages, cached } = fixture(t);
  pages.set(C_URL, castDetails({ galego: true }));
  const rows = [],
    notices = [];
  assert(await diarias(rows, [CRISTAL], q, cached, notices));
  assert.deepEqual(
    rows.map((r) => [r.title, r.version]),
    [["Kiro", ""]],
  );
  assert.match(notices[0], /Kiro.*gallego.*CAST/);
  const alternate = pages
    .get(C_URL)
    .replaceAll("Versión Galego", "Versión en gallego")
    .replaceAll("version-galego", "version-en-gallego");
  const [row] = await parseDaily(CRISTAL.id, alternate, q);
  assert.deepEqual([row.title, row.version], ["Kiro", ""]);
});

test("Cristal advierte del conflicto de idioma sin copiar la duración de Kiro en NUMAX", async (t) => {
  const { pages, cached } = fixture(t);
  pages.set(C_URL, KIRO_PAGE);
  const rows = [],
    notices = [];
  assert.equal(await diarias(rows, [CRISTAL], q, cached, notices), true);
  assert.deepEqual(
    rows.map((x) => [x.title, x.version, x.minutes]),
    [["Kiro", "", 0]],
  );
  assert.match(notices[0], /gallego/);
});

test("Cristal solo usa el expediente del ICAA con la misma ficha, título y cartel", async (t) => {
  const { calls, pages, cached } = fixture(t);
  const page = kiroDetails();
  pages.set(C_URL, page);
  const rows = [],
    notices = [];
  assert.equal(await diarias(rows, [CRISTAL], q, cached, notices), true);
  assert.deepEqual(
    rows.map((r) => [r.minutes, r.duration_source, r.version]),
    [[92, ICAA, ""]],
  );
  assert.match(notices[0], /gallego/);
  assert.deepEqual(calls, [C_URL]);
  for (const [before, after] of [
    ["2852", "9852"],
    [KIRO_TITLE, "KIRO ( Versión Galego)"],
    ["22d4c-kiro", "otro-cartel-kiro"],
    ["PT0M", "PT3000M"],
    ['"@graph"', '"otro"'],
  ]) {
    const [item] = await parseDaily(CRISTAL.id, page.replaceAll(before, after), q);
    assert.equal(item.minutes, 0);
    assert(!item.duration_source);
  }
});

test("Una duración del cine o del proveedor conserva su fuente y prevalece sobre el ICAA", async (t) => {
  const { pages, cached } = fixture(t);
  const page = kiroDetails();
  const [item] = await parseDaily(CRISTAL.id, page.replace("PT0M", "PT96M"), q);
  assert.deepEqual([item.minutes, item.duration_source], [96, C_URL]);
  pages.set(C_URL, page);
  const rows = [{ id: CRISTAL.id, film: 19, title: "Kiro", date: day, hour: "20:55", minutes: 94 }];
  assert.equal(await diarias(rows, [CRISTAL], q, cached, []), true);
  assert.deepEqual(
    rows.map((r) => r.minutes),
    [94],
  );
  assert(!rows[0].duration_source);
});

const TENERIFE = {
  id: 17226228,
  recinto_id: "cc-17226228",
  nombre: "Multicines Tenerife",
  codigo_postal: "38208",
  direccion: "CC Alcampo, Camino de la Hornera s/n",
  localidad_nombre: "San Cristóbal de La Laguna",
};
const T_URL = "https://multicinestenerife.com/cartelera-tenerife";
const island = { cal: calendar("38", now), date: day };
function tenerifePage(first = island.cal) {
  const week = Array.from({ length: 7 }, (_, i) => first.plus(i)).map((date) => [
    "domingo lunes martes miércoles jueves viernes sábado".split(" ")[new Date(date).getUTCDay()],
    date.split("-").reverse().join("/"),
  ]);
  const head = week
    .map(
      ([name, date]) => `<div class="amy-movie-showtimews-cell"><h5>${name}</h5>
    <div class="showtimes-day">${date}</div></div>`,
    )
    .join("");
  function card(title, slug, lang, times) {
    const url = "https://multicinestenerife.com/pelicula/" + slug;
    const cells = week
      .map(([name, date], i) => {
        const hours = (times[i] ?? [])
          .map((h) => `<div class="amy-movie-intro-times"><span>${h}</span></div>`)
          .join("");
        return `<div class="amy-movie-showtimews-cell">
            <div class="intro-date-time"><div class="th">${name}</div>
            <div class="date">${date}</div></div>
            <div class="amy-movie-intro-list">${hours}<a href="https://venta.example/">Entradas</a></div>
            </div>`;
      })
      .join("");
    return `<div class="amy-movie-showtimews-row">
        <div class="amy-movie-showtimews-cell"><div class="amy-movie-item">
        <div class="amy-movie-item-poster"><a href="${url}"><img alt="${title}"></a></div>
        <h3 class="amy-movie-field-title"><a href="${url}">${title}</a></h3>
        <div class="amy-movie-field-language"><div class="amy-movie-custom-field-content">${lang}</div></div>
        <span class="amy-movie-field-duration">01 horas 35 minutos</span>
        <div class="amy-movie-field-release_date">30/12/2030</div></div></div>${cells}</div>`;
  }
  return (
    `<title>Cartelera Tenerife - Multicines Tenerife - Cartelera - Tu cine en Alcampo La Laguna</title>
        <link rel="canonical" href="${T_URL}-2"><meta property="og:url" content="${T_URL}-2">
        <div class="amy-movie-showtimews-wrapper"><div class="amy-movie-showtimews-row header">
        <h3 class="showtimes-title">Horario semanal</h3>${head}</div>` +
    card("Charlas de Cine: Faro &amp; Piedra (VOSE)", "ciclo-faro", "", [[], ["19:00"]]) +
    card("Faro &amp; Piedra", "faro", "Castellano", [["16:45"], ["21:15", "22:30"]]) +
    "</div>"
  );
}

test("Tenerife conserva el ciclo, el horario canario y las duraciones sin trasladar la venta", async (t) => {
  const { pages, cached, calls } = fixture(t);
  pages.set(T_URL, tenerifePage());
  const old = {
    id: TENERIFE.id,
    date: day,
    hour: "21:15",
    title: "Faro y Piedra",
    minutes: 108,
    version: "",
    film: 42,
    ticket: "venta",
    room: 3,
  };
  const other = { ...old, id: 123, hour: "19:00" };
  const rows = [old, other];
  assert.ok(await diarias(rows, [TENERIFE], island, cached, []));
  assert.ok(rows.includes(other));
  assert.equal(rows.length, 4);
  const [cycle, ordinary, late] = rows
    .filter((x) => x.id === TENERIFE.id)
    .sort((a, b) => a.hour.localeCompare(b.hour));
  assert.deepEqual(
    [cycle.hour, cycle.version, cycle.cycle, cycle.ticket],
    ["19:00", "VOSE", "Charlas de Cine", undefined],
  );
  assert.notEqual(cycle.film, 42);
  assert.match(cycle.after_note, /coloquio/);
  assert.deepEqual([ordinary.film, ordinary.minutes, ordinary.room, ordinary.ticket], [42, 108, 3, "venta"]);
  assert.deepEqual(ordinary.durations, { "CarteleraCines.es": 108, Cine: 95 });
  assert.equal(ordinary.cinema_minutes_source, T_URL);
  assert.equal(ordinary.duration_source, undefined);
  assert.deepEqual([late.minutes, late.version, late.ticket], [95, "Castellano", undefined]);
  assert.equal(old.version, "");
  assert.doesNotMatch(JSON.stringify(rows), /venta\.example/);
  const today = [];
  assert.ok(await diarias(today, [TENERIFE], { ...island, date: island.cal.today }, cached, []));
  assert.deepEqual(
    today.map((x) => [x.hour, x.duration_source]),
    [["16:45", T_URL]],
  );
  assert.equal(await diarias([], [TENERIFE], { ...island, date: "2028-01-03" }, cached, []), false);
  assert.deepEqual(calls, [T_URL]);
});

test("Tenerife no asigna una venta ambigua a pases simultáneos ni a una secuela", async (t) => {
  const { pages, cached } = fixture(t);
  pages.set(T_URL, tenerifePage().replace("19:00", "21:15"));
  const ambiguous = {
    id: TENERIFE.id,
    date: day,
    hour: "21:15",
    title: "Faro y Piedra",
    version: "",
    minutes: 80,
    film: 42,
    ticket: "venta-sin-version",
  };
  const sequel = { ...ambiguous, film: 43, title: "Faro y Piedra: El regreso", ticket: "venta-secuela" };
  const rows = [ambiguous, sequel],
    notices = [];
  assert.ok(await diarias(rows, [TENERIFE], island, cached, notices));
  const matched = rows.filter((x) => x.source === T_URL);
  assert.ok(rows.includes(sequel));
  assert.equal(rows.length, 4);
  assert.deepEqual(matched.map((x) => [x.hour, x.version]).sort(), [
    ["21:15", "Castellano"],
    ["21:15", "VOSE"],
    ["22:30", "Castellano"],
  ]);
  assert.ok(matched.every((x) => !x.ticket && x.minutes === 95));
  assert.ok(notices.some((n) => n.includes("varios pases")));
});

test("Tenerife valida el cambio de hora de Canarias y descarta firmas incompletas", async (t) => {
  for (const date of ["2028-03-26", "2028-10-29"]) {
    const cal = calendar("38", Date.parse(date + "T10:00:00Z")),
      html = tenerifePage(cal);
    await assert.rejects(parseDaily(TENERIFE.id, html.replace("16:45", "01:30"), { cal, date }));
    const rows = await parseDaily(TENERIFE.id, html.replace("16:45", "02:30"), { cal, date });
    assert.ok(rows.some((x) => x.hour === "02:30"));
  }
  const { cached, calls } = fixture(t);
  for (const field of ["nombre", "direccion", "codigo_postal", "localidad_nombre", "recinto_id", "zona"])
    assert.equal(await diarias([], [{ ...TENERIFE, [field]: "otra" }], island, cached, []), false);
  assert.equal(await diarias([], [TENERIFE, TENERIFE], island, cached, []), false);
  assert.equal(await diarias([], [{ ...TENERIFE, recinto_id: undefined }], island, cached, []), false);
  assert.equal(await diarias([], [TENERIFE], q, cached, []), false);
  assert.deepEqual(calls, []);
});

test("Tenerife solo enriquece con idiomas y metrajes explícitos", async () => {
  const page = tenerifePage()
    .replace("Castellano", "Catalán (sin subtítulos)")
    .replaceAll("01 horas 35 minutos", "01 horas 66 minutos");
  const rows = await parseDaily(TENERIFE.id, page, island);
  assert.deepEqual(new Set(rows.map((x) => x.version)), new Set(["VOSE", "Catalán (sin subtítulos)"]));
  assert.ok(rows.every((x) => !x.minutes));
  const unknown = await parseDaily(
    TENERIFE.id,
    tenerifePage().replace("Castellano", "Sin confirmar"),
    island,
  );
  assert.deepEqual(new Set(unknown.map((x) => x.version)), new Set(["VOSE", ""]));
});

test("Tenerife rechaza páginas antiguas, carteles o fechas incoherentes y conserva los pases anteriores", async (t) => {
  const html = tenerifePage();
  for (const [before, after] of [
    ["Alcampo La Laguna", "Otro cine"],
    ["cartelera-tenerife-2", "otra-pagina"],
    ['alt="Charlas', 'alt="Otra'],
    ["/pelicula/ciclo-faro", "/pelicula/otra"],
    ['class="date">01/01/2028', 'class="date">02/01/2028'],
    ["viernes", "domingo"],
    ["21:15", "24:00"],
    ['class="amy-movie-intro-times"', 'hidden class="amy-movie-intro-times"'],
    [
      'class="amy-movie-custom-field-content"></div>',
      'class="amy-movie-custom-field-content">Castellano</div>',
    ],
  ])
    await assert.rejects(parseDaily(TENERIFE.id, html.replace(before, after), island));
  const { pages, cached } = fixture(t);
  pages.set(T_URL, tenerifePage(calendar("38", now - 86400000)));
  const provider = { id: TENERIFE.id, date: day, title: "Otro título", hour: "19:00", ticket: "venta" };
  const rows = [provider],
    notices = [];
  assert.equal(await diarias(rows, [TENERIFE], island, cached, notices), false);
  assert.deepEqual(rows, [provider]);
  assert.match(notices[0], /contrastar/);
});

test("Rechaza otras sedes, fechas, horas e identificadores incoherentes", async () => {
  for (const [site, page, before, after] of [
    [GOLEM, G_PAGE, "idCine=2", "idCine=3"],
    [GOLEM, G_PAGE, "perfCode=124", "perfCode=123"],
    [GOLEM, G_PAGE, "pelicula/El-faro", "pelicula/Otra"],
    [GOLEM, G_PAGE, "01/01/2028", "01/01/2029"],
    [GOLEM, G_PAGE, "Sábado", "Domingo"],
    [GOLEM, G_PAGE, "16:05", "27:05"],
    [NUMAX, N_PAGE, "sábado 01", "martes 01"],
    [NUMAX, N_PAGE, "31-12-2027", "01-01-2028"],
    [NUMAX, N_PAGE, "15702", "15703"],
    [NUMAX, N_PAGE, "T12:50:00", "T12:40:00"],
    [NUMAX, N_PAGE, "/cine/ficha/", "/otra/"],
    [NUMAX, N_PAGE, "+01:00", "+02:00"],
    [CRISTAL, C_PAGE, "01Enero", "02Enero"],
    [CRISTAL, C_PAGE, "/lugo/", "/otra/"],
    [CRISTAL, C_PAGE, "dos-caminos/1/", "otra/1/"],
    [CRISTAL, C_PAGE, "101-dos", "101-otras"],
    [CRISTAL, C_PAGE, 'data-showtime="20:55"', 'data-showtime="19:55"'],
    [CRISTAL, C_PAGE, "101-dos", "104-dos"],
    [BABEL, B_PAGE, "/valencia/", "/otro/"],
    [BABEL, B_PAGE, "2027-12-30", "2026-12-30"],
    [BABEL, B_PAGE, "Sáb 1 Ene", "Vie 1 Ene"],
    [BABEL, B_PAGE, "cine-club-el-puente", "otra-ficha"],
    [BABEL, B_PAGE, "20:25", "20:65"],
  ])
    await assert.rejects(parseDaily(site.id, page.replaceAll(before, after), q), /fuente de cartelera/);
});

test("No consulta la web de un cine mal identificado o duplicado", async (t) => {
  const { calls, cached } = fixture(t);
  for (const site of [GOLEM, NUMAX, CRISTAL, BABEL]) {
    for (const field of ["nombre", "direccion", "codigo_postal", "localidad_nombre", "recinto_id"])
      assert.equal(await diarias([], [{ ...site, [field]: "otra" }], q, cached, []), false);
    assert.equal(await diarias([], [site, site], q, cached, []), false);
  }
  assert.deepEqual(calls, []);
});

test("Los fallos de red, de formato o de cobertura mantienen los pases del proveedor", async (t) => {
  const { pages, cached } = fixture(t);
  pages.set(G_URL, "<html>Portada</html>");
  pages.set(C_URL, null);
  const provider = { id: NUMAX.id, film: 43, title: "Otra cinta", hour: "16:00", ticket: "venta" };
  const rows = [{ ...provider }],
    notices = [];
  assert.equal(await diarias(rows, [GOLEM, NUMAX, CRISTAL], q, cached, notices), true);
  assert.equal(rows.length, 3);
  assert.deepEqual(
    rows.find((x) => x.film === 43),
    provider,
  );
  assert.ok(notices.some((x) => x.includes("Golem")));
  assert.ok(notices.some((x) => x.includes("Cristal")));
  assert.ok(notices.some((x) => x.includes("sin confirmar")));
});

test("La caché comparte la cartelera, los filtros se aplican después", async (t) => {
  const { calls, cached } = fixture(t);
  for (const [pelicula, expected] of [
    ["Otra cinta", 0],
    ["Faro", 1],
  ]) {
    const query = validate(
      "buscar_sesiones",
      { ciudad: "Pamplona", fecha: day, pelicula, formato: "VOSE" },
      false,
      now,
    );
    const rows = [],
      notices = [];
    await diarias(rows, [GOLEM], query, cached, notices);
    const result = sessions(query, rows, [{ ...GOLEM, distancia_km: 2 }], notices);
    assert.equal(result.total_encontrado, expected);
    assert.ok(result.sesiones.every((x) => x.fuente_sesion === G_URL && !x.entrada));
  }
  assert.deepEqual(calls, [G_URL]);
});

test("Babel combina el nombre comercial de Momonsters solo con el pase y la ficha verificados", async (t) => {
  const { pages, cached } = fixture(t);
  const slug = "cine-familiar-momonsters-pelicula-de-navidad";
  pages.set(
    B_URL,
    B_PAGE.replace("Cine Club &#8211; El puente", "Cine familiar &#8211; Momonsters. Película de navidad.")
      .replaceAll("cine-club-el-puente", slug)
      .replaceAll("cine-club---el-puente", slug)
      .replace("96 min.", "72 min.")
      .replace("Francés", "Castellano (doblada)"),
  );
  const rows = [
    {
      id: BABEL.id,
      film: 42,
      title: "Momonsters. La película de Navidad",
      minutes: 72,
      hour: "20:25",
      version: "",
    },
  ];
  assert(await diarias(rows, [BABEL], q, cached, []));
  assert.deepEqual(
    rows.map((r) => [r.film, r.version]),
    [[42, "Doblada"]],
  );
  const other = await parseDaily(BABEL.id, pages.get(B_URL).replace("72 min.", "82 min."), q);
  assert.equal(other[0].title, "Momonsters. Película de navidad.");
});
test("Babel valida los ciclos y los avisos de agotadas sin extrapolar sus fechas", async (t) => {
  const { calls, cached } = fixture(t);
  const old = {
    id: BABEL.id,
    film: 42,
    title: "El puente",
    hour: "20:25",
    minutes: 91,
    version: "VOSE",
    ticket: "venta",
  };
  const rows = [old],
    notices = [];
  assert.equal(await diarias(rows, [BABEL], q, cached, notices), true);
  assert.deepEqual(
    rows.map((x) => [x.title, x.minutes, x.version, x.ticket]),
    [["El puente", 96, "VOSE", undefined]],
  );
  assert.ok(notices.some((x) => x.includes("agotadas")));
  assert.ok(notices.some((x) => x.includes("duraciones")));
  assert.equal(old.ticket, "venta");
  assert.equal(await diarias([], [BABEL], { cal, date: "2028-01-02" }, cached, []), false);
  const today = [],
    todayNotes = [];
  assert.equal(await diarias(today, [BABEL], { cal, date: cal.today }, cached, todayNotes), true);
  assert.deepEqual(todayNotes, []);
  assert.equal(today[0].version, "Francés · Subtítulos en Castellano");
  assert.equal(today[0].source, B_URL);
  assert.deepEqual(calls, [B_URL]);
});

test("Babel no ofrece sesiones canceladas", async (t) => {
  const { pages, cached } = fixture(t);
  pages.set(B_URL, B_PAGE.replace("Entradas agotadas", "Sesiones canceladas"));
  const rows = [],
    notices = [];
  assert.equal(await diarias(rows, [BABEL], q, cached, notices), false);
  assert.deepEqual(rows, []);
  assert.match(notices[0], /contrastar/);
});
