import assert from "node:assert/strict";
import test from "node:test";
import { reconcileLengths } from "./metrajes.mjs";
import { guideFilm } from "./exhibidores.mjs";
import { mergeGuide } from "./contraste.mjs";
import { sessions, validate } from "./consulta.mjs";
import { prices, facilities } from "./salas.mjs";

const day = "2026-12-15";
const cinema = { id: 188, nombre: "Cine Yelmo Imaginalia", localidad_nombre: "Albacete", distancia_km: 1.5 };
const show = { id: 188, film: 11755, title: "Desposados", minutes: 99, hour: "19:00", version: "" };
const now = Date.parse("2026-12-14T08:00:00Z");
test("la duración publicada y el cálculo de regreso se distinguen", () => {
  const rows = [show];
  reconcileLengths(rows, [cinema], day);
  const args = { ciudad: "Albacete", fecha: day, ida: 0, vuelta: 5 };
  const plan = validate("plan_movie", args, false, now);
  const notes = [];
  const result = sessions(plan, rows, [cinema], notes);
  const [item] = result.sesiones;
  assert.equal(show.minutes, 99);
  assert.deepEqual(item.duraciones_publicadas, { "CarteleraCines.es": 99, Cine: 120 });
  assert.equal(item.duracion_min, 120);
  assert.equal(item.regreso_estimado, "2026-12-15T21:20:00+01:00");
  assert.equal(item.fecha_duracion_cine, "2026-12-14");
  assert.equal(new URL(item.fuente_duracion_cine).hostname, "cineyelmo.com");
  assert.ok(!("fuente_contraste" in item));
  assert.match(notes.join(" "), /más larga/);
  const late = validate("plan_movie", { ...args, antes_de: "21:19" }, false, now);
  assert.equal(sessions(late, rows, [cinema], []).total_encontrado, 0);
});
test("se mantienen las dos guías si los minutos observados en el cine son menores", () => {
  const durations = { "CarteleraCines.es": 140, "Tu Cine": 150 };
  const rows = [{ ...show, film: 11128, title: "Dune: Parte tres", minutes: 150, durations }];
  reconcileLengths(rows, [cinema], day);
  assert.deepEqual(rows[0].durations, { ...durations, Cine: 120 });
  assert.equal(rows[0].minutes, 150);
  assert.ok(!("Cine" in durations));
});
test("las comprobaciones caducan, no crean pases ni sustituyen datos directos o de otra edición", () => {
  const empty = [];
  reconcileLengths(empty, [cinema], day);
  assert.deepEqual(empty, []);
  for (const [venue, row, when] of [
    [{ nombre: "Otro" }, {}],
    [{ localidad_nombre: "Otra" }, {}],
    [{}, { title: "Desposados 2" }],
    [{}, { film: 123 }],
    [{}, { id: 217 }],
    [{}, { cycle: "Doble" }],
    [{}, { after_note: "Debate" }],
    [{}, { duration_source: "https://cine.example/ficha" }],
    [{}, { date: "2026-12-16" }],
    [{}, {}, "2027-01-14"],
    [{}, {}, "2026-12-13"],
  ]) {
    const original = { ...show, ...row };
    const rows = [{ ...original }];
    reconcileLengths(rows, [{ ...cinema, ...venue }], when ?? day);
    assert.deepEqual(rows, [original]);
  }
});
test("una etiqueta completa solo la versión exacta que se comprobó", () => {
  const ref = {
    id: 188,
    film: 11128,
    slug: "2026-dune-parte-tres",
    title: "Dune: Parte tres",
    guide_event: "1161257",
    hour: "20:30",
    version: "SUB ESP · 2D",
    checked: "2026-12-14T20:01:00Z",
    date: day,
  };
  const label = guideFilm(ref, 188, day);
  assert.equal(label.version, "SUB ESP · 2D");
  assert.match(label.version_source, /cineyelmo\.com/);
  for (const change of [
    { version: "Doblada" },
    { version: "2D" },
    { guide_event: "100" },
    { hour: "20:31" },
  ]) {
    assert.ok(!guideFilm({ ...ref, ...change }, 188, day).version_source);
  }
  assert.ok(!guideFilm(ref, 188, "2026-12-16").version_source);
  const rows = [{ ...show, title: ref.title, film: 11128, hour: "20:30" }];
  mergeGuide(rows, [label], { ...cinema, fuente_pases: "https://tucine.app/cine/13-imaginalia/" }, day, []);
  assert.equal(rows[0].version_source, label.version_source);
});
test("en Yelmo se pueden buscar subtítulos sin atribuir audio original a otros pases", () => {
  const lagoh = { ...cinema, id: 217, nombre: "Cine Yelmo Premium Lagoh", localidad_nombre: "Sevilla" };
  const film = {
    ...show,
    id: 217,
    title: "Dune: Parte tres",
    slug: "2026-dune-parte-tres",
    guide_event: "1164991",
    hour: "20:30",
    version: "SUB ESP · 2D PREM",
  };
  const entry = guideFilm(film, lagoh.id, day);
  assert.equal(entry.version, film.version);
  assert.match(entry.version_source, /premium-lagoh/);
  for (const change of [{ title: "Burundanga" }, { hour: "20:10" }, { version: "Español" }])
    assert.ok(!guideFilm({ ...film, ...change }, lagoh.id, day).version_source);
  const find = (formato, version = entry.version) =>
    sessions(
      validate("buscar_sesiones", { ciudad: "Sevilla", fecha: day, formato }, false, now),
      [{ ...entry, version }],
      [lagoh],
      [],
    ).sesiones.length;
  assert.equal(find("SUB ESP"), 1);
  assert.equal(find("VOSE"), 0);
  assert.equal(find("SUB ESP,VOSE"), 0);
  assert.equal(find("SUB ESP,IMAX"), 0);
  assert.equal(find("sub esp,imax", "V.O.S.E. · IMAX"), 1);
  assert.equal(find("V.O.S.E.", "VOSE"), 1);
  assert.equal(find("SUB ESP", "INGLÉS SUB ESPAÑOL"), 1);
  for (const label of ["VOS", "VO", "VOSCAT", "2D", "SUB CAT · ESP", "Español"])
    assert.equal(find("SUB ESP", label), 0);
});
test("el dato de edificio depende de la dirección, la sede y la vigencia, sin consultas de red", async () => {
  const cine = {
    id: 616,
    recinto_id: "cc-616",
    nombre: "Cines Aragonia",
    localidad_nombre: "Zaragoza",
    codigo_postal: "50009",
    direccion: "Avda. Juan Carlos I, 44",
  };
  const run = (c, when = day) => facilities(c, () => assert.fail("no descargar"), [], when);
  const answer = await run(cine);
  assert.equal(answer.instalaciones.numero_salas, 16);
  assert.equal(answer.instalaciones.tipo_fuente, "Centro comercial");
  assert.ok(!answer.instalaciones.equipamiento && !answer.salas);
  for (const k of Object.keys(cine)) assert.deepEqual(await run({ ...cine, [k]: "otra" }), {});
  for (const date of ["2026-12-13", "2027-03-15"])
    assert.deepEqual(await run(cine, date), { fuente_salas: answer.fuente_salas });
});

