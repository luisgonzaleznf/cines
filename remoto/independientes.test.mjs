import test from "node:test";
import assert from "node:assert/strict";
import { independientes, parseIndependientes } from "./independientes.mjs";
import { calendar } from "./consulta.mjs";
import { boundedCache, page as readPage } from "./fuentes.mjs";

const q = { date: "2027-01-18", cal: calendar("37", Date.parse("2027-01-18T11:00:00Z")) };
const juventud = {
  id: 698,
  nombre: "Cine Juventud Ciudad Rodrigo",
  localidad_nombre: "Ciudad Rodrigo",
  direccion: "Travesia Campo San Vicente",
  codigo_postal: "37500",
};
const jaca = {
  id: 16938825,
  nombre: "Palacio de Congresos de Jaca",
  localidad_nombre: "Jaca",
  direccion: "Avenida Juan XXIII 17",
  codigo_postal: "22700",
};
const home = "https://cinejuventud.com/",
  cine = "https://congresosjaca.es/programas/cine-en-jaca/";
const lines = "Martes 19 enero, 11:10h\r\nJueves 21 de enero, 13h (VOSE)\r\nViernes 22 enero, 14:25h";
const page = `<title>Cine Juventud | Tu cine en Ciudad Rodrigo</title>
  <link rel="canonical" href="${home}"><h3>Cartelera del 16 al 18 de enero</h3>
  <div class="vc_hidden-lg vc_hidden-xs"><div class="wpb_column">
  <div class="qode-accordion-holder"><h4>Horarios</h4>
  <div class="qode-accordion-content"><h3>Lu 10:00</h3></div></div></div></div>
  <div class="wpb_column"><img class="vc_single_image-img" src="${home}wp-content/uploads/2027/01/viento-azul-200x300-1.jpg"
  alt="viento-azul-200x300" title="viento-azul-200x300" width="200" height="300">
  <div class="qode-accordion-holder"><h4>HORARIOS</h4>
  <div class="qode-accordion-content"><h3>Sá 10:00</h3><h3>Lu 11:40-13:25</h3></div></div></div>
  <footer>Cine Juventud Travesía Campo de San Vicente 37500 Ciudad Rodrigo – Salamanca</footer>`;

function eventData(description) {
  return {
    "@type": "Event",
    name: "CINE «Bajo la ola»",
    description,
    url: "https://congresosjaca.es/evento/cine-bajo-la-ola/",
    startDate: "2027-01-19T11:10:00+00:00",
    endDate: "2027-01-22T14:25:00+00:00",
    eventStatus: "https://schema.org/EventScheduled",
    eventAttendanceMode: "https://schema.org/OfflineEventAttendanceMode",
    location: {
      name: "Palacio de Congresos de Jaca",
      address: {
        streetAddress: "Av. Juan XXIII, 17",
        addressLocality: "Jaca",
        postalCode: "22700",
        addressCountry: "España",
      },
    },
  };
}

const child = {
  ...eventData("CINE INFANTIL"),
  name: "CINE «Bosque azul»",
  url: "https://congresosjaca.es/evento/cine-bosque-azul/",
  image: "https://congresosjaca.es/wp-content/uploads/2027/01/bosque.jpg",
  startDate: "2027-01-19T18:15:00+00:00",
  endDate: "2027-01-22T18:15:00+00:00",
};

function agenda(description = lines, infantil = false) {
  const event = eventData(description);
  const schema = { "@context": "https://schema.org", "@graph": [event] };
  let extra = "";
  if (infantil) {
    schema["@graph"].push(child);
    extra = `<article class="act-post" id="event_article_45">
      <h3 class="entry-title"><a href="${child.url}">${child.name}</a></h3>
      <img src="${child.image}"><span class="decm_date">Ene 19 - 22, 2027</span>
      <span class="decm_time">18:15 - 18:15</span><span class="decm_venue">Palacio de Congresos de Jaca</span>
      <p class="ecs-excerpt">CINE INFANTIL</p></article>`;
  }
  return `<title>Cine en Jaca | Palacio de Congresos y Exposiciones de Jaca</title>
  <link rel="canonical" href="${cine}"><script type="application/ld+json">${JSON.stringify(schema)}</script>
  <article class="act-post"><h3 class="entry-title"><a href="${event.url}">${event.name}</a></h3>
  <span class="decm_date">Ene 19 - 22, 2027</span><span class="decm_time">11:10 - 14:25</span>
  <span class="decm_venue">Palacio de Congresos de Jaca</span><p class="ecs-excerpt">${description}</p>
  </article>${extra}<footer>Avenida Juan XXIII, 17 · JACA</footer><svg><title>Ayuda</title></svg>`;
}
const load = async (_, __, fn) => fn();
const html = (body) => new Response(body, { headers: { "Content-Type": "text/html" } });

