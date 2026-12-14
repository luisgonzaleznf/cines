// Carteleras sintéticas. La única petición permitida es al simulador de la página pública.
import assert from "node:assert/strict";
import test from "node:test";
import { axion, parseAxion } from "./axion.mjs";
import { calendar } from "./consulta.mjs";
import { supplement } from "./contraste.mjs";

const site = {
  id: 706,
  nombre: "Cines Axion Cordoba",
  localidad_nombre: "Córdoba",
  direccion: "Avenida Arcángel S/N",
  codigo_postal: "14010",
};
const url = "https://cordoba.cinesaxion.com/index?pag=cartelera";
const q = { cal: calendar("14", Date.parse("2026-12-14T08:00:00Z")), date: "2026-12-15" };
const spider = "Spider-Man: Brand New Day (Reestreno)";

const script = (data) => "<script>addToJSON('s', " + JSON.stringify(data) + ")</script>";
function card(movie, title, days) {
  const summary = {};
  let grid = "";
  for (const [label, shows] of days) {
    grid += '<div class="fch-format">' + label + '</div><div class="sesiones-dia">';
    const data = {};
    for (const [number, hour, room, version] of shows) {
      const tag = version ? "(" + version + ")" : "";
      grid +=
        '<div class="grupo cont-ses" id-ses="' +
        number +
        '"><div>' +
        hour +
        "h<p>" +
        tag +
        "</p></div></div>";
      data["175-" + number] = {
        Id: number,
        IdRecinto: "175",
        Fecha: label,
        FechaSesion: label,
        Horatxt: hour,
        Hora: tag + " " + hour,
        Formato: tag,
        PasePrivado: 0,
        NombreEvento: title,
        Sala: String(room),
        IdSala: room,
      };
    }
    const sample = Object.keys(data)[0];
    summary[sample] = data[sample];
    grid += script(data) + "</div>";
  }
  return (
    '<div class="cartelera columna2"><div class="cartelera-titulo"><b><div class="ver-ficha" id-ficha="' +
    movie +
    '">' +
    title +
    '</div></b></div><div class="cartelera-imagen">' +
    '<a href="https://cordoba.cinesaxion.com/index?pag=ficha&evento=' +
    movie +
    '"><img id-ficha="' +
    movie +
    '"></a></div><div class="scroll lista-sesiones">' +
    grid +
    "</div>" +
    script(summary) +
    "</div>"
  );
}
function page(cards) {
  return (
    '<title>Córdoba | Cines Axion</title><div class="titulo-slider"><div class="ver-ficha" id-ficha="11">' +
    "Comprar</div></div>" +
    cards +
    '<div class="cartelera columna2 to-delete">#titulo-2#</div>' +
    '<div id="proximamente">Dune: Parte Tres 19:15h</div><!-- <div class="cont-ses">17:50h</div> -->' +
    '<input id="idPag" value="cartelera"><input id="idRecinto" value="175">'
  );
}
const sample = page(
  card(11, "El faro", [
    ["31/12/2027", [[101, "17:15", 2, ""]]],
    [
      "01/01/2028",
      [
        [102, "20:30", 9, "VOSE"],
        [103, "20:30", 4, ""],
      ],
    ],
  ]),
);
const old = (title, hour) => ({ id: 706, film: 35, title, hour, ticket: "venta", minutes: 94 });

function fixture(t) {
  const env = { calls: [], html: sample, saved: new Map() };
  t.mock.method(globalThis, "fetch", async (source, options) => {
    env.calls.push(source);
    assert.equal(source, url);
    assert.equal(options.method, "GET");
    assert.equal(options.redirect, "manual");
    return new Response(env.html, { status: env.html ? 200 : 503, headers: { "content-type": "text/html" } });
  });
  env.cached = async (label, ttl, load) => {
    assert.equal(ttl, 1800);
    if (!env.saved.has(label)) env.saved.set(label, await load());
    return env.saved.get(label);
  };
  return env;
}

test("Axion requiere coincidencia de ficha y cartel antes de completar una duración", async () => {
  const doc = page(card(11, "DOS + DOS", [["15/12/2026", [[104, "17:15", 3, ""]]]]))
    .replace("evento=11", "evento=1537")
    .replace(
      "<img id-ficha",
      '<img src="https://cordoba.cinesaxion.com/obj/LCinesD_dat/eventos/JPg001ky.jpg" id-ficha',
    );
  assert.equal((await parseAxion(706, doc, q))[0].minutes, 85);
  assert(!(await parseAxion(706, doc.replace("JPg001ky", "otro"), q))[0].minutes);
});

