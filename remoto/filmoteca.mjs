// La Filmoteca de Zaragoza incluye encuentros y ciclos junto a sus proyecciones.
import { isoDay, key } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";

const root = "https://filmotecazaragoza.com/";
const home = root + "programacion/";
const place = "palacio de los morlanes plaza san carlos 4 50001 zaragoza";
const days = "domingo lunes martes miercoles jueves viernes sabado".split(" ");
const months =
  "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");
// Ayuntamiento de Zaragoza, eventos 317269 y 317270, actualización de 19/11/2026.
// Los horarios, versiones y duraciones se leen únicamente en la Filmoteca.
const titles = new Map([
  ["24297|scrooged|scrooged|richard donner|1988", "Los fantasmas atacan al jefe"],
  ["24305|edward-scissorhands|edward scissorhands|tim burton|1990", "Eduardo Manostijeras"],
]);

function one(values) {
  check(values.length === 1);
  return values[0];
}
function attr(tag, name) {
  const m = new RegExp("\\s" + name + "\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)')", "i").exec(tag);
  return visible(m?.[1] ?? m?.[2]);
}
function has(tag, word) {
  return attr(tag, "class").split(" ").includes(word);
}
function elements(html, tag, cls) {
  const result = [];
  for (const m of html.matchAll(new RegExp("(<" + tag + "\\b[^>]*>)([\\s\\S]*?)</" + tag + ">", "gi"))) {
    if (!cls || has(m[1], cls)) result.push({ tag: m[1], body: m[2], end: m.index + m[0].length });
  }
  return result;
}
function document(html, url) {
  html = html.replace(/<!--[\s\S]*?-->|<(script|style|svg|noscript|template)\b[^>]*>[\s\S]*?<\/\1>/gi, "");
  const canonical = one(
    [...html.matchAll(/<link\b[^>]*>/gi)].filter((m) => attr(m[0], "rel") === "canonical"),
  );
  check(attr(canonical[0], "href") === url);
  check(elements(html, "span", "elementor-icon-list-text").some((x) => key(visible(x.body)) === place));
  return html;
}
function slot(label, q) {
  const parts = label.split("|");
  check(parts.length === 2);
  const m = /^([a-z]+) (\d{1,2}) ([a-z]+) (\d{4})$/.exec(key(parts[0]));
  const time = /^((?:[01]\d|2[0-3]):[0-5]\d)\s*h$/.exec(parts[1].trim());
  check(m && months.includes(m[3]) && time);
  const day = new Date(Date.UTC(Number(m[4]), months.indexOf(m[3]), Number(m[2])));
  const date = isoDay(day);
  check(
    day.getUTCDate() === Number(m[2]) &&
      day.getUTCFullYear() === Number(m[4]) &&
      days[day.getUTCDay()] === m[1] &&
      q.cal.local(date, time[1]) !== null,
  );
  return { date, hour: time[1] };
}
function filmURL(slug) {
  check(slug.length <= 160 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug) && slug !== "programacion");
  return root + slug + "/";
}

export function parseFilmoteca(html, q) {
  html = document(html, home);
  check(
    key(visible(one(elements(html, "title")).body)) === "toda la programacion de la filmoteca de zaragoza",
  );
  const cards = elements(html, "article", "elementor-post").filter(
    (x) => has(x.tag, "category-film-actual") && has(x.tag, "status-publish"),
  );
  check(cards.length && cards.length <= 150);
  const result = new Map();
  for (const card of cards) {
    if (has(card.tag, "category-film-pasado") || has(card.tag, "category-ciclo-actual")) continue;
    const image = one(elements(card.body, "a", "elementor-post__thumbnail__link"));
    const poster = one([...image.body.matchAll(/<img\b[^>]*>/gi)])[0];
    if (has(card.tag, "category-navidades-de-cine") && key(attr(poster, "alt")) === "navidades de cine")
      continue;
    const post = one(
      attr(card.tag, "class")
        .split(" ")
        .filter((s) => /^post-[1-9]\d{0,9}$/.test(s)),
    ).slice(5);
    const heading = one(elements(card.body, "h2", "elementor-post__title"));
    const link = one(elements(heading.body, "a"));
    const title = visible(link.body),
      href = attr(link.tag, "href"),
      slug = href.slice(root.length, -1);
    check(key(title) && title.length <= 512 && attr(image.tag, "href") === href && href === filmURL(slug));
    const excerpt = one(
      [...card.body.matchAll(/(<div\b[^>]*>)\s*<p\b[^>]*>([\s\S]*?)<\/p>\s*<\/div>/gi)].filter((m) =>
        has(m[1], "elementor-post__excerpt"),
      ),
    );
    const { date, hour } = slot(visible(excerpt[2]), q);
    if (date < q.cal.today || date > q.cal.plus(13)) continue;
    const token = [post, date, hour].join("|");
    if (result.has(token)) {
      check(result.get(token).slug === slug);
      result.get(token).titles.push(title);
    } else result.set(token, { post, slug, titles: [title], date, hour });
  }
  return [...result.values()];
}

