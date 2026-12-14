// Fuente semanal del cine de Valladolid. Un horario específico sustituye al general.
// Solo se atribuyen minutos y versión cuando el cruce con el proveedor es inequívoco.
import { key, isoDay } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";

const source = "https://cbroadway.net/broadway.html";
const days = ["domingo", "lunes", "martes", "miercoles", "jueves", "viernes", "sabado"];
const months =
  "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");
const day = 86400000;
function weekdays(value) {
  const values = value
    .trim()
    .split(" ")
    .filter((v) => v !== "y");
  check(values.length && values.every((v) => days.includes(v)));
  return values;
}
function dateNear(today, n, month, low, high) {
  const d = Date.parse(today);
  const hits = [];
  for (let i = low; i <= high; i++) {
    const t = new Date(d + i * day);
    if (t.getUTCDate() === Number(n) && months[t.getUTCMonth()] === month) hits.push(t.getTime());
  }
  check(hits.length === 1);
  return hits[0];
}
function blocks(html, tag) {
  return [...html.matchAll(new RegExp("<" + tag + "\\b[^>]*>([\\s\\S]*?)</" + tag + ">", "gi"))].map(
    (m) => m[1],
  );
}
function filmLines(cell, first, last, date) {
  const lines = [...cell.matchAll(/<div\b[^>]*>((?:(?!<div\b|<\/div>)[\s\S])*)<\/div>/gi)]
    .map((m) => visible(m[1].replace(/<[^>]+>/g, "")))
    .filter(Boolean);
  const titles = blocks(cell, "b").map(visible).filter(Boolean);
  check(lines.length && titles.length === 1 && titles[0] === lines[0] && key(lines[0]));
  const title = lines.shift();
  if (lines.includes("(excepto festivos)")) return [];
  if (lines.length > 1 && !/\d\d:\d\d/.test(lines[0]) && !key(lines[0]).startsWith("estreno ")) {
    check(
      !/\b(excepto|solo|desde|hasta|lunes|martes|miércoles|jueves|viernes|sábado|domingo)\b/i.test(lines[0]),
    );
    lines.shift();
  }
  const rel = /^estreno (\d{1,2}) de ([a-z]+)$/.exec(key(lines[0]));
  let release = "";
  if (rel) {
    lines.shift();
    release = isoDay(dateNear(isoDay(first), rel[1], rel[2], 0, (last - first) / day));
  }
  const custom = new Map(),
    skip = new Set();
  let common;
  for (const line of lines) {
    const except = /^\(excepto (.+)\)$/i.exec(line);
    if (except) {
      for (const d of weekdays(key(except[1]))) skip.add(d);
      continue;
    }
    const match = /^([^:]+):\s*((?:[01]\d|2[0-3]):[0-5]\d(?:\s*-\s*(?:[01]\d|2[0-3]):[0-5]\d)*)$/.exec(line);
    check(match);
    const label = key(match[1]),
      version = label.endsWith(" vose") ? "VOSE" : "";
    const times = match[2].split(/\s*-\s*/).map((hour) => ({ title, hour, version, release }));
    const dayLabel = label.replace(/ vose$/, "");
    if (dayLabel === "sesiones") {
      common = (common ?? []).concat(times);
    } else
      for (const wd of weekdays(dayLabel)) {
        custom.set(wd, (custom.get(wd) ?? []).concat(times));
      }
  }
  check(common || custom.size);
  const target = days[new Date(date).getUTCDay()];
  return skip.has(target) || date < release ? [] : (custom.get(target) ?? common ?? []);
}
export async function parseBroadway(html, q) {
  check(
    key(visible(blocks(html, "title")[0])) === "broadway cines broadway" &&
      key(visible(html)).includes("47006 valladolid"),
  );
  const headers = blocks(html, "td")
    .map((c) => key(visible(c)))
    .filter((t) => t.startsWith("programacion del "));
  check(headers.length === 1);
  const m = /^programacion del (\d{1,2})(?: de ([a-z]+))? al (\d{1,2}) de ([a-z]+)(?: de (\d{4}))?$/.exec(
    headers[0],
  );
  check(m);
  const first = dateNear(q.cal.today, m[1], m[2] || m[4], -14, 14);
  const last = dateNear(q.cal.today, m[3], m[4], 0, 21);
  check(first <= last && last - first < 7 * day && (!m[5] || m[5] === isoDay(last).slice(0, 4)));
  if (q.date < isoDay(first) || q.date > isoDay(last)) return { covered: false, rows: [] };
  const tables = blocks(html, "table").filter((t) => t.includes("Duración:"));
  check(tables.length === 1);
  const rows = [];
  let films = 0;
  const checked = new Date().toISOString();
  for (const r of blocks(tables[0], "tr")) {
    const cells = blocks(r, "td").filter((c) => visible(c));
    if (!cells.length) continue;
    const match = /^País: .+ Año: (\d{4}) Duración: (\d{1,4}) min\.$/.exec(visible(cells[0]));
    check(cells.length === 2 && match && ++films <= 100);
    const year = Number(match[1]),
      minutes = Number(match[2]);
    check(year >= 1800 && year <= Number(q.cal.today.slice(0, 4)) + 1 && minutes > 0 && minutes <= 1440);
    const times = filmLines(cells[1], first, last, q.date);
    if (!times.length) continue;
    const code = await digest("broadway:" + key(times[0].title) + ":" + year);
    const film = 8000000000000000 + parseInt(code.slice(0, 12), 16);
    for (const entry of times) rows.push({ ...entry, year, minutes, film, source, id: 610, checked });
  }
  check(films);
  return { covered: true, rows };
}
function alternate(row, ref) {
  const short = key(ref.title);
  if (
    short.includes(" ") &&
    / \([^()]+\)$/.test(row.title) &&
    key(row.title.replace(/ \([^()]+\)$/, "")) === short
  )
    return true;
  if (row.title.includes(":") && row.minutes === ref.minutes && key(row.title.split(":")[0]) === short)
    return true;
  return row.title === "2+2" && short === "dos dos" && ref.title.includes("+") && row.year === ref.year;
}
export function mergeSchedule(rows, web, notices) {
  const matches = new Set(),
    local = rows.filter((x) => x.id === 610);
  const keys = new Set(web.map((x) => x.hour + " " + key(x.title)));
  const ver = (x) =>
    key(x.version)
      .replace(/^v o s e$/, "vose")
      .replace(/^doblado$/, "doblada");
  const byVersion = (ref) =>
    local.some(
      (x) => x.hour === ref.hour && key(x.title) === key(ref.title) && ref.version && ver(x) === ver(ref),
    );
  for (const ref of [...web].sort((a, b) => Number(byVersion(b)) - Number(byVersion(a)))) {
    const same = local.filter((x) => x.hour === ref.hour && !matches.has(x));
    let candidates = same.filter((x) => key(x.title) === key(ref.title));
    if (!candidates.length) {
      const other = same.filter((x) => !keys.has(x.hour + " " + key(x.title)) && alternate(x, ref));
      if (other.length === 1) candidates = other;
    }
    for (const field of ["version", "room"]) {
      if (!ref[field]) continue;
      const value = (x) => (field === "version" ? ver(x) : x.room);
      const exact = candidates.filter((x) => value(x) === value(ref));
      if (exact.length) candidates = exact;
      else if (
        candidates.length > 1 ||
        web.some((r) => r !== ref && r.hour === ref.hour && key(r.title) === key(ref.title))
      ) {
        candidates = candidates.filter((x) => !value(x));
      }
    }
    if (!candidates.length) {
      rows.push(ref);
      continue;
    }
    if (candidates.length > 1) {
      notices.push("Hay varias versiones o salas para un mismo horario de Broadway.");
      continue;
    }
    const orig = candidates[0];
    matches.add(orig);
    const idx = rows.indexOf(orig);
    const variants = web.filter((r) => r.hour === ref.hour && key(r.title) === key(ref.title));
    if (!orig.version && variants.length > 1 && new Set(variants.map(ver)).size > 1) {
      rows[idx] = ref;
      notices.push("Un horario tiene varias versiones. Comprueba la entrada con el cine.");
      continue;
    }
    if (orig.year && orig.year !== ref.year) {
      notices.push("Años distintos entre fuentes. Se conserva el pase del cine sin mezclar entradas.");
      rows[idx] = ref;
      continue;
    }
    const item = { ...orig, minutes: ref.minutes, year: ref.year, source, checked: ref.checked };
    if (orig.version && ref.version && ver(orig) !== ver(ref)) {
      notices.push("Versiones contradictorias para una sesión. Consulta la web del cine.");
      item.version = "";
      delete item.ticket;
    } else item.version = ref.version || orig.version || "";
    rows[idx] = item;
  }
}
export async function broadway(rows, q, cached, notices) {
  try {
    const result = await cached("broadway-" + q.date, 1800, async () => parseBroadway(await page(source), q));
    notices.push(
      "Broadway publica su programación por semanas. Se omiten los ciclos que dependen de festivos.",
    );
    if (result.covered) mergeSchedule(rows, result.rows, notices);
    else notices.push("Broadway todavía no publica programación para esa fecha. " + source);
    return result.covered;
  } catch {
    notices.push("Sin contraste de la programación semanal de Broadway. " + source);
    return false;
  }
}
