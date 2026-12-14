import assert from "node:assert/strict";
import test from "node:test";
import { parseVerdi, verdi } from "./verdi.mjs";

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
  assert(await verdi(rows, [cinema], q, async () => parsed, []));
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
    assert.equal(await verdi(rows, venues, q, async () => parsed, []), false);
    assert.equal(rows[0].hour, "20:20");
  }
  const rows = [row];
  assert.equal(await verdi(rows, [cinema], { date: "2026-12-16" }, async () => parsed, []), false);
  assert(rows[0].unverified);
});