export async function parseFilmotecaDetails(html, item, q) {
  const url = filmURL(item.slug);
  html = document(html, url);
  const body = one([...html.matchAll(/<body\b[^>]*>/gi)])[0];
  check(
    one(
      attr(body, "class")
        .split(" ")
        .filter((s) => s.startsWith("postid-")),
    ) ===
      "postid-" + item.post,
  );
  const title = visible(one(elements(html, "h1", "elementor-heading-title")).body);
  check(key(title) && title.length <= 512 && key(title) === key(visible(one(elements(html, "title")).body)));
  // El bloque final «Films del ciclo» enlaza otras fichas con horarios diferentes.
  const fields = [...html.matchAll(/(<div\b[^>]*>)\s*([^<>]+?)\s*<\/div>/gi)]
    .filter((m) => has(m[1], "elementor-widget-container"))
    .map((m) => visible(m[2]));
  const i = fields.findIndex((s) => key(s) === "proximas sesiones");
  check(i >= 0 && fields.filter((s) => key(s) === "proximas sesiones").length === 1 && fields[i + 1]);
  const meta = one(
    [...html.matchAll(/<meta\b[^>]*>/gi)].filter((m) => attr(m[0], "property") === "og:description"),
  );
  for (const label of [fields[i + 1], attr(meta[0], "content")]) {
    const { date, hour } = slot(label, q);
    check(date === item.date && hour === item.hour);
  }
  const headings = elements(html, "h2", "elementor-heading-title");
  if (headings.length !== 1) return null;
  const director = /^(.{1,160}),\s*([12]\d{3})$/.exec(visible(headings[0].body));
  if (
    !director ||
    !key(director[1]) ||
    Number(director[2]) < 1800 ||
    Number(director[2]) > Number(item.date.slice(0, 4)) + 1
  )
    return null;
  const description = visible(elements(html.slice(headings[0].end), "p")[0]?.body);
  const duration = /^[^0-9]{1,256}\s([1-9]\d{0,3}) min\.?$/i.exec(description);
  if (!duration || Number(duration[1]) > 1440) return null;
  const year = Number(director[2]);
  const printed = titles.get([item.post, item.slug, key(title), key(director[1]), year].join("|")) ?? title;
  check(item.titles.every((t) => [key(title), key(printed)].includes(key(t))));
  const code = await digest("filmoteca-zaragoza:" + item.post);
  return {
    title: printed,
    original: printed === title ? "" : title,
    year,
    film: 8000000000000000 + parseInt(code.slice(0, 12), 16),
    minutes: Number(duration[1]),
    version: /\(VOSE\)/i.test(description) ? "VOSE" : "",
    date: item.date,
    hour: item.hour,
    film_page: url,
    duration_source: url,
    source: home,
    checked: new Date().toISOString(),
  };
}

export async function filmoteca(site, q, cached, notices) {
  check(
    site.id === 2000000002 &&
      site.recinto_id === "es-zaragoza-filmoteca" &&
      site.adaptador === "filmoteca" &&
      key(site.nombre) === "filmoteca de zaragoza" &&
      site.url_cartelera === home,
  );
  const index = await cached("filmoteca-indice-" + q.cal.today, 900, async () =>
    parseFilmoteca(await page(home), q),
  );
  const selected = index.filter((r) => r.date === q.date);
  check(selected.length <= 6);
  const rows = [];
  for (const item of selected) {
    const tag = [
      "filmoteca",
      item.post,
      item.date,
      item.hour,
      item.slug,
      await digest(JSON.stringify(item.titles)),
    ].join("-");
    const row = await cached(tag, 900, async () =>
      parseFilmotecaDetails(await page(filmURL(item.slug)), item, q),
    );
    if (row) rows.push({ ...row, id: site.id });
  }
  if (!rows.length)
    notices.push("Sin proyecciones confirmadas en la Filmoteca de Zaragoza el " + q.date + ". " + home);
  else
    notices.push(
      "Filmoteca de Zaragoza. Solo proyecciones confirmadas en la programación y la ficha. " +
        "Títulos en castellano contrastados con el Ayuntamiento de Zaragoza (19/11/2026).",
    );
  return rows;
}
