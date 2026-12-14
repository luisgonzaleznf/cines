// Cartelera y fichas públicas de 7 Infantes. Ninguna petición a la taquilla.
import { key, calendar } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { duration, graph, visible } from "./exhibidores.mjs";
import { mergeSchedule } from "./programacion.mjs";

const id = 16940461;
const root = "https://www.cines7infantes.com";
const index = root + "/";
const months = "ene feb mar abr may jun jul ago sep oct nov dic".split(" ");
const weekdays = "domingo lunes martes miercoles jueves viernes sabado".split(" ");
const slots = /^https:\/\/cines7infantes\.admit-one\.eu\/\?p=tickets&perfCode=[0-9]{1,14}&lang=ESP$/;
const maxFilms = 24;
const infantesSite = {
  id,
  root,
  index,
  slots,
  namespace: "infantes",
  postal: "26007",
  towns: ["la rioja", "logrono"],
  name: "cines 7infantes",
  street: "c siete infantes de lara 19",
  parseIndex,
  groupSize: 4,
  budget: 26,
  label(lang) {
    if (/^vose(?: |$)/.test(lang)) return ["VOSE", ["castellano"]];
    return [lang === "doblada" ? "Doblada" : "", [""]];
  },
};

function location(html, kind, site = infantesSite) {
  const entry = graph(html);
  const c = entry("MovieTheater");
  check(
    c["@id"] === site.root + "#cinema" &&
      key(c.name) === site.name &&
      c.address?.postalCode === site.postal &&
      site.towns.includes(key(c.address.addressLocality)) &&
      key(c.address.streetAddress) === site.street,
  );
  return entry(kind);
}

export function filmURL(slug, site = infantesSite) {
  check(typeof slug === "string" && slug.length <= 120 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug));
  return site.root + "/" + slug;
}

function validDay(value) {
  return /^\d{4}-\d\d-\d\d$/.test(value) && new Date(value).toISOString().slice(0, 10) === value;
}

export function parseIndex(html) {
  const list = location(html, "ItemList").itemListElement;
  check(
    Array.isArray(list) &&
      list.length <= 100 &&
      key(visible(/<title>([^<]+)<\/title>/.exec(html)?.[1])) === "cines 7infantes",
  );
  const grid = /<div class="main-grid-posters"[^>]*>([\s\S]*?)<\/div>/.exec(html)?.[1];
  check(grid);
  const cards = [...grid.matchAll(/<a\b([^>]*)>([\s\S]*?)<\/a>/g)];
  check(cards.length && cards.length <= 100);
  const items = new Map();
  for (const [, attrs, content] of cards) {
    check(/\bclass="movie(?: [^"]*)?"/.test(attrs));
    const show = visible(/\bx-show="([^"]*)"/.exec(attrs)?.[1]);
    const days = /^!filtering && isVisible\('([0-9,-]*)',showcase,coming_soon,vose\)$/.exec(show);
    check(days);
    if (!days[1]) continue;
    const slug = /\bhref="\/([^"]+)"/.exec(attrs)?.[1];
    const url = filmURL(slug);
    const title = visible(/<figcaption>\s*<h2>([^<]+)<\/h2>/.exec(content)?.[1]);
    check(title && title.length <= 512 && title === visible(/\btitle="([^"]+)"/.exec(attrs)?.[1]));
    const hits = list.filter((x) => x["@type"] === "ListItem" && x.item?.url === url);
    check(
      hits.length === 1 &&
        hits[0].item["@id"] === url &&
        hits[0].item["@type"] === "Movie" &&
        hits[0].item.name === title,
    );
    const dates = days[1].split(",");
    check(dates.every(validDay));
    const name = key(title);
    items.set(
      name,
      items.has(name) ? null : { title, slug, days: dates, vose: /\bdata-vose="1"/.test(attrs) },
    );
  }
  return [...items.values()].filter(Boolean);
}

