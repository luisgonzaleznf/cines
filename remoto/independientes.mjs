// Pases explícitos de Cine Juventud y el Palacio de Congresos de Jaca.
import { key, isoDay, passes } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";
import { durationFor, mergeSchedule } from "./programacion.mjs";

const juventud = 698,
  jaca = 16938825;
const sites = new Map([
  [
    juventud,
    [
      "Cine Juventud Ciudad Rodrigo",
      "Ciudad Rodrigo",
      "Travesia Campo San Vicente",
      "37500",
      "https://cinejuventud.com/",
    ],
  ],
  [
    jaca,
    [
      "Palacio de Congresos de Jaca",
      "Jaca",
      "Avenida Juan XXIII 17",
      "22700",
      "https://congresosjaca.es/programas/cine-en-jaca/",
    ],
  ],
]);
const days = "domingo lunes martes miercoles jueves viernes sabado".split(" ");
const months =
  "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");
const day = 86400000;
const stamp = /^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:00(?:Z|\+0[012]:00)$/;
function one(values) {
  check(values.length === 1);
  return values[0];
}
function attr(tag, name) {
  const match = new RegExp("\\s" + name + "\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)')", "i").exec(tag);
  return visible(match?.[1] ?? match?.[2]);
}
function has(tag, cls) {
  return attr(tag, "class").split(" ").includes(cls);
}
function hidden(tag) {
  return (
    /\shidden(?:\s|=|>)/i.test(tag) ||
    attr(tag, "aria-hidden") === "true" ||
    /\bvc_hidden-/.test(attr(tag, "class")) ||
    /display\s*:\s*none|visibility\s*:\s*hidden/i.test(attr(tag, "style"))
  );
}
// El contenido se acota por elemento. No arrastrar horarios de una columna a la siguiente.
function elements(html, tag, cls) {
  const stack = [],
    result = [];
  for (const m of html.matchAll(new RegExp("</?" + tag + "\\b[^>]*>", "gi"))) {
    if (m[0][1] === "/") {
      const open = stack.pop();
      check(open);
      if (!cls || has(open.tag, cls)) result.push({ ...open, body: html.slice(open.start, m.index) });
    } else {
      check(stack.length < 80);
      stack.push({ tag: m[0], start: m.index + m[0].length, hidden: stack.at(-1)?.hidden || hidden(m[0]) });
    }
  }
  check(!stack.length);
  return result;
}
const part = (html, tag, cls) => visible(one(elements(html, tag, cls)).body);
function week(html, q) {
  const label = one(
    elements(html, "h3")
      .map((x) => key(visible(x.body)))
      .filter((x) => x.startsWith("cartelera del ")),
  );
  const m = /^cartelera del (\d{1,2})(?: de ([a-z]+))? al (\d{1,2}) de ([a-z]+)(?: de (\d{4}))?$/.exec(label);
  check(m);
  const candidates = Array.from({ length: 21 }, (_, i) => new Date(Date.parse(q.cal.today) + (i - 6) * day));
  const near = (number, month) =>
    one(candidates.filter((d) => d.getUTCDate() === Number(number) && months[d.getUTCMonth()] === month));
  const first = near(m[1], m[2] || m[4]),
    last = near(m[3], m[4]);
  check(last >= first && last - first < 7 * day && (!m[5] || Number(m[5]) === last.getUTCFullYear()));
  const dates = new Map();
  for (let t = first.getTime(); t <= last; t += day)
    dates.set(days[new Date(t).getUTCDay()].slice(0, 2), isoDay(t));
  return { dates, first };
}
function poster(card, first) {
  const image = one(
    [...card.matchAll(/<img\b[^>]*>/gi)].map((m) => m[0]).filter((tag) => has(tag, "vc_single_image-img")),
  );
  const label = attr(image, "alt"),
    size = attr(image, "width") + "x" + attr(image, "height");
  check(label === attr(image, "title") && /^[1-9]\d{1,3}x[1-9]\d{1,3}$/.test(size));
  const src =
    /^https:\/\/cinejuventud\.com\/wp-content\/uploads\/(\d{4})\/(0[1-9]|1[0-2])\/([\p{L}\p{Nd}_-]{1,180})\.(?:jpe?g|png|webp)$/iu.exec(
      attr(image, "src"),
    );
  check(src && [src[3], src[3].replace(/-\d+$/, "")].some((s) => s.toLowerCase() === label.toLowerCase()));
  const age = (first.getUTCFullYear() - Number(src[1])) * 12 + first.getUTCMonth() + 1 - Number(src[2]);
  check(age >= 0 && age <= 2 && label.endsWith("-" + size));
  const raw = label.slice(0, -size.length - 1);
  check(/^[\p{L}\p{Nd}]+(?:-[\p{L}\p{Nd}]+)*$/u.test(raw) && /\p{L}/u.test(raw));
  return raw.slice(0, 1).toUpperCase() + raw.slice(1).replaceAll("-", " ");
}
function* ciudadRodrigo(html, q) {
  check(
    key(part(html, "title")) === "cine juventud tu cine en ciudad rodrigo" &&
      key(part(html, "footer")).includes(
        "cine juventud travesia campo de san vicente 37500 ciudad rodrigo salamanca",
      ),
  );
  const { dates, first } = week(html, q);
  const cards = elements(html, "div", "wpb_column");
  check(cards.length && cards.length <= 100);
  for (const card of cards) {
    if (card.hidden) continue;
    const groups = elements(card.body, "div", "qode-accordion-holder");
    if (!groups.length) continue;
    const schedule = one(groups);
    check(key(part(schedule.body, "h4")) === "horarios");
    const title = poster(card.body, first);
    const lines = elements(one(elements(schedule.body, "div", "qode-accordion-content")).body, "h3");
    check(lines.length);
    for (const node of lines) {
      const m = /^([a-záéíóú]{2}) (\d\d:\d\d(?:\s*-\s*\d\d:\d\d)*)$/i.exec(visible(node.body));
      check(m && dates.has(key(m[1])));
      for (const hour of m[2].split("-"))
        yield { title, date: dates.get(key(m[1])), hour: hour.trim(), version: "" };
    }
  }
}
function venue(event) {
  const site = event.location,
    addr = site.address;
  check(
    event["@type"] === "Event" &&
      event.eventStatus === "https://schema.org/EventScheduled" &&
      event.eventAttendanceMode === "https://schema.org/OfflineEventAttendanceMode" &&
      key(site.name) === "palacio de congresos de jaca" &&
      key(addr.streetAddress) === "av juan xxiii 17" &&
      key(addr.addressLocality) === "jaca" &&
      addr.postalCode === "22700" &&
      key(addr.addressCountry) === "espana",
  );

  return site.name;
}
function jacaCard(event, cards, first, last) {
  const place = venue(event);
  check(
    /^https:\/\/congresosjaca\.es\/evento\/cine-(?=.{1,180}\/$)[a-z0-9]+(?:-[a-z0-9]+)*\/$/.test(event.url),
  );
  const card = one(cards.filter((x) => attr(x.link.tag, "href") === event.url));
  const { link, body } = card;
  const field = (cls) => part(body, "span", cls);
  check(visible(link.body) === event.name && field("decm_venue") === place);
  check(part(body, "p", "ecs-excerpt") === event.description.trim().replace(/\s+/g, " "));
  const endMonth =
    first.getUTCMonth() === last.getUTCMonth() ? "" : months[last.getUTCMonth()].slice(0, 3) + " ";
  const label =
    months[first.getUTCMonth()].slice(0, 3) +
    " " +
    first.getUTCDate() +
    " " +
    endMonth +
    last.getUTCDate() +
    " " +
    last.getUTCFullYear();
  // Se contrasta el intervalo con lo impreso. Las horas locales proceden de cada línea visible.
  check(
    key(field("decm_date")) === label &&
      field("decm_time") === event.startDate.slice(11, 16) + " - " + event.endDate.slice(11, 16),
  );

  return card;
}
function eventImage(html) {
  const img = one([...html.matchAll(/<img\b[^>]*>/gi)].map((m) => m[0]).filter((tag) => attr(tag, "src")));
  return attr(img, "src");
}
function childrenLink(event, cards, first, last, title) {
  // La tarjeta solo permite localizar la ficha, nunca generar un pase.
  const card = jacaCard(event, cards, first, last);
  const id = /^event_article_([1-9]\d{0,9})$/.exec(attr(card.tag, "id"));
  const hour = event.startDate.slice(11, 16);
  check(id && title.length <= 512 && first < last && hour === event.endDate.slice(11, 16));
  check(
    /^https:\/\/congresosjaca\.es\/wp-content\/uploads\/\d{4}\/\d{2}\/[\p{L}\d_-]{1,180}\.(?:jpe?g|png|webp)$/iu.test(
      event.image,
    ),
  );
  check(!card.hidden && eventImage(card.body) === event.image);
  check(
    ![...card.body.matchAll(/<(?:span|p)\b[^>]*>/gi)].some(
      ([tag]) => /\b(?:decm_date|decm_time|decm_venue|ecs-excerpt)\b/.test(attr(tag, "class")) && hidden(tag),
    ),
  );
  return {
    title,
    name: event.name,
    url: event.url,
    post: id[1],
    poster: event.image,
    dates: [isoDay(first), isoDay(last)],
    hour,
  };
}

