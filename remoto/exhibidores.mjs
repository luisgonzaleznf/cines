// Solo hechos de las páginas públicas verificadas. No se siguen enlaces de compra.
import { calendar, data, key, passes } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";

const symbols = {
  amp: "&",
  quot: '"',
  apos: "'",
  lt: "<",
  gt: ">",
  nbsp: " ",
  aacute: "á",
  eacute: "é",
  iacute: "í",
  oacute: "ó",
  uacute: "ú",
  ntilde: "ñ",
  uuml: "ü",
};
export function visible(value) {
  const raw = String(value ?? "");
  if (!/[<&]|\s\s|[^\S ]/.test(raw)) return raw.trim();
  return raw
    .replace(/<[^>]*>/g, " ")
    .replace(/&(#x[\da-f]+|#\d+|[a-z]+);/gi, (s, t) => {
      if (t[0] === "#") {
        const n = t[1].toLowerCase() === "x" ? parseInt(t.slice(2), 16) : Number(t.slice(1));
        return Number.isInteger(n) && n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : "";
      }
      const rep = symbols[t.toLowerCase()];
      return typeof rep === "string" ? (t[0] === t[0].toUpperCase() ? rep.toUpperCase() : rep) : s;
    })
    .replace(/\s+/g, " ")
    .trim();
}

function canonical(html, url) {
  const links = [...html.matchAll(/<link\s+rel="canonical"\s+href="([^"]+)"/g)];
  check(links.length === 1 && links[0][1].replace(/\/$/, "") === url.replace(/\/$/, ""));
}
export function graph(html) {
  const scripts = [...html.matchAll(/<script\s+type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/g)];
  check(scripts.length === 1);
  const items = JSON.parse(scripts[0][1])["@graph"];
  check(Array.isArray(items));
  return (kind) => {
    const matches = items.filter((x) => x?.["@type"] === kind);
    check(matches.length === 1);
    return matches[0];
  };
}
export function duration(value) {
  const n = Number(/^PT([1-9]\d{0,3})M$/.exec(value)?.[1]);
  return n > 0 && n <= 1440 ? n : 0;
}
const part = (html, pattern) => visible(pattern.exec(html)?.[1]);
const dayPanels = (html) => html.split('<div class="day-panel" data-day-panel="').slice(1);
export function parseGuide(html, site, q, venue = graph(html)("MovieTheater")) {
  canonical(html, site.fuente_pases);
  check(
    venue.url === site.fuente_pases &&
      venue["@id"] === venue.url + "#theater" &&
      key(venue.name) === key(site.nombre) &&
      key(part(html, /<span class="page__title-em">([^<]+)<\/span>/)) === key(site.nombre) &&
      venue.address?.addressCountry === "ES" &&
      key(venue.address.addressLocality) === key(site.localidad_nombre) &&
      key(venue.address.streetAddress).includes(key(site.referencia_pases)),
  );
  const pages = dayPanels(html);
  const panels = pages.filter((p) => p.startsWith(q.date + '"'));
  check(pages.length && panels.length <= 1);
  return panels.length ? guidePanel(panels[0], site, q) : [];
}

function guidePanel(panel, site, q) {
  const heading = part(panel, /<h3 class="day-panel__heading">([^<]+)<\/h3>/);
  check(heading.endsWith(q.date.split("-").reverse().join("/")));
  const island = Boolean(site.huella_guia && /^(35|38)\d{3}$/.test(site.codigo_postal));
  check(island === (q.cal.zone === "Atlantic/Canary"));
  const peninsula = island && calendar("28", Date.parse(q.date));
  const rows = [];
  for (const match of panel.matchAll(/<article class="show-block">([\s\S]*?)<\/article>/g)) {
    const entry = match[1];
    const title =
      /class="show-block__title">\s*<a href="\/pelicula\/([1-9]\d{0,9}-[a-z0-9-]{1,180})\/">([^<]+)<\/a>/.exec(
        entry,
      );
    check(title && key(visible(title[2])) && title[2].length <= 512);
    for (const group of entry.split('<div class="show-variant">').slice(1)) {
      let version = part(group, /class="show-variant__label">([^<]+)</);
      if (key(version) === "sesiones") version = "";
      check(version.length <= 64);
      for (const b of group.matchAll(
        /<button[^>]*class="time-chip"[^>]*datetime="([^"]+)"[^>]*>([^<]+)<\/button>/g,
      )) {
        const hour = visible(b[2]),
          ms = q.cal.local(q.date, hour);
        check(ms !== null);
        const item = { title: visible(title[2]), slug: title[1], version, hour };
        if (q.cal.stamp(ms) !== b[1].replace(/\+00:00$/, "Z")) {
          // La hora visible es local. Un desfase peninsular en Canarias
          // obliga a cotejar la jornada antes de usar cualquiera de sus pases.
          check(island);
          const other = peninsula.local(q.date, hour);
          check(other !== null && peninsula.stamp(other) === b[1]);
          item.peninsula_clock = true;
        }
        if (data.filmLabels?.[site.id]?.[item.slug]) {
          const event = /\sdata-showtime-id="([1-9]\d{0,15})"/.exec(b[0])?.[1];
          if (event) item.guide_event = event;
        }
        rows.push(item);
      }
    }
  }
  check(rows.length === (panel.match(/class="time-chip"/g) ?? []).length);
  return rows;
}

