// La agenda de Cineteca Madrid incluye también cursos, conciertos y conversaciones.
import { key, passes } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";

const root = "https://www.cinetecamadrid.com/";
const home = root + "programacion?to=today";
const notice =
  "Información obtenida del Sitio Web. Cineteca Madrid, Madrid Destino, CC BY 4.0. " +
  "Solo se incluyen proyecciones comprobadas en la agenda y en la ficha. La selección puede ser parcial. " +
  home;
const months =
  "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");
const days = "domingo lunes martes miercoles jueves viernes sabado".split(" ");
const omit =
  /\b(?:cancelad[ao]s?|anulad[ao]s?|aplazad[ao]s?|suspendid[ao]s?|socios?|socias?|sesion privada|pase privado|solo con invitacion|sesion de escucha|mesa redonda|conferencia)\b/;
const time = /^(?:[01]\d|2[0-3]):[0-5]\d$/;
function one(items) {
  check(items?.length === 1);
  return items[0];
}
function url(slug) {
  check(slug.length <= 140 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug));
  return root + "programacion/" + slug;
}

function document(html) {
  const schemas = [],
    meta = [];
  html = html.replace(/<!--[\s\S]*?-->|<(style|svg|noscript|template)\b[^>]*>[\s\S]*?<\/\1>/gi, "");
  html = html.replace(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi, (_, attrs, body) => {
    if (/\btype="application\/ld\+json"/.test(attrs)) schemas.push(JSON.parse(body));
    // Leer la taxonomía de la actividad como datos. No ejecutar el script.
    for (const m of body.matchAll(/window\.dataLayer\.push\((\{[^\n]*?\})\);/g)) meta.push(JSON.parse(m[1]));
    return "";
  });
  check(schemas.every((s) => s["@context"] === "https://schema.org"));
  const site = one(schemas.flatMap((s) => s["@graph"] || []).filter((s) => s["@type"] === "WebSite"));
  check(site.url === root && site.alternateName === "Cineteca Madrid");
  return { html, schemas, meta };
}

// Cada campo termina en su propio cierre, sin arrastrar recomendaciones ni otra tarjeta.
function fields(html, names) {
  const result = Object.create(null),
    stack = [];
  const tags = /<\/?div\b[^>]*>/gi;
  for (let m; (m = tags.exec(html)); ) {
    if (m[0][1] === "/") {
      const field = stack.pop();
      if (field?.name) (result[field.name] ??= []).push(html.slice(field.start, m.index));
    } else {
      check(stack.length < 100);
      const hidden = stack[stack.length - 1]?.hidden || /\s(?:hidden\b|aria-hidden="true")/i.test(m[0]);
      // Al buscar un único contenedor, comprobar primero si aparece su nombre.
      const name =
        !hidden &&
        (names.length !== 1 || m[0].includes(names[0])) &&
        /\sclass="([^"]*)"/
          .exec(m[0])?.[1]
          .split(/\s+/)
          .find((c) => names.includes(c));
      const active = name !== "node--view-mode-full" || /\bnode--type-activity\b/.test(m[0]);
      stack.push({ name: active && name, hidden, start: m.index + m[0].length });
    }
  }
  check(!stack.some((x) => x.name));
  return result;
}
function duration(f) {
  const m = /^\(([1-9]\d{0,3})'\)$/.exec(visible(one(f["field-name-field-duration"])));
  check(m && Number(m[1]) <= 1440);
  return Number(m[1]);
}
const heading = "field-name-node-title",
  poster = "field-name-field-outstanding-image",
  dates = "field--name-field-dias-de-proyeccion",
  lengthField = "field-name-field-duration";

export function parse(html) {
  html = document(html).html;
  check(key(visible(one([...html.matchAll(/<title>([^<]*)<\/title>/gi)])[1])) === "programacion cineteca");
  const section = one(fields(html, ["view-id-schedule"])["view-id-schedule"]);
  const cards = fields(section, ["views-row"])["views-row"];
  check(cards?.length && cards.length <= 60);
  const items = new Map();
  for (const card of cards) {
    if (!card.includes(lengthField) || omit.test(key(visible(card)))) continue;
    const f = fields(card, [heading, poster, dates, lengthField]);
    const link =
      /^\s*<h2 class="title">\s*<a href="\/programacion\/([^"]+)"[^>]*>([^<]+)<\/a>\s*<\/h2>\s*$/.exec(
        one(f[heading]),
      );
    check(link);
    const slug = link[1],
      title = visible(link[2]);
    check(
      key(title) &&
        title.length <= 512 &&
        root.slice(0, -1) + one([...one(f[poster]).matchAll(/<a href="([^"]+)"/g)])[1] === url(slug),
    );
    const slots = [];
    const lines = one(f[dates]);
    for (const row of lines.matchAll(/<div>\s*<strong>([^<]+)<\/strong>:\s*([^<]+)<\/div>/g)) {
      const month = months.indexOf(key(row[1])) + 1;
      check(month);
      for (const label of visible(row[2]).split(/(?<=\)), /)) {
        const part = /^([a-záéíóú]{3})-(\d{1,2}) \(([\d:, ]+)\)$/i.exec(label);
        check(part && Number(part[2]) >= 1 && Number(part[2]) <= 31);
        for (const hour of part[3].split(", ")) {
          check(time.test(hour));
          slots.push([month, Number(part[2]), key(part[1]), hour]);
        }
      }
    }
    check(slots.length && slots.length <= 120);
    const item = { slug, title, minutes: duration(f), slots };
    check(!items.has(slug) || JSON.stringify(items.get(slug)) === JSON.stringify(item));
    items.set(slug, item);
  }
  return [...items.values()];
}

