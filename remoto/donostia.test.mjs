import test from "node:test";
import assert from "node:assert/strict";
import { validate, sessions } from "./consulta.mjs";
import { boundedCache } from "./fuentes.mjs";
import { donostia, parseDonostia } from "./donostia.mjs";
import { consult } from "./worker.mjs";

const now = Date.parse("2026-12-27T09:00:00Z");
const args = { ciudad: "Donostia / San Sebastián", fecha: "2027-01-03" };
const q = validate("buscar_sesiones", args, false, now);
const first = "https://api.euskadi.eus/culture/events/v1.0/events/byDate/2027/1/3/byMunicipality/20/82";
const site = {
  id: 2000000004,
  recinto_id: "es-donostia-principal",
  nombre: "Teatro Principal de Donostia",
  localidad_nombre: args.ciudad,
  adaptador: "donostia",
  distancia_km: 0.6,
  url_cartelera: "https://www.donostiakultura.eus/es/visitanos/teatros-salas/teatro-principal",
};
const event = {
  id: "2026120100000001",
  type: 9,
  typeEs: "Cine y audiovisuales",
  nameEs: 'Cine de invierno: "Bajo la ola" + "El faro"',
  startDate: "2027-01-03T00:00:00Z",
  endDate: "2027-01-03T00:00:00Z",
  openingHoursEs: "18:45",
  openingHoursEu: "18:45",
  language: "EU",
  descriptionEs: "<p>Dos películas de 90 y 82 min.</p>",
  provinceNoraCode: "20",
  municipalityNoraCode: "82",
  municipalityEs: "Donostia / San Sebastián",
  establishmentEs: "Teatro Principal de Donostia (Antzoki Zaharra)",
  urlNameEs: "Teatro Principal de Donostia (Antzoki Zaharra)",
  urlEventEs: "https://www.donostiakultura.eus/es/visitanos/teatros-salas/teatro-principal",
  sourceNameEs: "Donostia Kultura",
  sourceUrlEs: "https://www.donostiakultura.eus/es/agenda/cine-de-invierno",
  purchaseUrlEs: "https://www.donostiakultura.eus/es/agenda/cine-de-invierno",
};

function page(number, total, ...events) {
  const count = Math.min(20, total - (number - 1) * 20);
  const others = Array.from({ length: count - events.length }, (_, i) => ({
    type: 3,
    id: String(number * 100 + i).padStart(16, "0"),
  }));
  return {
    totalItems: total,
    totalPages: Math.ceil(total / 20),
    currentPage: number,
    items: [...events, ...others],
  };
}

function fixture(t, pages) {
  const urls = [],
    cache = new Map();
  t.mock.method(globalThis, "fetch", async (address, init) => {
    urls.push(address);
    assert.equal(init.redirect, "manual");
    assert.equal(init.method, "GET");
    assert.equal(init.headers.Accept, "application/json");
    const data = pages[Number(new URL(address).searchParams.get("_page") || 1) - 1];
    if (data instanceof Error) throw data;
    return Response.json(data);
  });
  const store = async (label, ttl, load) => {
    if (!cache.has(label)) cache.set(label, await load());
    return cache.get(label);
  };
  return { urls, cache, store };
}

test("Una sesión doble, tres páginas y cinco unidades en frío sin inventar idioma, metraje ni venta", async (t) => {
  const { urls, store } = fixture(t, [page(1, 54), page(2, 54), page(3, 54, event)]);
  const cached = boundedCache(store),
    notices = [];
  const rows = await donostia(site, q, cached, notices);
  assert.equal(48 - cached.remaining(), 5);
  assert.deepEqual(urls, [first, first + "?_page=2", first + "?_page=3"]);
  assert.equal(rows.length, 1);
  const [row] = rows;
  assert.deepEqual(
    [row.id, row.film, row.title, row.hour, row.date],
    [site.id, 8214844951791243, event.nameEs, "18:45", q.date],
  );
  assert.deepEqual(
    [row.source, row.film_page, row.version, row.minutes],
    [site.url_cartelera, event.sourceUrlEs, "", 0],
  );
  assert(!row.ticket);
  assert.match(notices.join(" "), /Gobierno Vasco/);
  for (const pelicula of ["Bajo la ola", "El faro"]) {
    const query = validate("buscar_sesiones", { ...args, pelicula }, false, now);
    const items = await donostia(site, query, cached, []);
    const result = sessions(query, items, [site], []);
    assert.equal(result.sesiones.length, 1);
    const [item] = result.sesiones;
    assert(!item.fin_estimado && !item.entrada && !item.duracion_min);
    assert.equal(item.ficha_cine, event.sourceUrlEs);
  }
  assert.equal(urls.length, 3);
});

