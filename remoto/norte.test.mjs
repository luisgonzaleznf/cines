import test from "node:test";
import assert from "node:assert/strict";
import { calendar, validate } from "./consulta.mjs";
import { norte, parseNorte } from "./norte.mjs";
import { consult } from "./worker.mjs";

const q = { date: "2026-12-15", cal: calendar("36", Date.parse("2026-12-14T11:00:00Z")) };
const first = {
  id: 609,
  nombre: "Multicines Norte",
  localidad_nombre: "Vigo",
  direccion: "Vía Norte, 22",
  codigo_postal: "36204",
  recinto_id: "cc-609",
};
const second = { ...first, id: 15843582, direccion: "Rúa Vía Nte., 22", recinto_id: "cc-15843582" };
const home = "https://multicinesnorte.eu/";
const head = `<title>Multicines Norte | Cine de autor y alternativo de Vigo</title>
<link rel="canonical" href="${home}"><h1>Cartelera de la semana</h1>`;
const card = `<div class="full_section_inner"><div>
<img class="vc_single_image-img" src="${home}wp-content/uploads/2026/12/el-faro.jpg" alt="el-faro" title="el-faro">
<p><b>El faro</b></p><p>Dirección Ana</p><p>Duración: 1h32min.</p>
<table>
<tr><td>Martes 15</td><td style="color:red">17:00h</td><td>22:00h <strong>VOSE</strong></td><td>17:00h</td></tr>
<tr><td>Miércoles16</td><td>Sin función</td></tr>
<tr><td>Jueves 17 de Dic.</td><td>15:45h</td></tr>
<tr><td>.</td><td>11:00h</td></tr>
<tr><td>Martes 15</td><td hidden>12:00h</td><td>26:00h</td><td>13:15h a 15:10h</td></tr>
<tr style="display:none"><td>Martes 15</td><td>10:00h</td></tr></table>
<a href="https://example.org/venta">18:00h</a></div></div>`;
const split = `<div class="full_section_inner">
<img class="vc_single_image-img" src="${home}wp-content/uploads/2026/11/rio-12.jpg" alt="rio-12" title="rio-12">
<p>Horarios de la semana</p><table><tr><td>Martes 15 de diciembre</td><td>22:00h</td></tr></table></div>
<div class="full_section_inner"><table class="alignleft"><tr><td>Río</td><td>Director Luis</td>
<td>Duración: Drama</td></tr></table></div>`;

function mockHome(t) {
  const cache = new Map(),
    urls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    urls.push(url);
    assert.equal(init.redirect, "manual");
    return new Response(head + card + split, { headers: { "Content-Type": "text/html" } });
  });
  const cached = async (label, seconds, load) => {
    assert.equal(seconds, 900);
    if (!cache.has(label)) cache.set(label, await load());
    return cache.get(label);
  };
  return { cached, urls };
}

test("Una portada para dos fichas sin duplicar, atribuir venta ni inferir idioma", async (t) => {
  const { cached, urls } = mockHome(t);
  const rows = [],
    notices = [];
  assert(await norte(rows, [second, first], q, cached, notices));
  assert.deepEqual(
    rows.map((x) => [x.title, x.hour, x.version, x.minutes, x.film]),
    [
      ["El faro", "17:00", "", 92, 8140236607160857],
      ["El faro", "22:00", "VOSE", 92, 8140236607160857],
      ["Río", "22:00", "", 0, 8217125446794025],
    ],
  );
  for (const x of rows) {
    assert.equal(x.id, 609);
    assert.equal(x.source, home);
    assert(!x.ticket && !x.room);
  }
  assert.match(notices.join(" "), /una sola vez/);
  const other = [];
  assert(await norte(other, [second], { ...q, pelicula: "ri" }, cached, []));
  assert.deepEqual(
    other.map((x) => [x.id, x.title]),
    [[15843582, "Río"]],
  );
  assert.equal(rows.at(-1).id, 609);
  const third = [];
  assert(await norte(third, [first], { ...q, date: "2026-12-17" }, cached, []));
  assert.deepEqual(
    third.map((r) => r.hour),
    ["15:45"],
  );
  const empty = [];
  assert.equal(await norte(empty, [first, second], { ...q, date: "2026-12-16" }, cached, notices), false);
  assert.deepEqual(empty, []);
  assert.match(notices.at(-1), /no muestra pases/);
  assert.deepEqual(urls, [home]);
});

test("El directorio conserva ambas fichas y la consulta por ID respeta la selección", async (t) => {
  const { cached, urls } = mockHome(t);
  const store = async (label, ttl, load) => {
    if (label.startsWith("cines-"))
      return [
        { ...first, distancia_km: 1.232 },
        { ...second, distancia_km: 1.233 },
      ];
    if (label.startsWith("sesiones-")) return [];
    return cached(label, ttl, load);
  };
  const ask = (name, args) =>
    consult(
      validate(name, { ciudad: "Vigo", fecha: q.date, ...args }, false, Date.parse("2026-12-14T11:00:00Z")),
      store,
    );
  const both = await ask("get_cinema", { cine: "Multicines Norte" });
  assert.deepEqual(
    both.cines.map((x) => x.id),
    [609, 15843582],
  );
  assert.equal(both.sesiones_publicadas, undefined);
  assert.deepEqual((await ask("buscar_sesiones", { cine: "Norte de otro lugar" })).sesiones, []);
  assert.deepEqual(urls, []);
  const detail = await ask("get_cinema", { cine_id: 15843582 });
  assert.equal(detail.sesiones_publicadas, 3);
  for (const [filters, id] of [
    [{ cine: "Norte" }, 609],
    [{ recinto_id: "cc-15843582" }, 15843582],
  ]) {
    const rows = (await ask("buscar_sesiones", filters)).sesiones;
    assert.deepEqual(
      rows.map((x) => x.cine_id),
      [id, id, id],
    );
    assert(rows.every((x) => x.fuente_sesion === home && !x.entrada));
  }
  assert.deepEqual(urls, [home]);
});

