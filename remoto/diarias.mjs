// Páginas públicas de una sola sede. No se siguen enlaces de compra ni se guarda HTML.
import { data, key } from "./consulta.mjs";
import { visible } from "./exhibidores.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { durationFor, mergeSchedule } from "./programacion.mjs";

const GOLEM = 17097802,
  NUMAX = 16746220,
  CRISTAL = 689,
  TENERIFE = 17226228,
  BABEL = 593;
const sites = new Map([
  [
    TENERIFE,
    [
      "Multicines Tenerife",
      "San Cristóbal de La Laguna",
      "CC Alcampo, Camino de la Hornera s/n",
      "38208",
      "https://multicinestenerife.com/cartelera-tenerife",
    ],
  ],
  [
    BABEL,
    ["Cines Babel", "Valencia", "C/ Vte Sancho Tello, 10", "46021", "https://cinesbabel.com/cartelera/"],
  ],
  [
    GOLEM,
    [
      "Golem Yamaguchi",
      "Pamplona",
      "Plaza Yamaguchi, 9 bajo",
      "31008",
      "https://www.golem.es/golem/golem-yamaguchi/",
    ],
  ],
  [
    NUMAX,
    [
      "NUMAX",
      "Santiago de Compostela",
      "Concepcion Arenal, 9, Baixo",
      "15702",
      "https://www.numax.org/cinema?locale=es",
    ],
  ],
  [
    CRISTAL,
    [
      "Cines Cristal",
      "Lugo",
      "Calle Monteros Río, 25-27",
      "27002",
      "https://www.cristalcines.com/peliculas/cartelera",
    ],
  ],
]);
const weekdays = "domingo lunes martes miercoles jueves viernes sabado".split(" ");
const months =
  "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");
const weekday = (day) => weekdays[new Date(day).getUTCDay()];
const one = (items) => {
  check(items.length === 1);
  return items[0];
};
function attr(tag, name) {
  const match = new RegExp("\\s" + name + "\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)')", "i").exec(tag);
  return visible(match?.[1] ?? match?.[2]);
}
// Descartar las clases ausentes antes de decodificar miles de celdas del horario semanal.
const has = (tag, cls) =>
  (tag.includes(cls) || tag.includes("&")) &&
  (tag === '<div class="' + cls + '">' || attr(tag, "class").split(" ").includes(cls));

// Respetar los límites de las celdas y div anidados, incluso cuando hay otros
// recintos o películas en la página. Solo se reconocen etiquetas conocidas.
function elements(html, tag, cls) {
  const stack = [],
    result = [];
  const pattern = new RegExp("</?" + tag + "\\b[^>]*>", "gi");
  let match;
  while ((match = pattern.exec(html))) {
    if (match[0][1] === "/") {
      const open = stack.pop();
      check(open);
      if (!cls || has(open[0], cls))
        result.push({ tag: open[0], body: html.slice(open.index + open[0].length, match.index) });
    } else {
      check(stack.length < 64);
      stack.push(match);
    }
  }
  check(!stack.length);
  return result;
}
const part = (html, tag, cls) => visible(one(elements(html, tag, cls)).body);
const dateLabel = (date) => date.split("-").reverse().join("/");

// Solo se verifica la consistencia dentro del documento. Ningún código de venta
// pasa a la caché ni a la respuesta pública.
function performanceId(seen, code, identity) {
  const value = JSON.stringify(identity);
  check(!seen.has(code) || seen.get(code) === value);
  seen.set(code, value);
}