function visibleShows(html, site) {
  const sections = [...html.matchAll(/<section class="performances-vert"[^>]*>([\s\S]*?)<\/section>/g)];
  check(sections.length === 1);
  const blocks = sections[0][1].split("<div><time><span>");
  check(blocks.shift().trim() === "" && blocks.length);
  const links = new Map();
  for (const block of blocks) {
    const header =
      /^([^<]+)<\/span><strong>(\d\d?) ([^<]+)<\/strong><small>(\d{4})<\/small><\/time><\/div><div>/.exec(
        block,
      );
    check(header);
    const month = months.indexOf(key(header[3])) + 1;
    const date = [header[4], String(month).padStart(2, "0"), header[2].padStart(2, "0")].join("-");
    check(month > 0 && validDay(date) && key(header[1]) === weekdays[new Date(date).getUTCDay()]);
    for (const [, attrs, content] of block.matchAll(/<a\b([^>]*)>([\s\S]*?)<\/a>/g)) {
      const url = visible(/\bhref="([^"]+)"/.exec(attrs)?.[1]);
      const stamp = visible(/\bx-show="([^"]+)"/.exec(attrs)?.[1]);
      const hour = /<time>((?:[01]\d|2[0-3]):[0-5]\d)<\/time>/.exec(content)?.[1];
      check(
        hour &&
          site.slots.test(url) &&
          !links.has(url) &&
          stamp === "!isPast('" + date.replaceAll("-", "") + hour.replace(":", "") + "00')",
      );
      const lang = key(visible(/<small>([^<]*)<\/small>/.exec(content)?.[1]));
      const [version, subtitles] = site.label(lang);
      links.set(url, { date, hour, version, subtitles, active: !key(visible(content)).includes("agotadas") });
    }
  }
  return links;
}

export async function parseFilm(html, item, cal = calendar("26", Date.now()), site = infantesSite) {
  const data = location(html, "Movie", site);
  const source = filmURL(item.slug, site);
  const title = item.title;
  const double = site.namespace === "verdi-madrid" && !!item.feature;
  const canonical = double ? filmURL(item.featureSlug, site) : source;
  const year = Number(/<dt>Año<\/dt><dd>([12]\d{3})<\/dd>/.exec(html)?.[1]);
  const minutes = duration(data.duration);
  const original = visible(/<dt>Título original<\/dt><dd>([^<]*)<\/dd>/.exec(html)?.[1]);
  check(
    data["@id"] === canonical &&
      data.url === canonical &&
      key(data.name) === key(double ? item.feature : title) &&
      key(visible(/<h1>([^<]+)<\/h1>/.exec(html)?.[1])) === key(title) &&
      html.includes('property="og:url" content="' + canonical + '"') &&
      year &&
      minutes > 0 &&
      html.includes("<dt>Duración</dt><dd>" + minutes + " min.</dd>") &&
      validDay(data.datePublished) &&
      Array.isArray(data.event),
  );
  const links = visibleShows(html, site);
  const events = new Map();
  for (const event of data.event) {
    const ticket = event.offers?.url;
    check(
      event["@type"] === "ScreeningEvent" &&
        event.location?.["@id"] === site.root + "#cinema" &&
        event.workPresented?.["@id"] === canonical &&
        links.has(ticket),
    );
    const { date, hour, version, subtitles, active } = links.get(ticket);
    links.delete(ticket);
    const ms = cal.local(date, hour);
    check(
      ms !== null && cal.stamp(ms) === event.startDate && subtitles.includes(key(event.subtitleLanguage)),
    );
    if (active && event.offers.availability === "https://schema.org/InStock")
      events.set(date + hour + version, { date, hour, version });
  }
  check(!links.size);
  const code = await digest(site.namespace + ":" + item.slug);
  const film = 8000000000000000 + parseInt(code.slice(0, 12), 16);
  return {
    id: site.id,
    film,
    title,
    // Los datos de la primera obra no se aplican al programa completo.
    original: double ? "" : original,
    year: double ? 0 : year,
    minutes: double ? 0 : minutes,
    release: double ? "" : data.datePublished,
    source,
    checked: new Date().toISOString(),
    events: [...events.values()],
  };
}

// Separar las lecturas de origen por un segundo, también entre peticiones del mismo isolate.
// Las fichas ya guardadas no esperan. page() dispone de siete segundos de plazo máximo.
const byOrigin = new Map();
async function read(url, deadline, limit) {
  const now = Date.now();
  const turn = Math.max(now, limit.nextRead);
  check(now >= limit.pausedUntil && turn + 7000 <= deadline);
  limit.nextRead = turn + 1000;
  if (turn > now) await new Promise((resolve) => setTimeout(resolve, turn - now));
  check(Date.now() >= limit.pausedUntil && Date.now() + 7000 <= deadline);
  try {
    return await page(url);
  } catch (error) {
    if (error.retryAfter) limit.pausedUntil = Date.now() + error.retryAfter * 1000;
    throw error;
  }
}