function* palacio(html, events, q, children) {
  check(
    key(part(html, "title")) === "cine en jaca palacio de congresos y exposiciones de jaca" &&
      key(part(html, "footer")).includes("avenida juan xxiii 17 jaca"),
  );
  check(Array.isArray(events) && events.length && events.length <= 100);
  const cards = elements(html, "article", "act-post").map(({ body, tag, hidden }) => {
    const link = one(elements(one(elements(body, "h3", "entry-title")).body, "a"));
    return { link, body, tag, hidden };
  });
  for (const event of events) {
    const movie = /^CINE «([^«»]+)»$/i.exec(event.name);
    if (!movie || event.eventStatus !== "https://schema.org/EventScheduled") continue;
    check(key(movie[1]) && stamp.test(event.startDate) && stamp.test(event.endDate));
    const start = event.startDate.slice(0, 10),
      end = event.endDate.slice(0, 10);
    const first = new Date(start),
      last = new Date(end);
    check(isoDay(first) === start && isoDay(last) === end);
    if (end < q.cal.today || last < first || last - first >= 7 * day) continue;
    if (event.description === "CINE INFANTIL") {
      try {
        children.push(childrenLink(event, cards, first, last, movie[1]));
      } catch {
        // Una ficha incompleta no invalida otros pases desglosados.
      }
      continue;
    }
    const lines = event.description
      .split(/\r?\n/)
      .map((x) => x.trim().replace(/\s+/g, " "))
      .filter(Boolean)
      .map((x) =>
        /^([a-záéíóú]+) (\d{1,2}) (?:de )?([a-z]+),?\s*(?:-\s*)?([01]?\d|2[0-3])(?:[:.]([0-5]\d))?\s*h\.?\s*(?:\((VOSE)\))?$/i.exec(
          x,
        ),
      );
    // Un rango sin desglose diario no confirma una sesión.
    if (!lines.length || !lines.every(Boolean)) continue;
    jacaCard(event, cards, first, last);
    const dates = [];
    for (let t = first.getTime(); t <= last; t += day) dates.push(new Date(t));
    const timing = durationFor(event.url, movie[1], "poster", [event.image]);
    const shows = lines.map((m) => {
      const d = one(
        dates.filter(
          (d) =>
            d.getUTCDate() === Number(m[2]) &&
            months[d.getUTCMonth()] === key(m[3]) &&
            days[d.getUTCDay()] === key(m[1]),
        ),
      );
      return {
        ...timing,
        title: movie[1],
        date: isoDay(d),
        hour: m[4].padStart(2, "0") + ":" + (m[5] || "00"),
        version: m[6] ? "VOSE" : "",
      };
    });
    check(
      shows[0].date === start &&
        shows.at(-1).date === end &&
        shows[0].hour + ":00" === event.startDate.slice(11, 19) &&
        shows.at(-1).hour + ":00" === event.endDate.slice(11, 19),
    );
    yield* shows;
  }
}
function document(html, source, id) {
  html = html.replace(/<!--[\s\S]*?-->|<(style|svg|noscript|template)\b[^>]*>[\s\S]*?<\/\1>/gi, "");
  let schema;
  if (id === jaca) {
    const data = one(
      [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)].filter(
        (m) => attr(m[1], "type") === "application/ld+json",
      ),
    );
    schema = JSON.parse(data[2]);
  }
  html = html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, "");
  const canonical = one(
    [...html.matchAll(/<link\b[^>]*>/gi)].map((m) => m[0]).filter((tag) => attr(tag, "rel") === "canonical"),
  );
  check(attr(canonical, "href") === source);

  return { html, schema };
}