test("Juventud solo lee la semana visible y no sigue enlaces", async (t) => {
  const urls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    urls.push(url);
    assert.equal(init.redirect, "manual");
    return html(page);
  });
  const rows = [],
    notices = [];
  assert(await independientes(rows, [juventud], q, load, notices));
  assert.deepEqual(urls, [home]);
  assert.deepEqual(
    rows.map((x) => x.hour),
    ["11:40", "13:25"],
  );
  for (const x of rows) {
    assert.deepEqual(
      [x.title, x.film, x.version, x.minutes, x.source],
      ["Viento azul", 8183547383811965, "", 0, home],
    );
    assert(!x.ticket);
  }
  assert.match(notices.join(" "), /texto alternativo/);
});
test("Juventud exige identificación del cartel y calendario coherente", async () => {
  for (const [a, b] of [
    ["37500", "37800"],
    ["2027/01", "2026/01"],
    ["Lu 11", "Ma 11"],
    ["13:25", "25:25"],
    ["16 al 18", "16 al 25"],
    ['alt="viento', 'alt="otro'],
    ["200x300-1.jpg", "200x301-1.jpg"],
  ])
    await assert.rejects(parseIndependientes(page.replace(a, b), 698, q), a);
});
test("Jaca solo recupera la duración de la misma ficha y el mismo cartel", async () => {
  const doc = agenda()
    .replaceAll("Bajo la ola", "TIEMPOS DE ILUSIÓN")
    .replaceAll("bajo-la-ola", "tiempos-de-ilusion")
    .replace(
      '"@type":"Event",',
      '"@type":"Event","image":"https://congresosjaca.es/wp-content/uploads/2026/11/Tiempos-de-ilusion-W.jpg",',
    );
  const rows = await parseIndependientes(doc, jaca.id, q);
  assert(rows.length && rows.every((x) => x.minutes === 116));
  assert(
    (await parseIndependientes(doc.replace("ilusion-W.jpg", "otra.jpg"), jaca.id, q)).every(
      (x) => !x.minutes,
    ),
  );
});
test("Jaca solo confirma las horas locales enumeradas en la ficha", async (t) => {
  const urls = [],
    cache = new Map();
  t.mock.method(globalThis, "fetch", async (url) => {
    urls.push(url);
    return html(agenda());
  });
  const cached = async (k, _, fn) => {
    if (!cache.has(k)) cache.set(k, await fn());
    return cache.get(k);
  };
  for (const [day, hour, version] of [
    [19, "11:10", ""],
    [20, "", ""],
    [21, "13:00", "VOSE"],
    [22, "14:25", ""],
  ]) {
    const rows = [],
      notices = [];
    assert.equal(
      await independientes(rows, [jaca], { ...q, date: "2027-01-" + day }, cached, notices),
      Boolean(hour),
    );
    if (!hour) {
      assert.equal(rows.length, 0);
      assert(notices.length);
      continue;
    }
    assert.equal(rows.length, 1);
    const x = rows[0];
    assert.deepEqual([x.hour, x.version, x.film, x.source], [hour, version, 8235959734515552, cine]);
    assert(!x.ticket);
  }
  assert.deepEqual(urls, [cine]);
});
test("Jaca no extrapola rangos ni eventos cancelados", async () => {
  for (const document of [agenda("CINE INFANTIL"), agenda().replace("EventScheduled", "EventCancelled")])
    assert.deepEqual(await parseIndependientes(document, jaca.id, q), []);
});
test("el programa visible y el evento de Jaca deben concordar", async () => {
  for (const [a, b] of [
    ["Jueves 21", "Viernes 21"],
    ["T11:10:00+00:00", "T11:10:00"],
    ["Bajo la ola", "???"],
    ["22700", "22800"],
    ["11:10 -", "11:30 -"],
    ["19 - 22", "19 - 24"],
    [">CINE «Bajo", ">CINE «Sobre"],
    [">Martes 19", ">Martes 12"],
  ])
    await assert.rejects(parseIndependientes(agenda().replaceAll(a, b), jaca.id, q), a);
});
test("las huellas de sede duplicadas o incorrectas no generan peticiones", async () => {
  let called = false;
  for (const c of [juventud, jaca]) {
    for (const group of [
      [c, c],
      ...[
        { codigo_postal: "09001" },
        { direccion: "Otra calle" },
        { nombre: "Otro cine" },
        { localidad_nombre: "Otro lugar" },
      ].map((x) => [{ ...c, ...x }]),
    ])
      assert.equal(
        await independientes(
          [],
          group,
          q,
          async () => {
            called = true;
            return [];
          },
          [],
        ),
        false,
      );
  }
  assert(!called);
});
test("un fallo no oculta ni al proveedor ni a la otra sede", async (t) => {
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url === home) throw new Error("sin red");
    return html(agenda());
  });
  const entry = { id: 698, title: "De prueba", hour: "11:00" },
    rows = [entry],
    notices = [];
  assert(await independientes(rows, [juventud, jaca], { ...q, date: "2027-01-19" }, load, notices));
  assert(rows.includes(entry));
  assert.equal(rows.length, 2);
  assert.match(notices.join(" "), /Juventud/);
});

