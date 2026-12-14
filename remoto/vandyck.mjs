// Las dos fichas del centro solo se agrupan ante un pase único confirmado.
import { key } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { duration, graph, visible } from "./exhibidores.mjs";

const ROOT = "https://salamanca.cinesvandyck.com";
const primary = 17103630,
  second = 17103631;
const refs = [
  { cine_id: primary, cine: "Van Dyck" },
  { cine_id: second, cine: "Van Dyck 7_10" },
];
const pair = (group) => group.some((x) => x.id === primary) && group.some((x) => x.id === second);
const words = (s) =>
  key(s)
    .replace(/^v o s e$/, "vose")
    .replace(/^doblado$/, "doblada");
const suffix = /^(.+)\s+\(([^()]+)\)$/;

const slugPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const ticketPattern = /^https:\/\/vandyck\.admit-one\.eu\/\?p=tickets&perfCode=[1-9]\d{0,13}$/;
const days = "domingo lunes martes miercoles jueves viernes sabado".split(" ");
const months = "ene feb mar abr may jun jul ago sep oct nov dic".split(" ");

export function parseIndex(html, releases = new Map()) {
  check(key(visible(/<title>([^<]+)<\/title>/.exec(html)?.[1])) === "cartelera cines van dyck salamanca");
  const area = /<ul class="collection">([\s\S]*?)<\/ul>/.exec(html)?.[1];
  check(area);
  const links = new Map();
  for (const article of area.matchAll(/<article\b[^>]*>([\s\S]*?)<\/article>/g)) {
    const link = /<a\b([^>]*\bclass="group"[^>]*)>[\s\S]*?<figcaption>\s*<h2>([^<]+)<\/h2>/.exec(article[1]);
    const slug = /\bhref="\/([a-z0-9-]{1,120})"/.exec(link?.[1])?.[1];
    check(slug && slugPattern.test(slug));
    const title = key(visible(link[2]));
    check(title && title.length <= 512);
    links.set(title, links.has(title) ? null : slug);
    const release = /<time class="hidden">(\d\d)\/(\d\d)\/(\d{4})<\/time>/.exec(article[1]);
    if (release) releases.set(slug, release[3] + "-" + release[2] + "-" + release[1]);
  }
  check(links.size && links.size <= 100);
  return links;
}