async function index(input, id, q) {
  const source = sites.get(id)[4];
  const { html, schema } = document(input, source, id);
  if (id === jaca) check(schema["@context"] === "https://schema.org");
  const children = [];
  const items = id === juventud ? ciudadRodrigo(html, q) : palacio(html, schema["@graph"], q, children);
  return { shows: await listings(items, id, q, source), children };
}

export async function parseIndependientes(html, id, q) {
  return (await index(html, id, q)).shows;
}

function childShows(input, item, q) {
  const { html, schema } = document(input, item.url, jaca);
  check(key(part(html, "title")) === key(item.name) + " palacio de congresos y exposiciones de jaca");
  check(Array.isArray(schema));
  const event = one(schema),
    place = venue(event);
  check(
    ["http://schema.org", "https://schema.org"].includes(event["@context"]) &&
      event.name === item.name &&
      event.url === item.url &&
      event.image === item.poster &&
      visible(event.description.replaceAll("\\n", "")) === "<p>CINE INFANTIL</p>",
  );
  const main = one(elements(html, "div", "tribe-events-single"));
  check(
    !main.hidden &&
      attr(main.tag, "id") === "tribe-events-content" &&
      part(main.body, "h1", "tribe-events-single-event-title") === item.name,
  );
  const post = one(elements(main.body, "div", "tribe_events"));
  check(
    !post.hidden &&
      attr(post.tag, "id") === "post-" + item.post &&
      has(post.tag, "status-publish") &&
      has(post.tag, "tribe_events_cat-cine"),
  );
  check(eventImage(one(elements(post.body, "div", "tribe-events-event-image")).body) === item.poster);
  check(
    part(post.body, "li", "tribe-venue") === place &&
      key(part(post.body, "span", "tribe-address")) === "av juan xxiii 17 jaca huesca 22700 espana",
  );
  check(
    !/\b(?:cancelad[ao]s?|anulad[ao]s?|aplazad[ao]s?|suspendid[ao]s?|cambio de fecha)\b/.test(
      key(visible(main.body)),
    ),
  );
  const description = one(elements(post.body, "div", "tribe-events-single-event-description"));
  const lines = elements(description.body, "p");
  check(
    lines.length >= 2 &&
      !description.hidden &&
      ![...description.body.matchAll(/<[a-z][^>]*>/gi)].some((m) => hidden(m[0])),
  );
  const pair =
    /^([a-záéíóú]+) (\d{1,2}) de ([a-z]+) y ([a-záéíóú]+) (\d{1,2})(?: de ([a-z]+))?, ((?:[01]\d|2[0-3]):[0-5]\d) h\.?$/i.exec(
      visible(lines[0].body),
    );
  const length = /^Duración: ([1-9]\d{0,3}) min\.?$/i.exec(visible(lines[1].body));
  check(pair && length && Number(length[1]) <= 1440 && pair[7] === item.hour);
  check(!lines.slice(2).some((n) => /\b(?:duración:|\d{1,2}:\d{2}\b)/i.test(visible(n.body))));
  const schedule = one(elements(main.body, "div", "tribe-events-schedule")).body;
  // Ambos días deben figurar en la misma frase. Los sellos técnicos solo
  // sirven para contrastar las etiquetas civiles, sin convertir sus zonas.
  const entries = [
    ["start", pair[1], pair[2], pair[3]],
    ["end", pair[4], pair[5], pair[6] || pair[3]],
  ];
  const rows = entries.map(([side, weekday, number, month], i) => {
    const date = item.dates[i],
      d = new Date(date);
    check(
      key(weekday) === days[d.getUTCDay()] &&
        Number(number) === d.getUTCDate() &&
        key(month) === months[d.getUTCMonth()],
    );
    const label = d.getUTCDate() + "/" + months[d.getUTCMonth()] + " - " + pair[7];
    const value = one(elements(post.body, "abbr", "tribe-events-" + side + "-datetime"));
    check(
      attr(value.tag, "title") === date &&
        visible(value.body) === label &&
        part(schedule, "span", "tribe-event-date-" + side) === label,
    );
    const stamp = event[side + "Date"];
    check(
      stamp.slice(0, 19) === date + "T" + pair[7] + ":00" &&
        /^(?:Z|\+0[012]:00|\+02:30)$/.test(stamp.slice(19)),
    );
    return {
      title: item.title,
      date,
      hour: pair[7],
      minutes: Number(length[1]),
      version: "",
      film_page: item.url,
      duration_source: item.url,
    };
  });
  return listings(rows, jaca, q, item.url);
}

