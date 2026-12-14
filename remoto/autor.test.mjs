import test from "node:test";
import assert from "node:assert/strict";
import { autor, parseAutor } from "./autor.mjs";
import { calendar } from "./consulta.mjs";

const q = { date: "2027-01-19", cal: calendar("28", Date.parse("2027-01-18T12:00:00Z")) };
const princesa = {
  id: 16988767,
  nombre: "Cines Princesa",
  localidad_nombre: "Madrid",
  direccion: "Princesa 3",
  codigo_postal: "28008",
};
const albeniz = {
  id: 17097798,
  nombre: "Albéniz Multicines",
  localidad_nombre: "Málaga",
  direccion: "Calle de la Alcazabilla, 4",
  codigo_postal: "29015",
};
const base = "https://www.cinesrenoir.com/cine/cines-princesa/cartelera/";
const sur = "https://cinealbeniz.com/cartelera/";
const provider = {
  id: princesa.id,
  film: 1,
  title: "Nube de azul",
  hour: "12:34",
  version: "VOSE",
  ticket: "entrada-del-proveedor",
};
const load = async (_, __, fn) => fn();

function card(room = "01", version = "Original subtitulada a Castellano") {
  return `<div class="my-account-content d-lg-block"><div class="col-4">
    <a href="/pelicula/nube-de-azul/">Nube de azul [Ciclo de prueba]</a>
    <small>Versión ${version}</small><small>Duración 97 minutos</small></div>
    <div class="pase-cartelera"><span>sala ${room}</span><span>
    <a class="btn btn-evento" href="https://www.pillalas.com/pase/madrid/cines-princesa/nube-de-azul/5${room}/">
    12:34</a></span></div></div>`;
}
function madrid(...cards) {
  return `<link rel="canonical" href="${base}">
    <title>Cartelera para Martes 19 Enero 2027 de Cines Princesa | Web oficial</title>
    <p>Princesa, 3-5 - 28008 Madrid</p>
    <section class="shop_list_area"><h5>Pases de Cines Princesa para el martes 19 enero</h5>
    <select id="elige-dia"><option value="/cine/cines-princesa/cartelera/?fecha=${q.date}">
    Martes 19 Enero (seleccionado)</option></select>
    <div class="my-account-content d-lg-none">23:00</div>
    ${cards.join("") || card()}</section>`;
}
const malaga = `<link rel="canonical" href="${sur}"><title>Cine Albéniz - Cartelera</title>
  <span id="cinema-trigger-text">martes <strong>19</strong> de enero</span>
  <li class="cinema-option-item" data-value="${q.date}">martes 19 de enero</li>
  <div class="e-loop-item"><h2>Los dos ríos</h2><h2>Una directora</h2>
  <p class="loop-sesion-hoy-sala">Sesiones <span>11.05 h</span> / <span>13.55 h</span>
  (Presentación a cargo de 3 personas) | <span>Sala 2</span></p>
  <h2>2024</h2><h2>| Chile</h2><h2>Drama</h2><h2>Inglés</h2><h2>| VOSE</h2></div>
  <footer>Alcazabilla, 4 29015, Málaga</footer>`;