function golem(html, q, add) {
  check(key(part(html, "title")) === "cartelera golem yamaguchi");
  check(key(visible(html)).includes("plaza yamaguchi 9 31008 pamplona"));
  const anchors = elements(html, "a");
  check(elements(html, "span", "txtNegDia").length === 1);
  const selected = one(anchors.filter((a) => elements(a.body, "span", "txtNegDia").length));
  const path = "/golem/golem-yamaguchi";
  check([path, path + "/" + q.date.replaceAll("-", "")].includes(attr(selected.tag, "href")));
  const label = part(selected.body, "span", "txtNegDia");
  check(label.endsWith(" " + dateLabel(q.date)) && key(label.slice(0, -11)) === weekday(q.date));
  let count = 0;
  const seen = new Map();
  for (const cell of elements(html, "td")) {
    if (attr(cell.tag, "bgcolor") !== "#ffffff" || /<td\b[^>]*\sbgcolor=["']#ffffff["']/i.test(cell.body))
      continue;
    const slots = elements(cell.body, "a", "horaXXXL");
    if (!slots.length) continue;
    const link = one(elements(cell.body, "a", "txtNegXXL"));
    const movie = /^\/golem\/pelicula\/([^/?#]+)$/.exec(attr(link.tag, "href"));
    const raw = visible(link.body),
      title = raw.replace(/\s*\(V\.O\.S\.E\.\)$/i, "");
    check(movie && key(movie[1]) === key(raw));
    const url = "https://www.golem.es/golem/pelicula/" + encodeURI(movie[1]);
    const posters = elements(cell.body, "a")
      .filter((a) => attr(a.tag, "href") === movie[0])
      .flatMap((a) => [...a.body.matchAll(/<img\b[^>]*>/gi)].map(([tag]) => attr(tag, "src")));
    const timing = durationFor(url, raw, "poster", posters);
    for (const slot of slots) {
      const sale =
        /^\/golem\/urlcheck\.php\?idCine=2&perfCode=([1-9]\d{0,11})&eventCode=([1-9]\d{0,11})$/.exec(
          attr(slot.tag, "href"),
        );
      check(sale);
      const hour = visible(slot.body);
      performanceId(seen, sale[1], [sale[2], raw, hour]);
      add("golem-yamaguchi", key(title), title, q.date, hour, raw === title ? "" : "VOSE", timing);
      count++;
    }
  }
  check(count > 0 && count <= 150 && count === anchors.filter((a) => has(a.tag, "horaXXXL")).length);
}

function numax(html, q, add) {
  check(key(part(html, "title")) === "cine numax");
  check(key(visible(html)).includes("concepcion arenal 9 bajo 15702 santiago de compostela"));
  const stamp = attr(one(elements(html, "time", "day-date")).tag, "datetime");
  const today = q.cal.today;
  // El bloque con versiones avanza al siguiente día con pases al terminar la jornada.
  const first = stamp.slice(0, 10);
  check(
    first >= today &&
      first <= q.cal.plus(27) &&
      /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+0[12]:00$/.test(stamp) &&
      q.cal.stamp(Date.parse(stamp)) === stamp,
  );
  const versions = new Map();
  for (const block of elements(html, "dl", "event")) {
    const clock = one(elements(block.body, "time", "date-hour")),
      hour = visible(clock.body);
    check(attr(clock.tag, "datetime") === dateLabel(first).replaceAll("/", "-") + " " + hour);
    const link = one(elements(one(elements(block.body, "h1", "product-title")).body, "a"));
    const identity = [attr(link.tag, "href"), key(visible(link.body)), hour].join("|");
    const lang = visible(elements(block.body, "p", "product-lang-version")[0]?.body);
    check(!versions.has(identity));
    versions.set(identity, ["VOSE", "VO"].includes(lang) ? lang : "");
  }
  check(!versions.size || [...versions.keys()].some((x) => x.endsWith("|" + stamp.slice(11, 16))));
  const days = Array.from({ length: 28 }, (_, n) => q.cal.plus(n));
  const cards = elements(html, "article", "at-product-summary-featured-film");
  check(cards.length && cards.length <= 100);
  let previous = first;
  for (const card of cards) {
    const link = one(elements(card.body, "a", "product-link"));
    const url = attr(link.tag, "href");
    const match = /^https:\/\/www\.numax\.org\/cine\/ficha\/([a-z0-9-]{1,180})$/.exec(url);
    const title = part(link.body, "h1", "product-title"),
      label = part(link.body, "p", "date-hour");
    const fields = /^([a-záéíóú]+) (\d{1,2}) a las (\d\d:\d\d(?: y a las \d\d:\d\d)*)$/i.exec(label);
    check(match && key(title) && fields);
    const date = one(days.filter((d) => Number(d.slice(-2)) === Number(fields[2])));
    check(date >= previous && key(fields[1]) === (date === today ? "hoy" : weekday(date)));
    previous = date;
    const half = title.slice(0, Math.floor(title.length / 2));
    const name = title === half + half && key(half) === key(match[1]) ? half : title;
    const authors = elements(link.body, "p", "product-author").map((p) => visible(p.body));
    const timing = durationFor(url, name, "director", authors);
    for (const hour of fields[3].split(" y a las ")) {
      let version = "";
      if (date === first) {
        const identity = [url, key(title), hour].join("|");
        check(versions.has(identity));
        version = versions.get(identity);
        versions.delete(identity);
      }
      if (!key(title).includes("sesion de escucha"))
        add("numax", match[1], name, date, hour, version, timing);
    }
  }
  check(!versions.size);
}

const cristalRoot = "https://www.cristalcines.com/";
function cristalMetadata(raw) {
  const events = new Map();
  const scripts = [...raw.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)].filter(
    (m) => attr(m[1], "type") === "application/ld+json",
  );
  if (scripts.length !== 1) return { movies: [], events };
  let schema;
  try {
    schema = JSON.parse(scripts[0][2]);
  } catch {
    return { movies: [], events };
  }
  // Los metadatos enriquecen la cartelera. Nunca generan horarios o entradas.
  const graph = schema?.["@graph"];
  if (!Array.isArray(graph)) return { movies: [], events };
  const movies = graph.filter((x) => x?.["@type"] === "Movie");
  const theaters = graph.filter((x) => x?.["@type"] === "MovieTheater");
  const site = theaters[0],
    address = site?.address;
  if (
    schema["@context"] !== "https://schema.org" ||
    theaters.length !== 1 ||
    site["@id"] !== cristalRoot + "#movietheater" ||
    site.url !== cristalRoot ||
    site.name !== "Cristal Cines" ||
    address?.addressLocality !== "Lugo" ||
    address.postalCode !== "27002" ||
    address.addressCountry !== "ES"
  )
    return { movies, events };
  for (const event of graph) {
    if (event?.["@type"] !== "ScreeningEvent") continue;
    const url = event.offers?.url;
    if (typeof url === "string") events.set(url, events.has(url) ? null : event);
  }
  return { movies, events };
}

function cristalCast(event, movieId, title, date, hour, cal) {
  // CAST y el idioma del pase acreditan castellano, sin precisar si hay doblaje.
  if (!event || !movieId) return "";
  const start = cal.local(date, hour);
  if (
    event.name === title &&
    event.workPresented?.["@id"] === movieId &&
    Object.keys(event.workPresented).length === 1 &&
    event.location?.["@id"] === cristalRoot + "#movietheater" &&
    Object.keys(event.location).length === 1 &&
    event.eventStatus === "https://schema.org/EventScheduled" &&
    event.eventAttendanceMode === "https://schema.org/OfflineEventAttendanceMode" &&
    start !== null &&
    event.startDate === cal.stamp(start) &&
    event.offers["@type"] === "Offer" &&
    event.inLanguage === "es-ES"
  )
    return "Castellano (CAST)";
  return "";
}

function cristalDuration(card, link, raw, movies) {
  const url = attr(link.tag, "href");
  if (!data.durations[url]) return {};
  const posters = elements(card.body, "a", "tmb-poster-link");
  if (posters.length !== 1) return {};
  const poster = posters[0];
  if (["href", "data-movie-id", "data-movie-title"].some((k) => attr(poster.tag, k) !== attr(link.tag, k)))
    return {};
  const images = [...poster.body.matchAll(/<img\b[^>]*>/gi)].map(([tag]) => attr(tag, "src"));
  const timing = durationFor(url, raw, "poster", images);
  const matches = movies.filter((movie) => movie.url === url);
  if (!timing.minutes || matches.length !== 1) return {};
  const [movie] = matches;
  if (movie.name !== raw || movie.image !== images[0]) return {};
  // El ICAA acredita la duración del largometraje, no el idioma del pase.
  if (movie.duration == null || movie.duration === "" || movie.duration === "PT0M") return timing;
  const minutes = Number(/^PT([1-9]\d{0,3})M$/.exec(movie.duration)?.[1]);
  return minutes && minutes <= 1440 ? { minutes, duration_source: sites.get(CRISTAL)[4] } : {};
}

function cristal(html, q, add, { movies, events }) {
  check(key(part(html, "title")) === "cartelera cristal cines lugo");
  check(key(part(html, "h1")) === "cartelera de cristal cines lugo");
  const canonical = one(
    [...html.matchAll(/<link\b[^>]*>/gi)].filter((m) => attr(m[0], "rel") === "canonical"),
  );
  check(attr(canonical[0], "href") === sites.get(CRISTAL)[4]);
  const tabs = elements(html, "div", "tmb-day-item");
  check(tabs.length && tabs.length <= 28);
  const days = new Map();
  for (const [n, tab] of tabs.entries()) {
    const day = q.cal.plus(n),
      month = months[new Date(day).getUTCMonth()];
    const content = one(elements(tab.body, "div", "tmb-day-content"));
    const tag = attr(tab.tag, "data-tag"),
      number = part(content.body, "strong");
    check(has(content.tag, "active") === (n === 0));
    check([day.slice(-2), String(Number(day.slice(-2)))].includes(number) && key(tag) === number + month);
    check(key(part(content.body, "span", "tmb-day-month")) === month.slice(0, 3));
    check(key(part(content.body, "span", "tmb-day-name")) === (n === 0 ? "hoy" : weekday(day).slice(0, 3)));
    days.set(tag, day);
  }
  const cards = elements(html, "article", "tmb-movie-row");
  check(cards.length && cards.length <= 100);
  const seen = new Map();
  for (const card of cards) {
    const link = one(elements(card.body, "a", "tmb-movie-link"));
    const code = attr(link.tag, "data-movie-id");
    const movie = /^https:\/\/www\.cristalcines\.com\/ficha\/pelicula\/([1-9]\d{0,11})-([a-z0-9-]+)$/.exec(
      attr(link.tag, "href"),
    );
    check(movie && movie[1] === code);
    const raw = part(link.body, "h3", "tmb-movie-title");
    check(key(movie[2]) === key(raw) && raw === attr(link.tag, "data-movie-title"));
    const timing = cristalDuration(card, link, raw, movies);
    const title = raw.replace(/\s*\(\s*Versi[oó]n (?:en )?gall?eg[oa]\s*\)$/i, "");
    let movieId = cristalRoot + "#movie-" + code + "-" + movie[2];
    const url = attr(link.tag, "href");
    const matches = movies.filter((x) => x["@id"] === movieId || x.url === url);
    if (
      matches.length !== 1 ||
      matches[0].name !== raw ||
      matches[0]["@id"] !== movieId ||
      matches[0].url !== url
    )
      movieId = null;
    let count = 0;
    for (const group of elements(card.body, "div", "tmb-type-row")) {
      const tag = attr(group.tag, "data-day");
      check(days.has(tag) && has(group.tag, tag) && has(card.tag, tag));
      for (const button of elements(group.body, "a", "tmb-showtime-btn")) {
        count++;
        const hour = part(button.body, "strong");
        if (key(hour) === "sin funcion") continue;
        check(hour === attr(button.tag, "data-showtime"));
        const sale =
          /^https:\/\/www\.reservaentradas\.com\/entrada\/lugo\/cinescristal\/([a-z0-9-]+)\/([1-9]\d{0,11})\/\?step=1$/.exec(
            attr(button.tag, "href"),
          );
        check(sale && [key(title), key(raw)].includes(key(sale[1])));
        const format = attr(button.tag, "data-format"),
          tagText = part(button.body, "span");
        check((format === "normal" && tagText === "CAST") || (format === "vose" && tagText === "VOSE"));
        performanceId(seen, sale[2], [code, tag, hour, format]);
        let version = "";
        if (raw === title)
          version =
            format === "vose"
              ? "VOSE"
              : cristalCast(events.get(sale[0]), movieId, raw, days.get(tag), hour, q.cal);
        add("cristal-lugo", code, title, days.get(tag), hour, version, {
          ...timing,
          checkLanguage: raw !== title ? tagText : "",
        });
      }
    }
    check(count === elements(card.body, "a", "tmb-showtime-btn").length);
  }
}

function tenerifeMovie(card) {
  const link = one(elements(one(elements(card, "h3", "amy-movie-field-title")).body, "a"));
  const slug = /^https:\/\/multicinestenerife\.com\/pelicula\/([a-z0-9-]{1,180})$/.exec(
    attr(link.tag, "href"),
  );
  const poster = one(elements(one(elements(card, "div", "amy-movie-item-poster")).body, "a"));
  const raw = visible(link.body);
  check(
    slug &&
      attr(poster.tag, "href") === slug[0] &&
      attr(one(poster.body.match(/<img\b[^>]*>/gi) ?? []), "alt") === raw,
  );
  const cycle = raw.startsWith("Charlas de Cine: ") ? "Charlas de Cine" : "";
  const vose = raw.endsWith(" (VOSE)");
  let title = raw.replace(/^Charlas de Cine: /, "").replace(/ \(VOSE\)$/, "");
  const labels = elements(card, "div", "amy-movie-field-language");
  const lengths = elements(card, "span", "amy-movie-field-duration");
  check(labels.length <= 1 && lengths.length <= 1);
  const language = labels.length ? part(labels[0].body, "div", "amy-movie-custom-field-content") : "";
  check(!vose || !language || language === "VOSE");
  let version = ["VOSE", "Castellano", "Catalán (sin subtítulos)"].includes(language) ? language : "";
  if (vose) version = "VOSE";
  if (title.endsWith(" 3D")) {
    title = title.slice(0, -3);
    version = (version + " 3D").trim();
  }
  const length = /^(\d{1,2}) horas? ([0-5]?\d) minutos?$/.exec(visible(lengths[0]?.body));
  const total = length ? Number(length[1]) * 60 + Number(length[2]) : 0;
  const info = { minutes: total > 0 && total <= 1440 ? total : 0 };
  if (cycle) info.cycle = cycle;
  check(key(title));
  return { slug: slug[1], title, version, info };
}

function tenerife(html, q, add) {
  check(
    q.cal.zone === "Atlantic/Canary" &&
      key(part(html, "title")) ===
        "cartelera tenerife multicines tenerife cartelera tu cine en alcampo la laguna",
  );
  // La página pública no lleva sufijo, pero WordPress declara la variante -2.
  const source = sites.get(TENERIFE)[4];
  const canonical = attr(
    one((html.match(/<link\b[^>]*>/gi) ?? []).filter((x) => attr(x, "rel") === "canonical")),
    "href",
  );
  check([source, source + "-2"].includes(canonical));
  for (const meta of html.match(/<meta\b[^>]*>/gi) ?? [])
    if (attr(meta, "property") === "og:url") check(attr(meta, "content") === canonical);
  const table = one(elements(html, "div", "amy-movie-showtimews-wrapper"));
  check(
    !/<(?:del|s)\b|<[^>]*\s(?:hidden\b|aria-hidden=["']?true\b)|display\s*:\s*none|visibility\s*:\s*hidden/i.test(
      table.tag + table.body,
    ),
  );
  const rows = elements(table.body, "div", "amy-movie-showtimews-row");
  check(rows.length > 1 && rows.length <= 101 && one(rows.filter((x) => has(x.tag, "header"))) === rows[0]);
  check(key(part(rows[0].body, "h3", "showtimes-title")) === "horario semanal");
  const dates = Array.from({ length: 7 }, (_, i) => {
    const date = q.cal.plus(i);
    return { date, label: dateLabel(date), name: weekday(date) };
  });
  const cells = (row) => elements(row.body, "div", "amy-movie-showtimews-cell");
  const header = cells(rows[0]).filter((c) => c.body.includes("showtimes-day"));
  check(header.length === dates.length);
  for (const [i, { label, name }] of dates.entries()) {
    check(part(header[i].body, "div", "showtimes-day") === label);
    check(key(part(header[i].body, "h5")) === name);
  }
  const seen = new Set();
  let count = 0;
  for (const row of rows.slice(1)) {
    const columns = cells(row);
    const movie = one(columns.filter((c) => c.body.includes("amy-movie-item-poster")));
    const film = tenerifeMovie(one(elements(movie.body, "div", "amy-movie-item")).body);
    check(!seen.has(film.slug));
    seen.add(film.slug);
    const group = columns.filter((c) => c.body.includes("intro-date-time"));
    check(group.length === dates.length);
    for (const [i, { date, label, name }] of dates.entries()) {
      const stamp = one(elements(group[i].body, "div", "intro-date-time"));
      check(part(stamp.body, "div", "date") === label);
      check(key(part(stamp.body, "div", "th")) === name);
      const times = one(elements(group[i].body, "div", "amy-movie-intro-list"));
      for (const slot of elements(times.body, "div", "amy-movie-intro-times")) {
        const hour = part(slot.body, "span");
        check(visible(slot.body) === hour);
        add("multicines-tenerife", film.slug, film.title, date, hour, film.version, film.info);
        count++;
      }
    }
  }
  check(count === (table.body.match(/\bamy-movie-intro-times\b/g) ?? []).length);
}

function mergeTenerife(rows, local, notices, q) {
  // La misma obra puede usar «y» o «&», pero se exige el título completo
  // y el minuto exacto para conservar una entrada del proveedor.
  const slot = (x) => key(x.title.replaceAll(" & ", " y ")) + "|" + x.hour;
  const source = sites.get(TENERIFE)[4];
  const groups = new Map(),
    result = [];
  for (const ref of local) {
    const identity = slot(ref);
    if (!groups.has(identity)) groups.set(identity, { prior: [], official: [] });
    groups.get(identity).official.push(ref);
  }
  for (const row of rows) {
    const group = row.id === TENERIFE && (!row.date || row.date === q.date) && groups.get(slot(row));
    if (group) group.prior.push({ ...row, priorMinutes: row.minutes });
    else result.push(row);
  }
  for (const { prior, official } of groups.values()) {
    const refs =
      prior.length && new Set(prior.map((x) => key(x.title))).size === 1
        ? official.map((ref) => ({ ...ref, title: prior[0].title }))
        : official;
    mergeSchedule(prior, refs, notices, TENERIFE);
    for (const { priorMinutes: old, ...item } of prior) {
      if (item.source === source) {
        const { minutes } = item;
        if (old && minutes && old !== minutes) {
          Object.assign(item, {
            durations: { "CarteleraCines.es": old, Cine: minutes },
            minutes: Math.max(old, minutes),
            cinema_minutes_source: source,
            cinema_minutes_date: q.cal.today,
          });
        } else if (minutes && refs.every((ref) => ref.minutes === minutes)) item.duration_source = source;
        if (item.cycle === "Charlas de Cine") {
          // La taquilla de las charlas es independiente de la ordinaria.
          delete item.ticket;
          item.after_note =
            "Charlas de Cine en Multicines Tenerife puede incluir un coloquio. El metraje corresponde a la película.";
        }
      }
      result.push(item);
    }
  }
  rows.splice(0, rows.length, ...result);
}

function babelTitle(raw) {
  const [left, ...suffix] = raw.split(" – ");
  if (!suffix.length) return raw;
  const right = suffix.join(" – ");
  if (key(right) === "preestrenos exclusivos") return left;
  return /^(?:cine club|cine con cineastas|cine familiar|wilder cinema|morfilm|proyecto viridiana|\d+ anos \d+ peliculas)$/.test(
    key(left),
  )
    ? right
    : raw;
}

function babel(html, q, add) {
  check(key(part(html, "title")) === "cartelera cines babel");
  const canonical = one(
    [...html.matchAll(/<link\b[^>]*>/gi)].filter((m) => attr(m[0], "rel") === "canonical"),
  );
  check(attr(canonical[0], "href") === sites.get(BABEL)[4]);
  const meta = one(
    [...html.matchAll(/<meta\b[^>]*>/gi)].filter((m) => attr(m[0], "property") === "article:modified_time"),
  );
  const stamp = attr(meta[0], "content");
  check(
    /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|[+-]\d\d:\d\d)$/.test(stamp) && Number.isFinite(Date.parse(stamp)),
  );
  const updated = q.cal.stamp(Date.parse(stamp)).slice(0, 10);
  check(updated >= q.cal.plus(-14) && updated <= q.cal.today);
  // El año se resuelve en una ventana inferior a un año y se comprueba el día de la semana.
  const days = new Map();
  for (let n = -14; n <= 90; n++) {
    const date = q.cal.plus(n);
    days.set(Number(date.slice(-2)) + " " + months[new Date(date).getUTCMonth()].slice(0, 3), date);
  }
  const cards = elements(html, "div", "pelicula-content");
  check(cards.length && cards.length <= 100);
  for (const card of cards) {
    const header = one(elements(card.body, "div", "pelicula-title"));
    const raw = part(header.body, "h2");
    let title = babelTitle(raw);
    const actions = one(elements(card.body, "div", "pelicula-actions"));
    const urls = elements(actions.body, "a").map((a) => attr(a.tag, "href"));
    check(urls.length === 2 && key(title));
    const page = /^https:\/\/cinesbabel\.com\/([a-z0-9-]{1,180})\/$/.exec(urls[0]);
    const booking =
      /^https:\/\/www\.reservaentradas\.com\/sesiones\/valencia\/cinesbabel\/([a-z0-9-]{1,200})\/[1-9]\d{0,11}\/$/.exec(
        urls[1],
      );
    check(page && booking && key(page[1]) === key(booking[1]) && key(raw) === key(page[1]));
    const fields = elements(header.body, "div").map((x) => visible(x.body));
    const length = one(fields.map((x) => /^Duración: ([1-9]\d{0,2}) min\.$/.exec(x)).filter(Boolean));
    // Esta ficha de cine familiar omite el artículo del título comercial.
    if (page[1] === "cine-familiar-momonsters-pelicula-de-navidad" && length[1] === "72")
      title = "Momonsters. La película de Navidad";
    const langs = fields.filter((x) => x.startsWith("Idioma: ")),
      subs = fields.filter((x) => x.startsWith("Subtítulos: "));
    check(langs.length <= 1 && subs.length <= 1);
    const lang = langs[0]?.slice(8) ?? "";
    const version = key(lang) === "castellano doblada" ? "Doblada" : "";
    const languageNote = lang && subs.length ? lang + " · Subtítulos en " + subs[0].slice(12) : "";
    check(languageNote.length <= 120);
    const notice = visible(elements(card.body, "div", "pelicula-aviso")[0]?.body);
    const warning = key(notice);
    const soldOut = warning.includes("entradas agotadas") || warning.includes("aforo completo");
    const soldDates = new Set(
      [...notice.matchAll(/\b(\d{1,2})\/(\d{1,2})\b/g)].map(
        ([, d, m]) => m.padStart(2, "0") + "-" + d.padStart(2, "0"),
      ),
    );
    if (/\b(?:cancelad|suspendid)[ao]s?\b/.test(warning)) continue;
    const table = one(elements(card.body, "table", "tabla-sesiones"));
    const dates = elements(table.body, "tr");
    check(dates.length && dates.length <= 100);
    for (const group of dates) {
      const cells = elements(group.body, "td");
      check(cells.length >= 2);
      const label = /^([a-z]{3}) (\d{1,2}) ([a-z]{3})$/.exec(key(visible(cells[0].body)));
      check(label);
      const date = days.get(Number(label[2]) + " " + label[3]);
      check(date && weekday(date).slice(0, 3) === label[1]);
      for (const cell of cells.slice(1)) {
        const hour = visible(cell.body);
        if (!hour) continue;
        const link = one(elements(cell.body, "a"));
        check(attr(link.tag, "href") === urls[1] && visible(link.body) === hour);
        add("babel-valencia", page[1], title, date, hour, version, {
          minutes: Number(length[1]),
          soldOut: soldOut && (!soldDates.size || soldDates.has(date.slice(5))),
          languageNote,
        });
      }
    }
  }
}

function mergeBabel(rows, local, notices, date) {
  const slot = (x) => key(x.title) + " " + x.hour;
  const slots = new Map(local.map((x) => [slot(x), x]));
  for (const row of rows) {
    if (row.id !== BABEL || (row.date && row.date !== date) || !row.minutes) continue;
    const ref = slots.get(slot(row));
    if (ref && row.minutes !== ref.minutes) {
      notices.push("Las duraciones difieren entre fuentes. Se usa la indicada por Cines Babel.");
      break;
    }
  }
  mergeSchedule(
    rows,
    local.map(({ soldOut, languageNote, ...row }) => row),
    notices,
    BABEL,
  );
  for (const [i, row] of rows.entries()) {
    if (row.id !== BABEL || (row.date && row.date !== date) || row.source !== sites.get(BABEL)[4]) continue;
    const ref = slots.get(slot(row));
    if (!ref) continue;
    // Etiquetas de idioma y subtítulos sin atribuir una versión original no indicada.
    const item = { ...row };
    if (!item.version && ref.languageNote) item.version = ref.languageNote;
    if (ref.soldOut) {
      delete item.ticket;
      const note =
        "Cines Babel avisa de entradas agotadas para " + ref.title + ". Comprueba la disponibilidad.";
      if (!notices.includes(note)) notices.push(note);
    }
    rows[i] = item;
  }
}

function siteURL(id, q) {
  return sites.get(id)[4] + (id === GOLEM ? q.date.replaceAll("-", "") : "");
}

export async function parseDaily(id, raw, q) {
  const html = raw.replace(/<!--[\s\S]*?-->|<(script|style|template|noscript)\b[^>]*>[\s\S]*?<\/\1>/gi, " ");
  const rows = new Map(),
    films = new Map();
  const checked = new Date().toISOString(),
    source = siteURL(id, q);
  function add(name, code, title, date, hour, version, info = {}) {
    check(key(title) && title.length <= 512 && q.cal.local(date, hour) !== null);
    const identity = name + ":" + code;
    rows.set(JSON.stringify([date, hour, identity, version]), {
      id,
      identity,
      title,
      date,
      hour,
      version,
      source,
      checked,
      minutes: 0,
      year: 0,
      ...info,
    });
    check(rows.size <= 500);
  }
  if (id === CRISTAL) cristal(html, q, add, cristalMetadata(raw));
  else ({ [GOLEM]: golem, [NUMAX]: numax, [BABEL]: babel, [TENERIFE]: tenerife })[id](html, q, add);
  check(rows.size);
  const result = [];
  for (const { identity, ...row } of rows.values()) {
    if (!films.has(identity)) {
      const code = await digest(identity);
      films.set(identity, 8000000000000000 + parseInt(code.slice(0, 12), 16));
    }
    result.push({ ...row, film: films.get(identity) });
  }
  return result;
}

function applies(cinemas, id) {
  const candidates = cinemas.filter((c) => c.id === id);
  if (candidates.length !== 1) return false;
  const [name, city, address, postcode] = sites.get(id);
  const [site] = candidates;
  if (
    id === TENERIFE &&
    (site.recinto_id !== "cc-" + id || (site.zona ?? "Atlantic/Canary") !== "Atlantic/Canary")
  )
    return false;
  return (
    (site.recinto_id === undefined || site.recinto_id === "cc-" + id) &&
    site.codigo_postal === postcode &&
    key(site.nombre) === key(name) &&
    key(site.localidad_nombre) === key(city) &&
    key(site.direccion) === key(address)
  );
}

export async function diarias(rows, cinemas, q, cached, notices) {
  let confirmed = false;
  for (const [id, [name]] of sites) {
    if (!applies(cinemas, id) || (id === TENERIFE && q.cal.zone !== "Atlantic/Canary")) continue;
    const url = siteURL(id, q);
    const reference = id === GOLEM ? q.date : q.cal.today;
    try {
      const prefix = id === CRISTAL ? "diarias-v3-" : "diarias-";
      const schedule = await cached(prefix + id + "-" + reference, 1800, async () =>
        parseDaily(id, await page(url), q),
      );
      const current = schedule.filter((x) => x.date === q.date);
      if (!current.length) {
        notices.push("Sin horarios confirmados de " + name + " para el " + q.date + ". " + url);
        continue;
      }
      for (const row of current) {
        if (!row.checkLanguage) continue;
        const notice =
          "Confirma el idioma de " +
          row.title +
          " en " +
          name +
          ". La ficha indica gallego y el botón " +
          row.checkLanguage +
          ".";
        if (!notices.includes(notice)) notices.push(notice);
      }
      if (id === BABEL) mergeBabel(rows, current, notices, q.date);
      else if (id === TENERIFE) mergeTenerife(rows, current, notices, q);
      else
        mergeSchedule(
          rows,
          current.map(({ checkLanguage, ...row }) => row),
          notices,
          id,
        );
      if (rows.some((x) => x.id === id && (!x.date || x.date === q.date) && x.source !== url))
        notices.push("Hay pases del proveedor sin confirmar en la web de " + name + ". " + url);
      confirmed = true;
    } catch {
      notices.push("No se pudo contrastar la cartelera de " + name + ". " + url);
    }
  }
  return confirmed;
}