function detail() {
  const item = {
    ...child,
    "@context": "http://schema.org",
    description: "&lt;p&gt;CINE INFANTIL&lt;/p&gt;\\n",
    startDate: "2027-01-19T18:15:00+02:30",
    endDate: "2027-01-22T18:15:00+02:30",
  };
  return `<title>${item.name} | Palacio de Congresos y Exposiciones de Jaca</title>
    <link rel="canonical" href="${item.url}"><script type="application/ld+json">${JSON.stringify([item])}</script>
    <div class="tribe-events-single" id="tribe-events-content">
    <h1 class="tribe-events-single-event-title">${item.name}</h1>
    <div class="tribe-events-schedule"><span class="tribe-event-date-start">19/enero - 18:15</span> -
    <span class="tribe-event-date-end">22/enero - 18:15</span></div>
    <div id="post-45" class="tribe_events status-publish tribe_events_cat-cine">
    <div class="tribe-events-event-image"><img src="${item.image}"></div>
    <div class="tribe-events-single-event-description">
    <p><b>Martes 19 de enero y viernes 22, 18:15 h</b></p>
    <p><span>Duración: 91 min.</span></p><p>Entradas a 6 euros.</p></div>
    <abbr class="tribe-events-start-datetime" title="2027-01-19">19/enero - 18:15</abbr>
    <abbr class="tribe-events-end-datetime" title="2027-01-22">22/enero - 18:15</abbr>
    <li class="tribe-venue">Palacio de Congresos de Jaca</li>
    <span class="tribe-address">Av. Juan XXIII, 17 Jaca, Huesca 22700 España</span></div></div>`;
}
function familySource(t) {
  const pages = new Map([
      [cine, agenda(lines, true)],
      [child.url, detail()],
    ]),
    urls = [],
    delays = [];
  t.mock.method(globalThis, "fetch", async (address, init) => {
    urls.push(address);
    assert.equal(init.redirect, "manual");
    assert.ok(pages.has(address));
    if (!pages.get(address)) throw new Error("sin conexión");
    return html(pages.get(address));
  });
  t.mock.method(Date, "now", () => Date.parse("2027-01-18T11:00Z"));
  t.mock.method(globalThis, "setTimeout", (done, ms) => {
    delays.push(ms);
    done();
  });
  return { pages, urls, delays };
}