function stamp(value, cal) {
  check(/^\d{4}-\d\d-\d\dT\d\d:\d\d:00\+0[12]00$/.test(value));
  const date = value.slice(0, 10),
    hour = value.slice(11, 16),
    ms = cal.local(date, hour);
  check(ms !== null && cal.stamp(ms).replace(/:(\d\d)$/, "$1") === value);
  return { date, hour };
}
function sessions(html, first, last, cal, rooms) {
  // Contrastar los extremos del intervalo sin convertir los días intermedios en pases.
  const span = Date.parse(last.date) - Date.parse(first.date);
  check(span >= 0 && span <= 180 * 86400000);
  const rows = [],
    seen = new Set();
  let month, date;
  const tags = /<(h2|h4|ul) class="sb-sessions__date-(month|day|hours)">([\s\S]*?)<\/\1>/g;
  check(!html.replace(tags, "").trim());
  for (const [, tag, kind, value] of html.matchAll(tags)) {
    if (tag === "h2" && kind === "month") {
      month = months.indexOf(key(visible(value))) + 1;
      check(month);
      date = null;
    } else if (tag === "h4" && kind === "day") {
      const label = /^([a-z]+) (\d{1,2})$/.exec(key(visible(value)));
      check(month && label);
      const year = Number(first.date.slice(0, 4)) + Number(month < Number(first.date.slice(5, 7)));
      date = year + "-" + String(month).padStart(2, "0") + "-" + label[2].padStart(2, "0");
      check(date >= first.date && date <= last.date && days[new Date(date).getUTCDay()] === label[1]);
    } else {
      check(tag === "ul" && kind === "hours" && date);
      const line =
        /^\s*<li class="sb-sessions__date-hours-hour">\s*(\d\d:\d\d) h\s*<\/li>\s*<li class="sb-sessions__date-hours-space">([^<]+)<\/li>\s*$/.exec(
          value,
        );
      check(line && cal.local(date, line[1]) !== null && rows.length < 120);
      const hour = line[1],
        room = visible(line[2]),
        token = [date, hour, room].join("|");
      if (rows.length) check(rows.at(-1).date + rows.at(-1).hour <= date + hour);
      check(
        ["Sala Azcona", "Sala Plató", "Sala Borau"].includes(room) &&
          rooms.includes(room) &&
          !seen.has(token),
      );
      seen.add(token);
      rows.push({ date, hour, room });
    }
  }
  check(
    rows[0]?.date === first.date &&
      rows[0].hour === first.hour &&
      rows.at(-1).date === last.date &&
      rows.at(-1).hour === last.hour,
  );
  return rows;
}

