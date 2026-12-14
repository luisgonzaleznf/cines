// Las dos fichas del centro solo se agrupan ante un pase único confirmado.
import { key } from "./consulta.mjs";
import { check, page } from "./fuentes.mjs";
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

export function parseIndex(html) {
  check(key(visible(/<title>([^<]+)<\/title>/.exec(html)?.[1])) === "cartelera cines van dyck salamanca");
  const area = /<ul class="collection">([\s\S]*?)<\/ul>/.exec(html)?.[1];
  check(area);
  const links = new Map();
  for (const article of area.matchAll(/<article\b[^>]*>([\s\S]*?)<\/article>/g)) {
    const link = /<a href="\/([a-z0-9-]{1,120})" class="group">[\s\S]*?<figcaption>\s*<h2>([^<]+)<\/h2>/.exec(
      article[1],
    );
    check(link);
    const title = key(visible(link[2]));
    check(title);
    links.set(title, links.has(title) ? null : link[1]);
  }
  check(links.size && links.size <= 100);
  return links;
}

export function parseFilm(html, slug, name, q) {
  const url = ROOT + "/" + slug;
  const entry = graph(html);
  const cinema = entry("MovieTheater");
  const film = entry("Movie");
  check(
    cinema["@id"] === ROOT + "#cinema" &&
      key(cinema.address?.addressLocality) === "salamanca" &&
      film["@id"] === url &&
      film.url === url &&
      key(film.name) === name &&
      key(visible(/<h1>([^<]+)<\/h1>/.exec(html)?.[1])) === name &&
      /^\d{4}-\d\d-\d\d$/.test(film.datePublished) &&
      duration(film.duration) &&
      Array.isArray(film.event),
  );
  const original = key(visible(/<dt>Título original<\/dt><dd>([^<]*)<\/dd>/.exec(html)?.[1]));
  const section = /<section class="performances-vert"[^>]*>([\s\S]*?)<\/section>/.exec(html)?.[1];
  check(section);
  const prefix = q.date.replaceAll("-", "");
  const found = new Map(),
    events = {};
  for (const match of section.matchAll(
    /<a\b[^>]*\bisPast\((?:&#039;|')(\d{14})(?:&#039;|')\)[^>]*>([\s\S]*?)<\/a>/g,
  )) {
    if (!match[1].startsWith(prefix)) continue;
    const hour = visible(/<time>([^<]*)<\/time>/.exec(match[2])?.[1]);
    const lang = key(visible(/<small>([^<]*)<\/small>/.exec(match[2])?.[1]));
    check(match[1] === prefix + hour.replace(":", "") + "00");
    const version = lang.startsWith("vose") ? "VOSE" : lang === "doblada" ? "Doblada" : "";
    const list = found.get(hour) ?? [];
    list.push({ version, active: !key(visible(match[2])).includes("agotadas") });
    found.set(hour, list);
  }
  const counts = new Map();
  for (const e of film.event) {
    check(
      e["@type"] === "ScreeningEvent" &&
        e.location?.["@id"] === cinema["@id"] &&
        e.workPresented?.["@id"] === url &&
        typeof e.startDate === "string",
    );
    if (!e.startDate.startsWith(q.date + "T")) continue;
    const hour = e.startDate.slice(11, 16),
      ms = q.cal.local(q.date, hour);
    check(ms !== null && Date.parse(e.startDate) === ms && found.has(hour));
    counts.set(hour, (counts.get(hour) ?? 0) + 1);
    let entries = found.get(hour);
    if (entries.length > 1) {
      // La web y JSON-LD pueden ordenar de forma distinta las versiones simultáneas.
      const sub = key(e.subtitleLanguage);
      const label =
        sub === "castellano" ? "VOSE" : !sub && key(e.inLanguage) === "castellano" ? "Doblada" : "";
      entries = entries.filter((entry) => label && entry.version === label);
      if (entries.length !== 1) continue;
    }
    const { version, active } = entries[0];
    check(version !== "VOSE" || key(e.subtitleLanguage) === "castellano");
    if (active && e.offers?.availability === "https://schema.org/InStock") {
      const versions = events[hour] ?? [];
      check(!versions.includes(version));
      versions.push(version);
      events[hour] = versions;
    }
  }
  for (const [hour, group] of found) check(counts.get(hour) === group.length);
  return {
    name,
    url,
    original,
    year: Number(film.datePublished.slice(0, 4)),
    minutes: duration(film.duration),
    events,
  };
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
  for (const [name, group] of groups(rows, index)) {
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
      });
    }
  }
  return result;
}

export async function vanDyck(rows, area, q, cached) {
  if (
    !refs.every((ref) =>
      area.some(
        (c) =>
          c.id === ref.cine_id &&
          key(c.nombre) === key(ref.cine) &&
          key(c.localidad_nombre) === "salamanca" &&
          (!c.codigo_postal || c.codigo_postal === "37005"),
      ),
    )
  )
    return rows;
  const central = (x) => x.id === primary || x.id === second;
  const target = rows.filter(central);
  if (!target.length) return rows;
  let verified = [];
  try {
    verified = await cached("vandyck-por-version-" + q.date, 1800, async () => {
      const limit = Date.now() + 21500;
      let next = Date.now() + 1000;
      const index = parseIndex(await page(ROOT + "/cartelera"));
      const work = [...groups(target, index)].sort((a, b) => Number(pair(b[1])) - Number(pair(a[1])));
      const films = [];
      let count = 0;
      for (const [name, sessions] of work) {
        const slug = index.get(name);
        if (!slug || new Set(sessions.map((x) => x.film)).size !== 1) continue;
        if (++count > 18 || Date.now() > limit) break;
        if (next > Date.now()) await new Promise((resolve) => setTimeout(resolve, next - Date.now()));
        next = Date.now() + 1000;
        let html;
        try {
          html = await page(ROOT + "/" + slug);
        } catch (err) {
          if (err.retryAfter) throw err;
          break;
        }
        try {
          films.push(parseFilm(html, slug, name, q));
        } catch {
          /* Una ficha incompleta nunca autoriza la agrupación. */
        }
      }
      return films;
    });
  } catch {
    /* Sin contraste, se mantienen todos los pases y se advierte. */
  }
  return rows.filter((x) => !central(x)).concat(reconcile(target, verified));
}