test("Jaca solo lee la ficha infantil al buscar uno de los dos días expresos y comparte caché", async (t) => {
  const { urls } = familySource(t);
  const cache = new Map();
  async function cached(label, ttl, load) {
    assert.equal(ttl, 900);
    if (!cache.has(label)) cache.set(label, await load());
    return cache.get(label);
  }
  for (const options of [
    { date: "2027-01-20" },
    { date: "2027-01-19", pelicula: "Bajo la ola" },
    { date: "2027-01-22", desde: "19:00" },
  ])
    await independientes([], [jaca], { ...q, ...options }, cached, []);
  assert.deepEqual(urls, [cine]);
  for (const date of ["2027-01-19", "2027-01-22"]) {
    const rows = [];
    assert(await independientes(rows, [jaca], { ...q, date }, cached, []));
    assert.equal(rows.length, 2);
    const item = rows.find((x) => x.title === "Bosque azul");
    assert.deepEqual([item.date, item.hour, item.minutes, item.film], [date, "18:15", 91, 8100362760929204]);
    assert.deepEqual([item.source, item.film_page, item.duration_source], [child.url, child.url, child.url]);
    assert(!item.ticket && !item.price);
  }
  assert.deepEqual(urls, [cine, child.url]);
});

test("Jaca rechaza una ficha con otra identidad, días o solo el intervalo", async (t) => {
  const { pages } = familySource(t);
  for (const [a, b] of [
    [" y viernes 22", ""],
    ["viernes 22", "sábado 22"],
    ["viernes 22", "viernes 29"],
    ["18:15 h", "17:15 h"],
    ["22/enero - 18:15", "22/enero - 17:15"],
    ['title="2027-01-22"', 'title="2026-01-22"'],
    ["T18:15", "T18:10"],
    ["EventScheduled", "EventCancelled"],
    ["OfflineEvent", "OnlineEvent"],
    ["status-publish", "status-draft"],
    ["Entradas", "Aplazada"],
    ["Entradas", "Segunda sesión a las 19:45"],
    ["post-45", "post-46"],
    ["22700", "22701"],
    ["Bosque azul", "Bosque verde"],
    ["bosque.jpg", "otra.jpg"],
    ["/cine-bosque-azul/", "/cine-otra/"],
    ["91 min", "0 min"],
    ["<b>Martes", '<b style="display:none">Martes'],
  ]) {
    pages.set(child.url, detail().replaceAll(a, b));
    const rows = [],
      notices = [];
    assert(await independientes(rows, [jaca], { ...q, date: "2027-01-19" }, load, notices));
    assert.deepEqual(
      rows.map((x) => x.title),
      ["Bajo la ola"],
      a,
    );
    assert.match(notices.join(" "), /ficha de cine infantil/, a);
  }
});

test("Jaca no sigue enlaces ajenos o incompletos y solo permite rutas de cine", async (t) => {
  const { pages, urls } = familySource(t);
  for (const bad of [
    "https://otro.es/evento/cine-bosque-azul/",
    child.url + "?a",
    child.url.replace("cine-bosque", "cine-../bosque"),
    child.url.replace("cine-bosque", "teatro-bosque"),
    child.url.replace("bosque", "x".repeat(181)),
  ]) {
    pages.set(cine, agenda(lines, true).replaceAll(child.url, bad));
    const rows = [];
    await independientes(rows, [jaca], { ...q, date: "2027-01-19" }, load, []);
    assert.deepEqual(
      rows.map((x) => x.title),
      ["Bajo la ola"],
    );
    assert.throws(() => readPage(bad));
  }
  assert(urls.every((x) => x === cine));
});

test("Jaca conserva los demás pases ante un fallo o presupuesto agotado y separa sus lecturas", async (t) => {
  const { pages, urls, delays } = familySource(t);
  pages.set(child.url, null);
  for (const cached of [load, boundedCache(load, 3)]) {
    const rows = [],
      notices = [];
    assert(await independientes(rows, [jaca], { ...q, date: "2027-01-19" }, cached, notices));
    assert.deepEqual(
      rows.map((x) => x.title),
      ["Bajo la ola"],
    );
    assert.match(notices.join(" "), /ficha de cine infantil/);
  }
  assert.deepEqual(urls, [cine, child.url, cine]);
  assert.deepEqual(delays, [1000]);
});