test("Axion conserva el día, las versiones y las salas sin reutilizar enlaces", async (t) => {
  const { calls, saved, cached } = fixture(t);
  const rows = [],
    previous = [];
  const cal = calendar("14", Date.parse("2027-12-31T12:00Z"));
  assert.equal(await axion(rows, [site], { cal, date: "2028-01-01" }, cached, []), true);
  assert.deepEqual(
    rows.map((x) => [x.hour, x.version, x.room]),
    [
      ["20:30", "VOSE", "9"],
      ["20:30", "", "4"],
    ],
  );
  assert.ok(rows.every((x) => x.source === url && x.checked && !x.ticket));
  assert.equal(await axion(previous, [site], { cal, date: "2027-12-31" }, cached, []), true);
  assert.deepEqual(
    previous.map((x) => [x.hour, x.film]),
    [["17:15", rows[0].film]],
  );
  assert.doesNotMatch(JSON.stringify([...saved.values()]), /IdRecinto|id-ses/);
  assert.deepEqual(calls, [url]);
});

test("Axion corrige una discrepancia de la guía solo para el cine y la jornada verificados", async (t) => {
  const env = fixture(t);
  const hours = Array.from({ length: 9 }, (_, i) => 14 + i + ":00");
  env.html = page(
    card(11, "El faro", [["15/12/2026", hours.map((h, i) => [101 + i, h, 5, ""])]]) +
      card(12, spider, [["15/12/2026", [[120, "22:10", 4, ""]]]]),
  );
  const other = [
    { ...old("Otra", "19:15"), id: 680 },
    { ...old("Otra", "19:15"), date: "2026-12-16" },
  ];
  const rows = [...hours.map((h) => old("El faro", h)), old("Dune", "19:15"), ...other],
    notices = [];
  assert.equal(await axion(rows, [site], q, env.cached, notices), true);
  assert.deepEqual(
    rows.filter((x) => x.title === "Otra"),
    other,
  );
  const local = rows.filter((x) => x.id === 706 && (!x.date || x.date === q.date));
  assert.equal(local.length, 10);
  assert.ok(local.every((x) => x.source === url));
  assert.deepEqual(
    local.filter((x) => x.title !== "El faro").map((x) => [x.title, x.hour, x.ticket]),
    [[spider, "22:10", undefined]],
  );
  assert.ok(local.filter((x) => x.title === "El faro").every((x) => x.film === 35 && x.ticket === "venta"));
  assert.match(notices[0], /discrepancias/);
});

test("Axion no retira pases por una preventa, fecha ausente, lectura parcial o error HTTP", async (t) => {
  const env = fixture(t);
  const original = old("La isla", "19:30");
  for (const html of [sample, sample.replace('id-ses="102"', 'id-ses="104"'), ""]) {
    env.saved.clear();
    env.html = html;
    const rows = [{ ...original }],
      notices = [];
    assert.equal(await axion(rows, [site], q, env.cached, notices), false);
    assert.deepEqual(rows, [original]);
    assert.ok(notices.length);
  }
  env.html = page(card(11, spider, [["15/12/2026", [[120, "22:10", 4, ""]]]]));
  const rows = [{ ...original }],
    notices = [];
  assert.equal(await axion(rows, [site], q, env.cached, notices), true);
  assert.deepEqual(rows[0], original);
  assert.match(notices[0], /sin confirmar/);
});

test("Axion conserva la jornada siguiente aunque ya no haya pases de hoy en alguna ficha", async (t) => {
  const env = fixture(t);
  env.html = page(
    card(11, "El faro", [
      ["14/12/2026", [[101, "22:15", 2, ""]]],
      ["15/12/2026", [[102, "18:15", 2, ""]]],
    ]) + card(12, spider, [["15/12/2026", [[103, "22:10", 4, ""]]]]),
  );
  const rows = [];
  assert.equal(await axion(rows, [site], q, env.cached, []), true);
  assert.deepEqual(
    rows.map((x) => [x.date, x.hour]),
    [
      [q.date, "18:15"],
      [q.date, "22:10"],
    ],
  );
});