test("solo consulta una sede única con la huella completa del directorio", async () => {
  let called = false;
  for (const list of [
    [princesa, princesa],
    ...[
      { id: 1 },
      { nombre: "Cines" },
      { direccion: "Princesa 5" },
      { codigo_postal: "28009" },
      { localidad_nombre: "Otra" },
    ].map((x) => [{ ...princesa, ...x }]),
  ])
    assert.equal(
      await autor(
        [],
        list,
        q,
        async () => {
          called = true;
          return [];
        },
        [],
      ),
      false,
    );
  assert(!called);
});
test("la cabecera de Renoir, el día, la ficha y el pase deben concordar", async () => {
  for (const [from, to] of [
    ["19 Enero 2027", "18 Enero 2027"],
    ["para el martes", "para el lunes"],
    ["28008", "28009"],
    [q.date, "2027-01-20"],
    [base, sur],
    ["Cines Princesa", "Otro cine"],
    ["12:34", "24:00"],
    ["/madrid/cines-princesa/", "/madrid/otro/"],
    ["nube-de-azul/501/", "otra/501/"],
    ["pase-cartelera", "sin-pases"],
    ["97 minutos", "0 minutos"],
  ])
    await assert.rejects(parseAutor(madrid().replace(from, to), princesa.id, q), from);
});
test("distingue la ficha de escritorio, el ciclo y el identificador compartido con Python", async (t) => {
  const urls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    urls.push(url);
    assert.equal(init.redirect, "manual");
    return new Response(madrid(), { headers: { "Content-Type": "text/html" } });
  });
  const rows = [],
    notices = [];
  assert(await autor(rows, [princesa], q, load, notices));
  assert.deepEqual(urls, [base + "?fecha=" + q.date]);
  assert.equal(rows.length, 1);
  const x = rows[0];
  assert.deepEqual(
    [x.title, x.room, x.version, x.minutes, x.film],
    ["Nube de azul", "1", "VOSE", 97, 8091011889115645],
  );
  assert.equal(x.source, urls[0]);
  assert(x.checked && !x.ticket);
  assert.equal(x.cycle, "Ciclo de prueba");
  assert.match(notices.join(" "), /Ciclo de prueba/);
});
test("conserva salas y versiones simultáneas sin propagar una entrada a otros pases", async () => {
  const web = await parseAutor(madrid(card(), card("02", "Original Castellano"), card("03")), princesa.id, q);
  const rows = [{ ...provider, room: "1" }];
  assert(await autor(rows, [princesa], q, async () => web, []));
  assert.deepEqual(
    rows.map((x) => [x.room, x.version]),
    [
      ["1", "VOSE"],
      ["2", "Versión Original Castellano"],
      ["3", "VOSE"],
    ],
  );
  assert.deepEqual(
    rows.filter((x) => x.ticket).map((x) => [x.room, x.film]),
    [["1", 1]],
  );
});
test("subtítulos comerciales distintos no transfieren entradas", async () => {
  const web = await parseAutor(madrid(), princesa.id, q);
  const longer = { ...provider, title: "Nube de azul: la vuelta" };
  const rows = [longer],
    notices = [];
  await autor(rows, [princesa], q, async () => web, notices);
  assert.equal(rows.length, 1);
  assert(!rows[0].ticket);
  assert.match(notices.join(" "), /subtítulo/);
  for (const different of [{ version: "Doblada" }, { room: "3" }]) {
    const others = [{ ...longer, ...different }];
    await autor(others, [princesa], q, async () => web, []);
    assert.equal(others.length, 2);
    assert(!others.find((x) => x.source).ticket);
  }
});
test("Albéniz solo aporta la duración ante una coincidencia de ficha, título, año y dirección", async () => {
  const doc = malaga
    .replace("Los dos ríos", "Meditar")
    .replace("Una directora", "Sara G. Cortijo")
    .replace("2024", "2025")
    .replace(
      '<div class="e-loop-item">',
      '<div class="e-loop-item"><a href="https://cinealbeniz.com/pelicula/meditar/">Ver</a>',
    );
  const minutes = async (html) => (await parseAutor(html, albeniz.id, q)).map((r) => r.minutes);
  assert.deepEqual(await minutes(doc), [83, 83]);
  for (const [a, b] of [
    ["2025", "2024"],
    ["Sara G. Cortijo", "Otro nombre"],
    ["cinealbeniz.com/pelicula", "otro.invalid/pelicula"],
    ["Meditar", "Otra"],
  ])
    assert.deepEqual(await minutes(doc.replace(a, b)), [0, 0]);
});

test("Albéniz comprueba tanto el desplegable como la fecha visible", async () => {
  for (const [from, to] of [
    [q.date, "today"],
    ["19</strong>", "18</strong>"],
    ["13.55", "13.60"],
    ["29015", "29016"],
    ["Sesiones", "Sesiones hoy"],
    ["Sala 2", "Sala ?"],
  ])
    await assert.rejects(parseAutor(malaga.replace(from, to), albeniz.id, q), from);
  const today = { ...q, cal: calendar("29", Date.parse(q.date + "T09:00:00Z")) };
  assert.equal((await parseAutor(malaga.replace(q.date, "today"), albeniz.id, today)).length, 2);
});
test("una caída no borra el proveedor ni impide comprobar la otra sede", async (t) => {
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url.startsWith(base)) throw new Error("sin red");
    return new Response(malaga, { headers: { "Content-Type": "text/html" } });
  });
  const rows = [provider],
    notices = [];
  assert(await autor(rows, [princesa, albeniz], q, load, notices));
  assert.match(notices.join(" "), /Princesa/);
  assert(rows.includes(provider));
  const result = rows.filter((x) => x.id === albeniz.id);
  assert.deepEqual(
    result.map((x) => x.hour),
    ["11:05", "13:55"],
  );
  for (const x of result) {
    assert.deepEqual([x.year, x.minutes, x.room, x.version], [2024, 0, "2", "VOSE"]);
    assert.equal(x.source, sur + "?fecha_sesion=" + q.date);
    assert(!x.ticket);
  }
});
test("un cambio de esquema avisa sin borrar resultados generales", async (t) => {
  t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(madrid().replace("12:34", "pendiente"), { headers: { "Content-Type": "text/html" } }),
  );
  const rows = [provider],
    notices = [];
  assert.equal(await autor(rows, [princesa], q, load, notices), false);
  assert.deepEqual(rows, [provider]);
  assert(notices.length);
});