test("Sede, actividad, fechas, hora y enlaces deben corresponder al Teatro Principal", async () => {
  const changes = [
    { type: 1 },
    { typeEs: "Festival" },
    { typeEs: ["Cine y audiovisuales"] },
    { municipalityNoraCode: "19" },
    { provinceNoraCode: "48" },
    { municipalityEs: "Bilbao" },
    { establishmentEs: "Tabakalera" },
    { urlNameEs: "Otra sala" },
    { urlEventEs: "https://example.org/teatro" },
    { sourceNameEs: "Otra guía" },
    { sourceUrlEs: "https://www.donostiakultura.eus.example.org/es/agenda/cine" },
    { sourceUrlEs: event.sourceUrlEs + "?compra=1" },
    { id: 2026120100000001 },
    { nameEs: "(Cancelado) Cine" },
    { nameEu: "(Bertan behera) Zinema" },
    { nameEs: "<b>Nombre</b>" },
    { startDate: "2027-01-02T00:00:00Z" },
    { endDate: "2027-01-04T00:00:00Z" },
    { openingHoursEu: "18:30" },
    { openingHoursEs: "18:45 - 21:30" },
    { openingHoursEs: "25:00", openingHoursEu: "25:00" },
    { openingHoursEs: null },
  ];
  for (const change of changes) {
    const result = await parseDonostia(page(1, 1, { ...event, ...change }), q, 1);
    assert.deepEqual(result.rows, [], JSON.stringify(change));
  }
  for (const change of [
    { id: 1 },
    { recinto_id: "otro" },
    { adaptador: "otro" },
    { nombre: "Otra sala" },
    { url_cartelera: "https://example.org/" },
  ])
    await assert.rejects(donostia({ ...site, ...change }, q, async () => ({ rows: [], notices: [] }), []));
});

test("Un fallo o cambio de página conserva los pases previos con aviso en caché", async (t) => {
  const pages = [page(1, 21, event), new Error("Sin respuesta")];
  const { urls, store, cache } = fixture(t, pages);
  for (const failed of [pages[1], page(1, 21), page(2, 22), { ...page(2, 21), items: [] }]) {
    cache.clear();
    pages[1] = failed;
    for (let i = 0; i < 2; i++) {
      const notices = [];
      const rows = await donostia(site, q, boundedCache(store), notices);
      assert.equal(rows.length, 1);
      assert.match(notices.join(" "), /página 2/);
    }
  }
  assert.equal(urls.length, 8);
});

test("La ciudad y el alias conservan el aviso al reutilizar la agenda", async (t) => {
  const { urls, store } = fixture(t, [page(1, 21, event), new Error("Sin respuesta")]);
  const cached = async (label, ttl, load) => (label.startsWith("cines-") ? [] : store(label, ttl, load));
  for (const filters of [{}, { cine: "Antzoki Zaharra", pelicula: "El faro" }]) {
    const query = validate("buscar_sesiones", { ...args, ...filters }, false, now);
    const result = await consult(query, cached);
    assert.equal(result.sesiones.length, 1);
    assert.equal(result.sesiones[0].cine_id, site.id);
    assert.match(result.avisos.join(" "), /página 2/);
    assert.match(result.avisos.join(" "), /Gobierno Vasco/);
  }
  assert.equal(urls.length, 2);
});

test("El límite de cuatro páginas se comunica y los eventos repetidos cuentan una vez", async (t) => {
  const other = { ...event, id: "2026120100000002", nameEs: "Otro programa" };
  const { urls, store } = fixture(t, [
    page(1, 81, event),
    page(2, 81, event),
    page(3, 81),
    page(4, 81, other),
  ]);
  const notices = [],
    cached = boundedCache(store);
  const rows = await donostia(site, q, cached, notices);
  assert.equal(urls.length, 4);
  assert.equal(48 - cached.remaining(), 6);
  assert.deepEqual(
    rows.map((r) => r.title),
    [event.nameEs, "Otro programa"],
  );
  assert.match(notices.join(" "), /4 de 5/);
});

test("Agotar el presupuesto de una consulta no deja truncada la siguiente", async (t) => {
  const { store, cache, urls } = fixture(t, [page(1, 21, event), page(2, 21)]);
  const notices = [];
  assert.equal((await donostia(site, q, boundedCache(store, 3), notices)).length, 1);
  assert.match(notices.join(" "), /incompleta/);
  assert.equal(cache.size, 0);
  const next = [];
  assert.equal((await donostia(site, q, boundedCache(store), next)).length, 1);
  assert.doesNotMatch(next.join(" "), /incompleta/);
  assert.equal(urls.length, 3);
});

test("Una misma referencia con horas incompatibles se omite", async (t) => {
  const { store } = fixture(t, [
    page(1, 2, event, { ...event, openingHoursEs: "18:15", openingHoursEu: "18:15" }),
  ]);
  const notices = [];
  assert.deepEqual(await donostia(site, q, boundedCache(store), notices), []);
  assert.match(notices.join(" "), /contradictorios/);
});

test("Un fallo inicial es distinto de una agenda vacía", async () => {
  for (const invalid of [
    null,
    {},
    page(2, 21),
    { ...page(1, 1), currentPage: true },
    { ...page(1, 1), totalPages: 3 },
    { ...page(1, 1), items: [] },
    { ...page(1, 1), items: ["cine"] },
  ])
    await assert.rejects(parseDonostia(invalid, q, 1));
  assert.deepEqual((await parseDonostia(page(1, 0), q, 1)).rows, []);
  await assert.rejects(
    donostia(site, { ...q, date: "2027-01-10" }, async () => ({ rows: [], notices: [] }), []),
  );
});