test("Axion no retira el décimo pase si la propia página solo publica nueve y no hay sustituto", async (t) => {
  const env = fixture(t);
  const hours = Array.from({ length: 9 }, (_, i) => 14 + i + ":00");
  env.html = page(card(11, "El faro", [["15/12/2026", hours.map((h, i) => [101 + i, h, 5, ""])]]));
  const missing = old("La isla", "19:15");
  const rows = [...hours.map((h) => old("El faro", h)), { ...missing }],
    notices = [];
  assert.equal(await axion(rows, [site], q, env.cached, notices), true);
  assert.equal(rows.length, 10);
  assert.ok(rows.some((x) => x.title === missing.title && x.ticket === missing.ticket));
  assert.match(notices[0], /sin confirmar/);
});

test("Axion sin web exige un pase alternativo en la segunda guía y avisa sin atribuirle venta", async () => {
  const common = Array.from({ length: 28 }, (_, i) =>
    old("Obra " + i, 15 + Math.floor(i / 4) + ":" + String(15 * (i % 4)).padStart(2, "0")),
  );
  const extra = old("Dune", "19:15"),
    replacement = old("Spider-Man", "22:10");
  const source = "https://tucine.app/cine/1968-cines-axion-cordoba/";
  async function consult(items) {
    const rows = structuredClone([...common, extra]),
      notices = [];
    const cached = async (label) => {
      if (label.startsWith("axion-")) throw new Error();
      assert.equal(label, "guia-706-" + q.date);
      return items.map(({ ticket, ...x }) => ({
        ...x,
        source,
        date: q.date,
        checked: "2026-12-14T20:33:04Z",
      }));
    };
    assert.equal(await axion(rows, [site], q, cached, notices), false);
    assert.equal(await supplement(rows, [site], q, cached, notices), true);
    return { rows, notices };
  }
  const { rows, notices } = await consult([...common, replacement]);
  assert.equal(rows.length, 29);
  assert.ok(!rows.some((x) => x.title === extra.title));
  const found = rows.find((x) => x.title === replacement.title);
  assert.ok(found.unverified && !found.ticket && found.source === source);
  assert.ok(notices.some((n) => n.includes("Dune 19:15")));
  assert.match(notices[0], /no está disponible/);
  for (const items of [common, [...common.slice(1), replacement]]) {
    const result = await consult(items);
    assert.ok(result.rows.some((x) => x.title === extra.title && x.ticket === extra.ticket));
  }
});

test("Axion distingue una página incoherente de una fuente no disponible", async (t) => {
  const env = fixture(t);
  env.html = "<html></html>";
  const notices = [];
  assert.equal(await axion([], [site], q, env.cached, notices), false);
  assert.match(notices[0], /no permite validar/);
});

test("Axion rechaza pases privados, fallos de identidad y fichas incoherentes", async () => {
  for (const [a, b] of [
    ["Córdoba |", "Reus |"],
    ['value="175"', 'value="176"'],
    ['value="cartelera"', 'value="proximamente"'],
    ["cordoba.cinesaxion", "reus.cinesaxion"],
    ['id-ficha="11"', 'id-ficha="30"'],
    ['id-ses="102"', 'id-ses="101"'],
    ["20:30h", "20:35h"],
    ["(VOSE)</p>", "</p>"],
    ["01/01/2028</div>", "02/01/2028</div>"],
    ['"PasePrivado":0', '"PasePrivado":1'],
    ['"IdRecinto":"175"', '"IdRecinto":"140"'],
    ['"NombreEvento":"El faro"', '"NombreEvento":"Otra"'],
    ['"IdSala":2', '"IdSala":3'],
    ["addToJSON('s', {", "addToJSON('s', {bad"],
    ['class="sesiones-dia"', 'class="otra"'],
    ["</div><script>", "</div><div></div><script>"],
  ])
    await assert.rejects(parseAxion(706, sample.replace(a, b), q), a);
});

test("Axion requiere la zona de Madrid y una hora local inequívoca", async () => {
  await assert.rejects(parseAxion(706, sample, { cal: calendar("35", Date.now()) }));
  for (const label of ["31/02/2028", "26/03/2028", "29/10/2028"]) {
    const html = page(card(11, "El faro", [[label, [[101, "02:30", 4, ""]]]]));
    await assert.rejects(parseAxion(706, html, q), label);
  }
});

test("Axion ignora sedes distintas o duplicadas antes de consultar la web", async (t) => {
  const { calls, cached } = fixture(t);
  for (const cinemas of [
    [site, site],
    [{ ...site, codigo_postal: "14011" }],
    [{ ...site, recinto_id: "cc-680" }],
    [{ ...site, direccion: "Otra calle" }],
    [{ ...site, id: 680 }],
  ])
    assert.equal(await axion([], cinemas, q, cached, []), false);
  assert.deepEqual(calls, []);
});
