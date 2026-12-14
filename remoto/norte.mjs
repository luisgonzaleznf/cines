// Multicines Norte de Vigo publica una cartelera para las dos referencias del directorio.
import { durationFor } from "./programacion.mjs";
import { isoDay, key } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";

const source = "https://multicinesnorte.eu/";
const addresses = new Map([
  [609, "via norte 22"],
  [15843582, "rua via nte 22"],
]);
const days = "domingo lunes martes miercoles jueves viernes sabado".split(" ");
const months =
  "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");

function venue(cinemas) {
  const seen = new Set();
  for (const c of cinemas) {
    if (!addresses.has(c.id)) continue;
    if (
      seen.has(c.id) ||
      key(c.nombre) !== "multicines norte" ||
      key(c.localidad_nombre) !== "vigo" ||
      key(c.direccion) !== addresses.get(c.id) ||
      c.codigo_postal !== "36204" ||
      (c.recinto_id !== undefined && c.recinto_id !== "cc-" + c.id)
    )
      return;
    seen.add(c.id);
  }
  return seen.has(609) ? 609 : seen.values().next().value;
}

function attr(tag, name) {
  const match = new RegExp("\\s" + name + "\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)')", "i").exec(tag);
  return visible(match?.[1] ?? match?.[2]);
}
function has(tag, cls) {
  return attr(tag, "class").split(" ").includes(cls);
}
function hidden(tag) {
  if (!/hidden|display/i.test(tag)) return false;
  return (
    /\shidden(?:\s|=|>)/i.test(tag) ||
    attr(tag, "aria-hidden") === "true" ||
    /\bvc_hidden-/.test(attr(tag, "class")) ||
    /display\s*:\s*none|visibility\s*:\s*hidden/i.test(attr(tag, "style"))
  );
}
function masked(cell) {
  return cell.hidden || [...cell.body.matchAll(/<[a-z][^>]*>/gi)].some((m) => hidden(m[0]));
}
function elements(html, tag, cls) {
  const stack = [],
    result = [];
  // Al recorrer los horarios se hereda también la visibilidad de sus contenedores.
  const names = tag === "table" ? "div|table" : tag === "tr" ? "tbody|thead|tfoot|tr" : tag;
  for (const m of html.matchAll(new RegExp("</?(" + names + ")\\b[^>]*>", "gi"))) {
    const name = m[1].toLowerCase();
    if (m[0][1] === "/") {
      const open = stack.pop();
      check(open && open.name === name);
      if (name === tag && (!cls || has(open.tag, cls)))
        result.push({ ...open, body: html.slice(open.start, m.index) });
    } else {
      check(stack.length < 80);
      stack.push({
        name,
        tag: m[0],
        start: m.index + m[0].length,
        hidden: stack.at(-1)?.hidden || hidden(m[0]),
      });
    }
  }
  check(!stack.length);
  return result;
}

// Las fechas carecen de año. Exigir día de semana y de mes en una ventana
// menor que un mes y un cartel reciente de la propia web.
function showDate(label, dates, year, month) {
  const m = /^([a-z]+) ?(\d{1,2})(?: de ([a-z]+))?$/.exec(key(label));
  if (!m) return;
  for (const d of dates) {
    const name = months[d.getUTCMonth()];
    const age = (d.getUTCFullYear() - year) * 12 + d.getUTCMonth() + 1 - month;
    if (
      d.getUTCDate() === Number(m[2]) &&
      days[d.getUTCDay()] === m[1] &&
      (!m[3] || m[3] === name || m[3] === name.slice(0, 3)) &&
      age >= 0 &&
      age <= 3
    )
      return isoDay(d);
  }
}
function duration(fields) {
  const values = fields.filter((s) => key(s).startsWith("duracion "));
  if (values.length !== 1) return 0;
  const m = /^Duración:\s*(?:([1-9]\d?)h(?:([0-5]\d)min)?|([1-9]\d{0,3}) minutos)\.?$/i.exec(values[0]);
  if (!m) return 0;
  const minutes = Number(m[1] || 0) * 60 + Number(m[2] || m[3] || 0);
  return minutes <= 1440 ? minutes : 0;
}
function details(card, following, poster) {
  const texts = (html, tag) => elements(html, tag).map((e) => visible(e.body));
  const director = (fields) => /^(director|direccion) /.test(key(fields[1]));
  const fields = texts(card.body, "p");
  if (director(fields)) return [fields[0], duration(fields)];
  const concert = texts(card.body, "li");
  if (fields.length && concert.some((s) => key(s) === "genero concierto"))
    return [fields[0], duration(concert)];
  // La descripción puede ir en la sección siguiente. Solo enlazarla si concuerda con el cartel.
  const tables = following && !following.hidden ? elements(following.body, "table", "alignleft") : [];
  if (tables.length === 1 && !tables[0].hidden) {
    const cells = texts(tables[0].body, "td");
    if (director(cells) && (key(poster) + " ").startsWith(key(cells[0]) + " "))
      return [cells[0], duration(cells)];
  }
  return ["", 0];
}

