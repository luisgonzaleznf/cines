import assert from "node:assert/strict";
import test from "node:test";
import { validate, sessions } from "./consulta.mjs";
import { releases, ticket } from "./catalogo.mjs";
import { broadway, mergeSchedule } from "./broadway.mjs";
import { parseFilm, reconcile } from "./vandyck.mjs";
const now = Date.parse("2026-12-14T11:00:00Z");
const query = (name, args = {}) =>
  validate(name, { ciudad: "Salamanca", fecha: "mañana", ...args }, false, now);
const movie = { film: 7, title: "El faro", year: 2026, hour: "21:45", version: "Doblada", minutes: 95 };
const link = "https://www.carteleracines.es/tickets/click/";
test("Al paginar solo se avisa de duraciones e idiomas ausentes en los resultados visibles", () => {
  const cinemas = [{ id: 15, nombre: "Sala", distancia_km: 2, localidad_nombre: "Salamanca" }];
  const rows = [
    { ...movie, id: 15 },
    { ...movie, hour: "22:00", id: 15, version: "", minutes: 0 },
  ];
  for (const inicio of [0, 1]) {
    const notices = [];
    const answer = sessions(query("buscar_sesiones", { limite: 1, inicio }), rows, cinemas, notices);
    assert.equal(answer.sesiones.length, 1);
    assert.equal(
      notices.some((note) => note.includes("Sin duración confirmada")),
      inicio === 1,
    );
    assert.equal(
      notices.some((note) => note.includes("comprueba el idioma")),
      inicio === 1,
    );
    if (inicio === 1) assert.equal(answer.sesiones[0].regreso_estimado, undefined);
  }
});
test("La explicación de los descartes distingue uno de varios pases", () => {
  const cinemas = [{ id: 15, nombre: "Sala", distancia_km: 2, localidad_nombre: "Salamanca" }];
  for (const [hours, expected] of [
    [["18:15"], "Se ha omitido un pase por falta de duración confirmada."],
    [["18:15", "19:45"], "Se han omitido 2 pases por falta de duración confirmada."],
  ]) {
    const notices = [];
    const rows = hours.map((hour) => ({ ...movie, hour, id: 15, minutes: 0 }));
    const answer = sessions(query("buscar_sesiones", { antes_de: "23:00" }), rows, cinemas, notices);
    assert.equal(answer.total_encontrado, 0);
    assert.ok(notices.includes(expected));
  }
});
test("En cualquier cine dos salas, versiones o entradas no son una venta única", () => {
  for (const id of [11, 153, 190, 610, 9011, 1728473]) {
    const cinemas = [{ id, nombre: "Sala", distancia_km: 2, localidad_nombre: "Salamanca" }];
    const first = { ...movie, id, room: "1", ticket: link + "a" };
    const rows = [
      first,
      { ...first },
      { ...first, version: "VOSE" },
      { ...first, room: "2" },
      { ...first, ticket: link + "b" },
    ];
    for (const name of ["buscar_sesiones", "plan_movie", "compare_sessions"]) {
      const result = sessions(query(name, { limite: 10 }), rows, cinemas, []);
      assert.equal(result.total_encontrado, 4);
      assert.equal(result.sesiones.filter((x) => x.sala === "2").length, 1);
    }
    const t = ticket(
      sessions(query("get_ticket_link", { pelicula: "El faro" }), [first, rows[4]], cinemas, []),
      [],
    );
    assert.equal(t.estado, "varias_sesiones");
    assert(!t.entrada);
    assert.equal(releases(query("get_releases", { dias: 1 }), rows, []).peliculas[0].sesiones, 4);
  }
});
test("Broadway marca solo los horarios discrepantes de títulos con desglose ese día", async () => {
  const q = { date: "2026-12-17" };
  const raw = { ...movie, date: q.date, id: 610, ticket: link, hour: "16:40" };
  const rows = [
    raw,
    { ...raw, hour: "20:40" },
    { ...raw, title: "La casa" },
    { ...raw, id: 7 },
    { ...raw, date: "2026-12-14" },
  ];
  const notes = [];
  const cached = async () => ({ covered: true, rows: [{ ...movie, id: 610, hour: "20:40", date: q.date }] });
  assert(await broadway(rows, q, cached, notes));
  assert.equal(rows.filter((x) => x.unverified && !x.ticket).length, 1);
  assert.equal(rows.filter((x) => x.ticket).length, 4);
  assert.equal(raw.ticket, link);
  assert(notes.some((n) => n.includes("16:40")));
});

test("Una sesión de Broadway conserva la entrada solo en la versión correcta", () => {
  const a = { ...movie, id: 610, ticket: link + "a", room: "1" };
  const b = { ...movie, id: 610, version: "VOSE" };
  for (const alternatives of [
    [b, movie],
    [movie, b],
  ]) {
    const rows = [a];
    mergeSchedule(
      rows,
      alternatives.map((x) => ({ ...x, id: 610 })),
      [],
    );
    assert.equal(rows.length, 2);
    assert.equal(rows.find((x) => x.version === "VOSE").ticket, undefined);
    assert.equal(rows.find((x) => x.version === "Doblada").ticket, a.ticket);
  }
});
test("Una entrada sin versión no puede atribuirse a la primera variante", () => {
  const rows = [{ ...movie, id: 610, ticket: link + "a", version: "" }];
  mergeSchedule(
    rows,
    [
      { ...movie, id: 610 },
      { ...movie, id: 610, version: "VOSE" },
    ],
    [],
  );
  assert.equal(rows.length, 2);
  assert(rows.every((r) => !r.ticket));
});
test("Una ficha única distingue dos idiomas a la misma hora aunque JSON-LD vaya en orden inverso", () => {
  const root = "https://salamanca.cinesvandyck.com",
    url = root + "/el-faro";
  const cinema = {
    "@type": "MovieTheater",
    "@id": root + "#cinema",
    address: { addressLocality: "Salamanca" },
  };
  const event = {
    "@type": "ScreeningEvent",
    location: { "@id": cinema["@id"] },
    workPresented: { "@id": url },
    startDate: "2026-12-15T21:45:00+01:00",
    offers: { availability: "https://schema.org/InStock" },
  };
  const film = {
    "@type": "Movie",
    "@id": url,
    url,
    name: "El faro",
    datePublished: "2026-12-18",
    duration: "PT95M",
    event: [
      { ...event, subtitleLanguage: "Castellano" },
      { ...event, inLanguage: "Castellano" },
    ],
  };
  const visible = ["DOBLADA", "VOSE (Inglés)"]
    .map((v) => `<a x-show="!isPast('20261215214500')"><time>21:45</time><small>${v}</small></a>`)
    .join("");
  const html = `<h1>El faro</h1><script type="application/ld+json">${JSON.stringify({ "@graph": [cinema, film] })}</script><section class="performances-vert">${visible}</section>`;
  const parsed = parseFilm(html, "el-faro", "el faro", query("buscar_sesiones"));
  for (const version of ["", "Doblada", "V.O.S.E."]) {
    const rows = reconcile([{ ...movie, id: 17103630, version, ticket: link + "a" }], [parsed]);
    assert.equal(rows.length, 2);
    assert.deepEqual(rows.map((x) => x.version).sort(), ["Doblada", "VOSE"]);
    assert.equal(rows.filter((x) => x.ticket).length, version ? 1 : 0);
  }
});