export async function parseDetails(input, item, q) {
  const { html, schemas, meta } = document(input),
    film_page = url(item.slug);
  check(one([...html.matchAll(/<link\s+rel="canonical"\s+href="([^"]+)"/gi)])[1] === film_page);
  const event = one(schemas.filter((s) => s["@type"] === "VisualArtsEvent"));
  const place = event.location,
    address = place?.address;
  check(
    event.url === film_page &&
      event.name === item.title &&
      event.organizer?.url === root &&
      place?.name === "Cineteca Madrid" &&
      key(address?.streetAddress) === "plaza de legazpi 8" &&
      address.addressLocality === "Madrid" &&
      address.postalCode === "28045" &&
      address.addressCountry === "ES",
  );
  if (event.eventStatus != null && event.eventStatus !== "https://schema.org/EventScheduled") return [];
  const activity = one(meta);
  check(
    activity.entityBundle === "activity" &&
      activity.primaryCategory === "programacion" &&
      activity.subCategory1 === item.slug,
  );
  const taxonomy = activity.entityTaxonomy;
  if (taxonomy.category_md["452"] !== "Cine") return [];
  const block = one(fields(html, ["node--view-mode-full"])["node--view-mode-full"]).split(
    /<div class="[^"]*\bview-related\b/,
  )[0];
  const director = "field--name-field-director",
    format = "field-name-field-format",
    language = "field-name-field-language",
    filmed = "field--name-field-ano-filmacion",
    listing = "sb-sessions__items";
  const f = fields(block, [heading, director, format, language, filmed, listing, lengthField]);
  check(visible(one(f[heading])) === item.title);
  if (omit.test(key(visible(block))) || !f[director]) return [];
  check(
    visible(one(f[director])) &&
      duration(f) === item.minutes &&
      visible(one(f[format])).startsWith("Formato: "),
  );
  const version = visible(one(f[language])),
    year = f[filmed] ? visible(one(f[filmed])) : "";
  check(
    version.startsWith("Idioma: ") &&
      version.length > 8 &&
      version.length <= 104 &&
      (!year || /^(?:18|19|20)\d\d$/.test(year)),
  );
  const shows = sessions(
    one(f[listing]),
    stamp(event.startDate, q.cal),
    stamp(event.endDate, q.cal),
    q.cal,
    Object.values(taxonomy.area),
  );
  const labels = new Set(
    shows.map(({ date, hour }) => {
      const day = new Date(date);
      return [day.getUTCMonth() + 1, day.getUTCDate(), days[day.getUTCDay()].slice(0, 3), hour].join("|");
    }),
  );
  check(item.slots.every((s) => labels.has(s.join("|"))));
  const film = 8000000000000000 + parseInt((await digest("cineteca:" + item.slug)).slice(0, 12), 16);
  const checked = new Date().toISOString();
  return shows.map((r) => ({
    ...r,
    film,
    film_page,
    duration_source: film_page,
    source: home,
    checked,
    title: item.title,
    minutes: item.minutes,
    year: Number(year),
    version: version.slice(8),
  }));
}

export async function cineteca(site, q, cached, notices) {
  check(
    site.id === 2000000003 &&
      site.recinto_id === "es-madrid-cineteca" &&
      site.adaptador === "cineteca" &&
      site.nombre === "Cineteca Madrid" &&
      site.url_cartelera === home,
  );
  let next = 0;
  async function read(address) {
    if (next > Date.now()) await new Promise((resolve) => setTimeout(resolve, next - Date.now()));
    next = Date.now() + 1000;
    return page(address);
  }
  const index = await cached("cineteca-indice-" + q.cal.today, 900, async () => parse(await read(home)));
  const date = new Date(q.date),
    weekday = days[date.getUTCDay()].slice(0, 3);
  const selected = [];
  for (const item of index) {
    const hours = item.slots
      .filter(([m, d, w]) => m === date.getUTCMonth() + 1 && d === date.getUTCDate() && w === weekday)
      .map((s) => s[3]);
    if (hours.some((hour) => passes({ ...q, tags: [] }, { title: item.title, hour })))
      selected.push({ item, hours });
  }
  const result = [];
  let failure;
  for (const { item, hours } of selected.slice(0, 4)) {
    try {
      const rows = await cached("cineteca-ficha-" + item.slug, 900, async () =>
        parseDetails(await read(url(item.slug)), item, q),
      );
      const daily = rows.filter((r) => r.date === q.date);
      if (!daily.length) continue;
      check(
        daily.every((r) => r.title === item.title && r.minutes === item.minutes) &&
          daily
            .map((r) => r.hour)
            .sort()
            .join() === hours.sort().join(),
      );
      for (const row of daily)
        if (passes({ ...q, tags: q.tags ?? [] }, row)) result.push({ ...row, id: site.id });
    } catch (error) {
      failure = error;
      if (error.retryAfter || error.quota) break;
    }
  }
  notices.push(notice);
  if (failure && !result.length) throw failure;
  if (failure || selected.length > 4)
    notices.push("No se pudieron comprobar todas las fichas de Cineteca Madrid.");
  else if (!result.length)
    notices.push("Sin proyecciones confirmadas en Cineteca Madrid el " + q.date + ". " + home);
  return result;
}