async function listings(items, id, q, source) {
  const result = [],
    films = new Map(),
    checked = new Date().toISOString();
  for (const row of items) {
    check(
      key(row.title) &&
        row.title.length <= 512 &&
        result.length < 300 &&
        q.cal.local(row.date, row.hour) !== null,
    );
    const identity = (id === juventud ? "cine-juventud:" : "palacio-jaca:") + key(row.title);
    if (!films.has(identity))
      films.set(identity, 8000000000000000 + parseInt((await digest(identity)).slice(0, 12), 16));
    result.push({ minutes: 0, ...row, id, source, checked, film: films.get(identity) });
  }
  return result;
}
export async function independientes(rows, cinemas, q, cached, notices) {
  let confirmed = false;
  for (const [id, [name, city, street, postal, source]] of sites) {
    const matches = cinemas.filter((c) => c.id === id);
    if (matches.length !== 1) continue;
    const c = matches[0];
    if (
      key(c.nombre) !== key(name) ||
      key(c.localidad_nombre) !== key(city) ||
      key(c.direccion) !== key(street) ||
      c.codigo_postal !== postal
    )
      continue;
    let shows,
      children,
      next = 0;
    try {
      ({ shows, children } = await cached("independientes-v2-" + id + "-" + q.cal.today, 900, async () => {
        next = Date.now() + 1000;
        return index(await page(source), id, q);
      }));
    } catch {
      notices.push("No se pudo validar la programación de " + name + ". " + source);
      continue;
    }
    const selected = shows.filter((x) => x.date === q.date);
    const candidates = children.filter(
      (item) =>
        item.dates.includes(q.date) &&
        passes({ ...q, tags: [] }, item) &&
        !selected.some((row) => row.hour === item.hour && key(row.title) === key(item.title)),
    );
    if (candidates.length) {
      try {
        const item = one(candidates);
        const fingerprint = await digest(JSON.stringify(item));
        const extra = await cached("jaca-infantil-" + fingerprint, 900, async () => {
          if (next > Date.now()) await new Promise((resolve) => setTimeout(resolve, next - Date.now()));
          return childShows(await page(item.url), item, q);
        });
        selected.push(...extra.filter((row) => row.date === q.date));
      } catch {
        notices.push("No se pudo validar la ficha de cine infantil de Jaca. " + source);
      }
    }
    if (!selected.length) {
      notices.push(
        name + " no muestra pases con fecha y hora comprobables para el " + q.date + ". " + source,
      );
      continue;
    }
    confirmed = true;
    if (id === juventud)
      notices.push("Cine Juventud identifica los títulos mediante el texto alternativo de sus carteles.");
    mergeSchedule(rows, selected, notices, id);
  }
  return confirmed;
}