// Solo se calcula el último día si falta la jornada pedida. Los días vacíos
// del selector no son pases. Se valida el último panel igual que el solicitado.
export function guideBatch(html, rows, site, q) {
  if (rows.length) return { rows };
  const seen = new Set(),
    start = q.cal.plus(-14),
    end = q.cal.plus(90);
  let last = "",
    latest;
  for (const panel of dayPanels(html)) {
    const date = panel.slice(0, 10);
    check(
      panel[10] === '"' &&
        !seen.has(date) &&
        date >= start &&
        date <= end &&
        q.cal.local(date, "12:00") !== null,
    );
    seen.add(date);
    if (!panel.includes('class="time-chip"')) continue;
    if (date > last) {
      last = date;
      latest = panel;
    }
  }
  if (!last || last >= q.date) return { rows };
  check(guidePanel(latest, site, { ...q, date: last }).length);
  return { rows, last };
}

export function noShowtimes(site, q, last) {
  let info = `Tu Cine no muestra pases de ${site.nombre} el ${q.date}.`;
  if (last && last < q.date) info += ` El último día con pases en esa guía es el ${last}.`;
  info += " Puede que la programación esté incompleta.";
  const target = key(q.pelicula);
  const matches = Object.values(data.filmLabels?.[site.id] ?? {}).filter(
    (f) => target && [key(f.title), key(f.title.split(":")[0])].includes(target),
  );
  if (matches.length === 1) return `${info} Comprueba «${matches[0].title}» en ${matches[0].source}`;
  if (site.url_cartelera) return `${info} Consulta el cine en ${site.url_cartelera}`;
  return `${info} Confirma la fecha con el cine. Guía de sesiones en ${site.fuente_pases}`;
}

const months = "ene feb mar abr may jun jul ago sep oct nov dic".split(" ");
const weekdays = "dom lun mar mie jue vie sab".split(" ");
function dayOf(label, q) {
  const date = /^([a-z]{3}) (\d{1,2}) ([a-z]{3})(?: (\d{4}))?$/.exec(key(label));
  check(date && months.includes(date[3]));
  const year = Number(q.date.slice(0, 4));
  for (const y of [year, year + 1, year - 1]) {
    const d = new Date(Date.UTC(y, months.indexOf(date[3]), Number(date[2])));
    const delta = (d.getTime() - Date.parse(q.cal.today)) / 86400000;
    if (delta < -14 || delta > 90) continue;
    check(
      d.getUTCDate() === Number(date[2]) &&
        weekdays[d.getUTCDay()] === date[1] &&
        (!date[4] || y === Number(date[4])),
    );
    return d.toISOString().slice(0, 10);
  }
  check(false);
}

export function parseBejar(html, site, q) {
  canonical(html, site.url_cartelera);
  check(key(part(html, /<title>([^<]+)<\/title>/)).startsWith("multicines bejar "));
  const region = /<div id="cartelera"[^>]*>\s*<section id="schedules_home"[^>]*>([\s\S]*?)<\/section>/.exec(
    html,
  )?.[1];
  check(region);
  const rows = [];
  let count = 0;
  for (const block of region.split('<div class="row pb-5">').slice(1)) {
    const tickets = block.split(/<div class="[^"]*\bbox_ticket\b[^"]*">/).slice(1);
    const link = /<a href="\/pelicula\/([a-z0-9-]{1,180})"[^>]*>\s*<h3[^>]*>([^<]+)<\/h3>/.exec(block);
    check(link && key(visible(link[2])) && tickets.length);
    for (const ticket of tickets) {
      count++;
      const day = dayOf(part(ticket, /class="[^"]*\bdate_schedule\b[^"]*">([^<]+)<\/div>/), q);
      const hour = part(ticket, /class="[^"]*\bhour_schedule\b[^"]*">([^<]+)<\/div>/).replace(/\s*h$/, "");
      check(
        q.cal.local(day, hour) !== null &&
          part(ticket, /class="[^"]*\bbox_vertical\b[^"]*">([^<]+)<\/div>/) === "Pase",
      );
      if (day === q.date) rows.push({ title: visible(link[2]), slug: link[1], version: "", hour });
    }
  }
  check(count && count === (region.match(/\bbox_ticket\b/g) ?? []).length);
  return rows;
}