test("Axion deja las fiestas sin precio y no descarga páginas del cine", async () => {
  const c = { id: 706, nombre: "Cines Axion Cordoba", localidad_nombre: "Córdoba", distancia_km: 1 };
  const get = async (date) =>
    (
      await prices(
        validate("get_prices", { ciudad: "Córdoba", fecha: date }, false, Date.parse(date + "T10:00:00Z")),
        [c],
        () => assert.fail("no descargar"),
        [],
      )
    ).precios[0];
  for (const [day, rate] of [
    ["2026-12-15", 7],
    ["2026-12-16", 4.5],
  ]) {
    const row = await get(day);
    assert.equal(row.euros_no_festivo, rate);
    assert.ok(!("euros_festivo" in row));
    assert.equal(row.suplemento_gafas_3d_euros, 1.5);
  }
  const expired = await get("2027-01-14");
  assert.ok(!("euros_no_festivo" in expired));
  assert.ok(!("suplemento_gafas_3d_euros" in expired));
  assert.match(expired.fuente, /cordoba\.cinesaxion\.com/);
});

test("una tarifa fechada caduca y no activa lecturas de la web", async () => {
  const c = { id: 4593, nombre: "Neocine Premium Myrtea", localidad_nombre: "Murcia", distancia_km: 1 };
  const fetchDay = async (date) =>
    (
      await prices(
        validate("get_prices", { ciudad: "Murcia", fecha: date }, false, Date.parse(date + "T10:00:00Z")),
        [c],
        () => assert.fail("no descargar"),
        [],
      )
    ).precios[0];
  const row = await fetchDay("2026-12-16");
  assert.equal(row.euros_no_festivo, 5.2);
  assert.equal(row.euros_festivo, 6.9);
  assert.equal(row.comprobado_en.slice(0, 10), "2026-12-14");
  const expired = await fetchDay("2027-01-14");
  assert.ok(!("euros_no_festivo" in expired));
  assert.equal(expired.fuente, row.fuente);
});