test("Si hay pases en alguna ficha se conservan las ventas y salas del proveedor", async (t) => {
  const { cached, urls } = mockHome(t);
  for (const ids of [[609], [15843582], [609, 15843582]]) {
    const original = ids.map((id) => ({
      id,
      date: q.date,
      room: "Sala 1",
      ticket: "https://example.org/" + id,
    }));
    const rows = structuredClone(original),
      notices = [];
    assert.equal(
      await norte(rows, [first, second], { ...q, pelicula: "Otra película" }, cached, notices),
      false,
    );
    assert.deepEqual(rows, original);
    assert.match(notices.join(" "), /sin agrupar/);
  }
  assert.deepEqual(urls, []);
  const rows = [
    { id: 609, date: "2026-12-14" },
    { id: 2, date: q.date },
  ];
  assert(await norte(rows, [first, second], q, cached, []));
  assert.equal(rows.length, 5);
});

test("Se exige identidad exacta y se excluyen estrenos", async (t) => {
  const { cached, urls } = mockHome(t);
  for (const edits of [
    { nombre: "Cine Norte" },
    { localidad_nombre: "Viveiro" },
    { direccion: "Vía Norte, 23" },
    { codigo_postal: "36201" },
    { recinto_id: "cc-609" },
  ])
    assert.equal(await norte([], [first, { ...second, ...edits }], q, cached, []), false);
  assert.equal(await norte([], [first, first], q, cached, []), false);
  assert.equal(await norte([], [{ ...first, id: 999 }], q, cached, []), false);
  assert.equal(await norte([], [first], { ...q, estrenos: true }, cached, []), false);
  assert.deepEqual(urls, []);
});

test("Norte usa la duración del ICAA solo si el cartel coincide y la sala no da minutos", async () => {
  const html =
    head +
    card
      .replace("2026/12/el-faro.jpg", "2026/11/el_director-562682472-large-250x350.jpg")
      .replaceAll('="el-faro"', '="el_director-562682472-large"')
      .replace("El faro", "El Director")
      .replace("1h32min.", "Drama");
  const [row] = await parseNorte(html, q);
  assert.equal(row.minutes, 115);
  assert(row.duration_source.endsWith("pelicula=191923"));
  assert.equal((await parseNorte(html.replace("250x350", "300x450"), q))[0].minutes, 0);
  assert.equal((await parseNorte(html.replace("Drama", "1h59min."), q))[0].minutes, 119);
});
test("No se usan carteles antiguos ni horas sin día confirmado", async () => {
  for (const label of ["Martes", "15", "Lunes 15", "Martes 15 de enero", "Martes 15 o 16", ""])
    assert.deepEqual(await parseNorte(head + split.replace("Martes 15 de diciembre", label), q), [], label);
  for (const [a, b] of [
    ["2026/11", "2025/11"],
    ["2026/11", "2027/01"],
    [">Río<", ">Otra<"],
    ['title="rio-12"', 'title="otra"'],
    ["<table>", "<table hidden>"],
  ])
    assert.deepEqual(await parseNorte(head + split.replace(a, b), q), [], a);
  assert.deepEqual(await parseNorte(head + "<div hidden>" + card + "</div>", q), []);
  assert.deepEqual(await parseNorte(head + card.replace("<div>", "<div hidden>"), q), []);
  for (const hidden of [
    split.replace("22:00h", "<span hidden>22:00h</span>"),
    split.replace("<table>", "<table><tbody hidden>").replace("</table>", "</tbody></table>"),
    split.replace('<table class="alignleft">', '<table hidden class="alignleft">'),
  ])
    assert.deepEqual(await parseNorte(head + hidden, q), []);
});

test("Se rechaza otra portada y se avisa si la fuente falla", async () => {
  for (const text of [home, "Vigo", "Cartelera de la semana"])
    await assert.rejects(parseNorte(head.replace(text, "otra") + card, q));
  const notices = [],
    rows = [];
  const failed = async () => {
    throw new Error("Sin respuesta");
  };
  assert.equal(await norte(rows, [first], q, failed, notices), false);
  assert.deepEqual(rows, []);
  assert.match(notices.join(" "), /No se pudo comprobar/);
});

test("Un concierto solo usa la fecha y versión de la tabla", async () => {
  const special = card.replace(
    "<p>Dirección Ana</p>",
    "<p>Lunes 14 a las 12:00h</p>" + "<ul><li>Género: Concierto</li><li>Duración: 65 minutos</li></ul>",
  );
  const rows = await parseNorte(head + special, q);
  assert.deepEqual(
    rows.map((r) => [r.date, r.minutes]),
    [
      [q.date, 65],
      [q.date, 65],
      ["2026-12-17", 65],
    ],
  );
});