export async function parseNorte(html, q) {
  html = html.replace(/<!--[\s\S]*?-->|<(script|style|svg|noscript|template)\b[^>]*>[\s\S]*?<\/\1>/gi, "");
  const canonical = [...html.matchAll(/<link\b[^>]*>/gi)].filter((m) => attr(m[0], "rel") === "canonical");
  check(canonical.length === 1 && attr(canonical[0][0], "href") === source);
  for (const [tag, expected] of [
    ["title", "multicines norte cine de autor y alternativo de vigo"],
    ["h1", "cartelera de la semana"],
  ]) {
    const headings = elements(html, tag);
    check(headings.length === 1 && key(visible(headings[0].body)) === expected);
  }
  const cards = elements(html, "div", "full_section_inner");
  check(cards.length && cards.length <= 300);
  const dates = Array.from({ length: 20 }, (_, i) => new Date(Date.parse(q.cal.today) + (i - 6) * 86400000));
  const shows = new Map(),
    checked = new Date().toISOString();
  for (const [index, card] of cards.entries()) {
    const tables = elements(card.body, "table").filter((e) => !has(e.tag, "alignleft"));
    const images = [...card.body.matchAll(/<img\b[^>]*>/gi)].filter((m) => has(m[0], "vc_single_image-img"));
    if (card.hidden || tables.length !== 1 || images.length !== 1 || tables[0].hidden) continue;
    const image = images[0][0],
      poster = attr(image, "alt");
    const src =
      /^https:\/\/multicinesnorte\.eu\/wp-content\/uploads\/(\d{4})\/(0[1-9]|1[0-2])\/[^/?#]{1,220}$/.exec(
        attr(image, "src"),
      );
    if (!src || !key(poster) || attr(image, "title") !== poster) continue;
    const [title, minutes] = details(card, cards[index + 1], poster);
    if (!key(title) || title.length > 512) continue;
    const timing = minutes ? {} : durationFor(src[0], title, "poster_label", [poster]);
    const identity = "multicines-norte:" + key(title) + "|" + key(poster);
    const film = 8000000000000000 + parseInt((await digest(identity)).slice(0, 12), 16);
    for (const tr of elements(tables[0].body, "tr")) {
      const cells = elements(tr.body, "td");
      if (tr.hidden || cells.length < 2 || masked(cells[0])) continue;
      const date = showDate(visible(cells[0].body), dates, Number(src[1]), Number(src[2]));
      if (!date) continue;
      for (const cell of cells.slice(1)) {
        const m = /^((?:[01]\d|2[0-3]):[0-5]\d)\s*h(?: (VOSE))?$/i.exec(visible(cell.body));
        if (!m || masked(cell)) continue;
        const hour = m[1],
          version = m[2] ? "VOSE" : "";
        check(q.cal.local(date, hour) !== null);
        shows.set([film, date, hour, version].join("|"), {
          film,
          title,
          minutes,
          ...timing,
          date,
          hour,
          version,
          source,
          checked,
        });
        check(shows.size <= 500);
      }
    }
  }
  return [...shows.values()];
}

export async function norte(rows, cinemas, q, cached, notices) {
  const id = venue(cinemas);
  if (!id || q.estrenos || q.name === "get_releases") return false;
  if (rows.some((r) => addresses.has(r.id) && (!r.date || r.date === q.date))) {
    notices.push(
      "Multicines Norte de Vigo tiene dos fichas. Se conservan los pases del proveedor " +
        "sin agrupar posibles duplicados. Comprueba los horarios en " +
        source,
    );
    return false;
  }
  let shows;
  try {
    shows = await cached("multicines-norte-" + q.cal.today, 900, async () =>
      parseNorte(await page(source), q),
    );
  } catch {
    notices.push("No se pudo comprobar la cartelera de Multicines Norte de Vigo. " + source);
    return false;
  }
  const current = shows.filter((x) => x.date === q.date);
  if (!current.length) {
    notices.push("Multicines Norte de Vigo no muestra pases verificables para el " + q.date + ". " + source);
    return false;
  }
  const target = key(q.pelicula);
  for (const row of current) if (!target || key(row.title).includes(target)) rows.push({ ...row, id });
  notices.push(
    "Multicines Norte de Vigo tiene dos fichas para la misma sede. " +
      "La cartelera del cine se muestra una sola vez, sin atribuir salas ni entradas.",
  );
  return true;
}