export async function infantes(rows, cinemas, q, cached, notices) {
  const matches = cinemas.filter((c) => c.id === id);
  const venue = matches[0];
  if (
    matches.length !== 1 ||
    venue.codigo_postal !== "26007" ||
    key(venue.nombre) !== "cines 7 infantes" ||
    key(venue.direccion) !== "calle siete infantes de lara 19" ||
    key(venue.localidad_nombre) !== "logrono" ||
    q.estrenos ||
    q.name === "get_releases"
  )
    return false;
  const { web, partial } = await readSchedule(rows, q.date, cached, infantesSite);
  if (partial) notices.push("Cobertura parcial de Cines 7 Infantes. Comprueba los pases en " + index);
  if (!web.length) return false;
  mergeSchedule(rows, web, notices, id);
  notices.push(
    "Pases contrastados con las fichas de Cines 7 Infantes. Confirma la disponibilidad con el cine.",
  );
  return true;
}

// Las dos carteleras comparten el formato de ficha, pero cada sede verifica su identidad,
// URLs de taquilla, idioma y zona antes de dar por válido un pase.
export async function readSchedule(rows, day, cached, site, target = "") {
  const { id, namespace, index } = site;
  const local = rows.filter((r) => r.id === id);
  if (!byOrigin.has(site.root)) byOrigin.set(site.root, { nextRead: 0, pausedUntil: 0 });
  const limit = byOrigin.get(site.root);
  const deadline = Date.now() + (site.timeout ?? 25000);
  const web = [];
  let partial = false;
  // Para cada fallo de caché, reservar lectura, escritura y peticiones a la web.
  // Se dejan libres las demás operaciones del directorio y las localidades.
  let budget = site.budget;
  try {
    budget--;
    const films = await cached(namespace + "-portada", 1800, async () => {
      budget -= 2;
      return site.parseIndex(await read(index, deadline, limit));
    });
    const known = new Set(local.map((r) => key(r.title)));
    const priority = (x) => (known.has(key(x.title)) ? 2 : 0) + (x.vose ? 0 : 1);
    // El orden y las claves de cada grupo dependen solo de la cartelera publicada.
    // Los filtros del usuario se aplican después, sin enviarlos al origen.
    const all = films.filter(
      (x) => (!target || key(x.title).includes(target)) && (!site.missingOnly || !known.has(key(x.title))),
    );
    if (site === infantesSite) all.sort((a, b) => (a.slug < b.slug ? -1 : a.slug > b.slug ? 1 : 0));
    const packs = [];
    for (let i = 0; i < all.length; i += site.groupSize) {
      const pack = all.slice(i, i + site.groupSize).filter((x) => !x.days || x.days.includes(day));
      if (pack.length) packs.push(pack);
    }
    const rank = (pack) => Math.min(...pack.map(priority));
    packs.sort((a, b) => rank(a) - rank(b));
    let count = 0;
    for (const pack of packs) {
      count += pack.length;
      if (count > maxFilms || Date.now() >= deadline || budget < pack.length + 2) {
        partial = true;
        break;
      }
      const label = await digest(pack.map((item) => item.slug).join(","));
      let docs = [];
      let stop = false;
      try {
        budget--;
        docs = await cached(namespace + "-grupo-" + label, 1800, async () => {
          budget -= pack.length + 1;
          cached.extra?.(pack.length - 1);
          const cal = calendar("26", Date.now());
          for (const item of [...pack].sort((a, b) => priority(a) - priority(b))) {
            const html = await read(filmURL(item.slug, site), deadline, limit);
            try {
              docs.push(await parseFilm(html, item, cal, site));
            } catch {
              // No perder las otras películas si una ficha no se puede validar.
            }
          }
          check(docs.length === pack.length);
          return docs;
        });
      } catch (error) {
        partial = true;
        stop = !!error.retryAfter || Date.now() < limit.pausedUntil || Date.now() + 7000 > deadline;
      }
      for (const info of docs) {
        const { events, ...base } = info;
        check(
          base.id === id &&
            pack.some((item) => item.title === base.title && base.source === filmURL(item.slug, site)),
        );
        const refs = local.filter((x) => key(x.title) === key(base.title));
        if (
          refs.length &&
          Number.isSafeInteger(refs[0].film) &&
          refs[0].film > 0 &&
          refs.every((r) => r.film === refs[0].film && (!r.year || r.year === base.year))
        )
          base.film = refs[0].film;
        for (const { date, hour, version } of events) if (date === day) web.push({ ...base, hour, version });
      }
      if (stop) break;
    }
  } catch {
    partial = true;
  }
  return { web, partial };
}