// Solo completa un pase que todavía existe en la guía, sin deducir idioma
// de la hora, del formato 2D ni de otra fecha del mismo cine.
function label(item, id, date) {
  const fact = data.filmLabels?.[id]?.[item.slug];
  if (!fact || key(fact.title) !== key(item.title)) return;
  item.film_page = fact.source;
  const entry = fact.labels[item.guide_event];
  if (!entry || entry[0] !== date + "T" + item.hour) return;
  const [, room, version, observed] = entry;
  const prior = key(item.version || "");
  if (
    (item.room && item.room !== room) ||
    (observed && prior !== key(observed)) ||
    (!observed &&
      prior &&
      prior !== key(version) &&
      !(prior === "2d" && key(version).split(" ").includes(prior)))
  )
    return;
  Object.assign(item, { version, room, version_source: fact.source, version_checked: fact.checked });
}

export function guideFilm(raw, id, date) {
  const name = key(raw.title);
  const known = data.titles[raw.slug],
    details = data.filmFacts[raw.slug],
    alias = data.filmNames[raw.slug];
  if (known && [key(known.original), key(known.title)].includes(name)) return { ...raw, ...known };
  const item = { ...raw };
  if (details && key(details.name) === name && (!details.venue || details.venue === id)) {
    item.minutes = id === 17103632 && details.tormes ? details.tormes[1] : details.minutes;
    if (details.original) item.original = details.original;
    if (details.duration_source) item.duration_source = details.duration_source;
    const note = details.after?.[date + "T" + item.hour];
    if (note) item.after_note = note;
  }
  if (alias && key(alias[0]) === name) {
    item.original = raw.title;
    item.title = alias[1];
    if (alias[2] && !key(raw.version).includes(key(alias[2])))
      item.version = [raw.version, alias[2]].filter(Boolean).join(" · ");
  }
  label(item, id, date);
  return item;
}

export async function siteShows(site, q, cached, notices) {
  const guide = site.adaptador === "tucine";
  const source = site.fuente_pases || site.url_cartelera;
  const { rows, last } = await cached(`pases-${site.id}-${q.date}`, 1800, async () => {
    const html = await page(source);
    const checked = new Date().toISOString();
    const rows = (guide ? parseGuide : parseBejar)(html, site, q).map((r) => ({ ...r, checked }));
    return guide ? guideBatch(html, rows, site, q) : { rows };
  });
  const result = [],
    details = new Map();
  let next = 0;
  const deadline = Date.now() + 10000;
  let paused = false;
  for (const raw of rows) {
    const item = guide ? guideFilm(raw, site.id, q.date) : raw;
    if (guide && !item.version_source) item.unverified = true;
    if (!passes(q, item)) continue;
    const slug = item.slug;
    if (!details.has(slug)) {
      const prefix = guide ? "tucine" : "bejar";
      const code = await digest(prefix + ":" + slug);
      const film = 8000000000000000 + parseInt(code.slice(0, 12), 16);
      let minutes = item.minutes || 0;
      if (!minutes && details.size < 6 && !paused && Date.now() < deadline) {
        try {
          minutes = await cached(`duracion-${prefix}-${slug}`, 86400, async () => {
            if (next > Date.now()) await new Promise((resolve) => setTimeout(resolve, next - Date.now()));
            next = Date.now() + 1000;
            const url = guide ? "https://tucine.app/pelicula/" + slug + "/" : source + "pelicula/" + slug;
            const html = await page(url);
            canonical(html, url);
            if (guide) {
              const movie = graph(html)("Movie");
              check(movie.url === url && movie["@id"] === url + "#movie");
              return duration(movie.duration);
            }
            const n = Number(/<strong>\s*Duración:?\s*<\/strong>\s*(\d{1,4})\s*min/i.exec(html)?.[1]);
            return n > 0 && n <= 1440 ? n : 0;
          });
        } catch (error) {
          // La duración es opcional. Respetar una pausa del origen.
          if (error.retryAfter) paused = true;
        }
      }
      details.set(slug, { film, minutes });
    }
    result.push({ ...item, ...details.get(slug), id: site.id, source });
  }
  if (guide && rows.length)
    notices.push(
      `Pases de ${site.nombre} según Tu Cine. Confirma la disponibilidad en ${site.url_cartelera}`,
    );
  if (!rows.length)
    notices.push(
      guide
        ? noShowtimes(site, q, last)
        : `Sin pases publicados para ${site.nombre} el ${q.date}. ${site.url_cartelera}`,
    );
  return result;
}