function visibleShows(html) {
  const section = /<section class="performances-vert"[^>]*>([\s\S]*?)<\/section>/.exec(html)?.[1];
  check(section);
  const found = new Map();
  let label = "";
  for (const match of section.matchAll(
    /<div\b[^>]*>\s*<time>([\s\S]*?)<\/time>\s*<\/div>|<(a|span)\b([^>]*\bisPast\([^>]*)>([\s\S]*?)<\/\2>/g,
  )) {
    if (match[1]) {
      label = key(visible(match[1])).replace(/\b0(\d)\b/, "$1");
      continue;
    }
    const [, , tag, attrs, body] = match;
    const token = /\bisPast\((?:&#039;|')(\d{4})(\d\d)(\d\d)(\d{4})00(?:&#039;|')\)/.exec(attrs);
    const hour = visible(/<time>([^<]+)<\/time>/.exec(body)?.[1]);
    check(token && token[4] === hour.replace(":", "") && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(hour));
    const date = token[1] + "-" + token[2] + "-" + token[3],
      when = new Date(date);
    if (label)
      check(
        label ===
          days[when.getUTCDay()] +
            " " +
            when.getUTCDate() +
            " " +
            months[when.getUTCMonth()] +
            " " +
            token[1],
      );
    const lang = key(visible(/<small>([^<]*)<\/small>/.exec(body)?.[1]));
    const version =
      lang.split(" ")[0] === "vose"
        ? "VOSE"
        : lang === "doblada"
          ? "Doblada"
          : lang === "castellano"
            ? "Castellano"
            : "";
    const active = !key(visible(body)).includes("agotadas") && !attrs.includes("sold-out");
    const href = visible(/\bhref="([^"]+)"/.exec(attrs)?.[1]);
    check((tag === "a" || !active) && (!href || ticketPattern.test(href)));
    const slot = date + " " + hour;
    const list = found.get(slot) ?? [];
    list.push({ version, active, href });
    found.set(slot, list);
  }
  return found;
}

function schedule(html, slug, name, cal) {
  check(slug && slug.length <= 120 && slugPattern.test(slug));
  const url = ROOT + "/" + slug;
  const entry = graph(html);
  const cinema = entry("MovieTheater");
  const film = entry("Movie");
  const title = visible(/<h1>([^<]+)<\/h1>/.exec(html)?.[1]);
  const address = cinema.address;
  check(
    cinema["@id"] === ROOT + "#cinema" &&
      key(address?.addressLocality) === "salamanca" &&
      (cinema.name === undefined || key(cinema.name) === "cines van dyck salamanca") &&
      (address.postalCode === undefined || address.postalCode === "37005") &&
      (address.streetAddress === undefined || key(address.streetAddress).endsWith("torres villarroel 40")) &&
      film["@id"] === url &&
      film.url === url &&
      key(film.name) === name &&
      key(title) === name &&
      title.length <= 512 &&
      /^\d{4}-\d\d-\d\d$/.test(film.datePublished) &&
      new Date(film.datePublished).toISOString().slice(0, 10) === film.datePublished &&
      duration(film.duration) &&
      Array.isArray(film.event) &&
      film.event.length <= 500,
  );
  const originalText = visible(/<dt>Título original<\/dt><dd>([^<]*)<\/dd>/.exec(html)?.[1]);
  const length = /<dt>Duración<\/dt><dd>([^<]*)<\/dd>/.exec(html)?.[1];
  check(
    originalText.length <= 512 &&
      (length === undefined || visible(length) === duration(film.duration) + " min."),
  );
  const year = visible(/<dt>Año<\/dt><dd>([^<]*)<\/dd>/.exec(html)?.[1]);
  check(!year || /^[12]\d{3}$/.test(year));
  const found = visibleShows(html),
    schedule = {},
    seen = new Set();
  for (const e of film.event) {
    check(
      e["@type"] === "ScreeningEvent" &&
        e.location?.["@id"] === cinema["@id"] &&
        e.workPresented?.["@id"] === url &&
        typeof e.startDate === "string",
    );
    const date = e.startDate.slice(0, 10),
      hour = e.startDate.slice(11, 16),
      ms = cal.local(date, hour);
    const entries = found.get(date + " " + hour);
    check(ms !== null && Date.parse(e.startDate) === ms && entries?.length);
    // El identificador de venta se contrasta en memoria y nunca sale de la ficha.
    const ticket = e.offers?.url || "";
    if (ticket) {
      check(ticketPattern.test(ticket) && !seen.has(ticket));
      seen.add(ticket);
    }
    let candidates = entries.filter((x) => x.href === ticket);
    if (ticket && !candidates.length) candidates = entries.filter((x) => !x.active && !x.href);
    const sub = key(e.subtitleLanguage);
    if (candidates.length > 1) {
      const match =
        sub === "castellano" ? "VOSE" : !sub && key(e.inLanguage) === "castellano" ? "Doblada" : "";
      candidates = candidates.filter((x) => match && x.version === match);
    }
    check(candidates.length === 1);
    const [{ version, active }] = candidates;
    entries.splice(entries.indexOf(candidates[0]), 1);
    if (version === "VOSE") check(sub === "castellano");
    if (version === "Doblada" || version === "Castellano")
      check(!sub && key(e.inLanguage ?? "Castellano") === "castellano");
    if (active && e.offers?.availability === "https://schema.org/InStock") {
      const events = (schedule[date] ??= {});
      const versions = (events[hour] ??= []);
      check(!versions.includes(version));
      versions.push(version);
    }
  }
  for (const rows of found.values()) check(!rows.length);
  return {
    name,
    title,
    url,
    original: key(originalText),
    originalText,
    year: Number(film.datePublished.slice(0, 4)),
    release: film.datePublished,
    productionYear: Number(year),
    minutes: duration(film.duration),
    schedule,
  };
}

export function parseFilm(html, slug, name, q) {
  const { schedule: dates, ...film } = schedule(html, slug, name, q.cal);
  return { ...film, events: dates[q.date] ?? {} };
}

function groups(rows, index) {
  const grouped = new Map();
  for (const row of rows) {
    const full = key(row.title),
      short = key(suffix.exec(row.title)?.[1]);
    const title = !index.has(full) && index.has(short) ? short : full;
    const group = grouped.get(title) ?? [];
    group.push(row);
    grouped.set(title, group);
  }
  return grouped;
}

function sameTitle(rows, film) {
  return rows.every((x) => {
    if (
      !x.film ||
      x.film !== rows[0].film ||
      x.year !== film.year ||
      (x.release && Number(x.release.slice(0, 4)) !== film.year)
    )
      return false;
    if (key(x.title) === film.name) return true;
    const match = suffix.exec(x.title);
    return match && key(match[1]) === film.name && film.original && key(match[2]) === film.original;
  });
}

export function reconcile(rows, checked) {
  const index = new Map(checked.map((f) => [f.name, f]));
  const result = [];
  const known = groups(rows, index);
  for (const [name, group] of known) {
    const info = index.get(name);
    const confirmed = info && sameTitle(group, info);
    const events = new Map(),
      versions = new Map();
    if (confirmed) {
      for (const [hour, group] of Object.entries(info.events)) {
        const options = Array.isArray(group) ? group : [group];
        versions.set(hour, options);
        for (const version of options) events.set(hour + "|" + words(version), { hour, version });
      }
    }
    const times = new Map();
    for (const row of group) {
      const options = versions.get(row.hour) || [];
      if (options.length > 1 && !words(row.version)) continue;
      const slot = row.hour + "|" + words(options.length > 1 ? row.version : options[0]);
      if (!times.has(slot)) times.set(slot, []);
      times.get(slot).push(row);
    }
    for (const [slot, matches] of times) {
      const both = pair(matches),
        version = events.get(slot)?.version;
      const unique =
        matches.length === 1 ||
        (both &&
          matches.length === 2 &&
          new Set(matches.filter((r) => r.ticket).map((r) => r.ticket)).size <= 1 &&
          new Set(matches.map((r) => r.room || "")).size === 1);
      const compatible =
        version !== undefined && matches.every((x) => !x.version || words(x.version) === words(version));
      events.delete(slot);
      if (unique && compatible) {
        const base = matches.find((x) => x.ticket) ?? matches.find((x) => x.id === primary) ?? matches[0];
        result.push({
          ...base,
          minutes: info.minutes,
          durationConflict: !!base.minutes && base.minutes !== info.minutes,
          version,
          source: info.url,
          checked: info.checked,
          refs: both ? refs : undefined,
        });
      } else {
        for (const x of matches) result.push({ ...x, unverified: true, duplicate: both });
      }
    }
    for (const { hour, version } of events.values()) {
      const { film, title, original, year } = group[0];
      result.push({
        id: primary,
        film,
        title,
        original,
        year,
        hour,
        version,
        minutes: info.minutes,
        source: info.url,
        checked: info.checked,
      });
    }
  }
  for (const info of checked) {
    if (known.has(info.name) || !info.film) continue;
    for (const [hour, versions] of Object.entries(info.events)) {
      for (const version of versions)
        result.push({
          id: primary,
          film: info.film,
          title: info.title,
          original: info.originalText,
          year: info.productionYear,
          release: info.release,
          hour,
          version,
          minutes: info.minutes,
          source: info.url,
          checked: info.checked,
        });
    }
  }
  return result;
}

// En frío, el índice y cuatro grupos (6 + 6 + 6 + 1) consumen 30 de las
// 48 operaciones compartidas. Se mantiene la pausa de un segundo entre lecturas.
const maxDetails = 19;
const packSize = 6;

// La caché guarda exclusivamente la portada o fichas públicas completas.
// Ni el filtro del usuario ni las filas del proveedor forman parte de los datos.
export async function vanDyck(rows, area, q, cached, notices = []) {
  if (
    q.estrenos ||
    q.name === "get_releases" ||
    !refs.every((ref) => {
      const matches = area.filter((c) => c.id === ref.cine_id);
      const c = matches[0];
      return (
        matches.length === 1 &&
        key(c.nombre) === key(ref.cine) &&
        key(c.localidad_nombre) === "salamanca" &&
        (!c.codigo_postal || c.codigo_postal === "37005")
      );
    })
  )
    return rows;
  const wanted = key(q.pelicula);
  const matches = (title) => key(title).includes(wanted);
  const central = (x) =>
    (x.id === primary || x.id === second) &&
    (!x.date || x.date === q.date) &&
    (!wanted || matches(x.title) || matches(x.original));
  const local = rows.filter(central),
    verified = [];
  const deadline = Date.now() + 28500;
  let next = 0,
    count = 0,
    partial = false;
  async function read(url, extra = false) {
    if (next > Date.now()) await new Promise((resolve) => setTimeout(resolve, next - Date.now()));
    if (Date.now() + 7000 > deadline) {
      const error = new Error("Tiempo de consulta agotado.");
      error.quota = true;
      throw error;
    }
    next = Date.now() + 1000;
    if (extra) cached.extra?.();
    return page(url);
  }
  try {
    const entries = await cached("vandyck-indice-v3", 1800, async () => {
      const releases = new Map();
      const index = parseIndex(await read(ROOT + "/cartelera"), releases);
      return [...index].map(([name, slug]) => [name, slug, releases.get(slug) ?? ""]);
    });
    const index = new Map(entries);
    const known = groups(local, index);
    // Conservar primero la comprobación de los pases conocidos. El resto del
    // presupuesto se dedica a películas que faltan en ambas fichas.
    const priority = (name) => (name === wanted ? 0 : !known.has(name) ? 3 : pair(known.get(name)) ? 1 : 2);
    // La fecha de estreno solo ordena las fichas que faltan. Un preestreno
    // sigue siendo válido si la ficha confirma la fecha y hora del pase.
    const upcoming = (name, release) => (!known.has(name) && release > q.date ? release : "");
    const work = entries
      .filter(([name, slug]) => {
        const batch = known.get(name);
        return (
          slug &&
          (!batch || new Set(batch.map((x) => x.film)).size === 1) &&
          (!wanted || matches(name) || batch)
        );
      })
      .sort(
        ([a, x, r], [b, y, s]) =>
          priority(a) - priority(b) || upcoming(a, r).localeCompare(upcoming(b, s)) || x.localeCompare(y),
      );
    for (let i = 0; i < work.length; ) {
      if (count >= maxDetails || Date.now() > deadline || cached.remaining?.() === 0) {
        partial = true;
        break;
      }
      // Mantener los mismos grupos al repetir una consulta truncada. Así se
      // reutiliza también la ficha que cierra cada tanda de 19 descargas.
      const size = Math.min(packSize, maxDetails - (i % maxDetails));
      const pack = work.slice(i, i + size);
      i += pack.length;
      const label = await digest(
        pack
          .map(([, slug]) => slug)
          .sort()
          .join(","),
      );
      let docs = [],
        stop = false;
      try {
        // Si cambia el marcado de una ficha, compartir las válidas pero
        // volver a intentar pronto. Una respuesta parcial no dura media hora.
        const lifetime = (items) => (items.length === pack.length ? 1800 : 30);
        docs = await cached("vandyck-fichas-v3-" + label, lifetime, async () => {
          for (const [position, [name, slug]] of pack.entries()) {
            // La primera lectura ya está reservada por la caché. Si la cuota
            // se agotó, no esperar otro segundo por una lectura imposible.
            if (count >= maxDetails || (position > 0 && cached.remaining?.() === 0)) {
              const error = new Error("Límite de fichas de Van Dyck por consulta.");
              error.quota = true;
              throw error;
            }
            count++;
            const html = await read(ROOT + "/" + slug, position > 0);
            try {
              const data = schedule(html, slug, name, q.cal);
              const hash = await digest("vandyck:" + slug);
              docs.push({
                ...data,
                checked: new Date().toISOString(),
                film: 8000000000000000 + parseInt(hash.slice(0, 12), 16),
              });
            } catch {
              // No usar la ficha incompleta para agrupar pases ni rellenar huecos.
            }
          }
          check(docs.length);
          return docs;
        });
      } catch (error) {
        // Un límite sale de la función de carga, para no cachear la respuesta incompleta.
        partial = true;
        stop = !!(error.quota || error.retryAfter);
      }
      partial ||= docs.length !== pack.length;
      for (const { schedule: dates, ...film } of docs) {
        if (!pack.some(([name, slug]) => name === film.name && film.url === ROOT + "/" + slug)) {
          partial = true;
          continue;
        }
        verified.push({ ...film, events: dates[q.date] ?? {} });
      }
      if (stop) break;
    }
  } catch {
    partial = true;
  }
  if (partial)
    notices.push("Contraste parcial de Van Dyck Salamanca. Comprueba los pases en " + ROOT + "/cartelera.");
  return rows.filter((x) => !central(x)).concat(reconcile(local, verified));
}
