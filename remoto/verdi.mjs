// Solo contrastes con ficha inequívoca. Nunca se trasladan enlaces de venta de otra sesión.
import { mergeSchedule } from "./programacion.mjs";
import { key } from "./consulta.mjs";
import { check, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";
import { filmURL, parseFilm, readSchedule } from "./infantes.mjs";

const lookups = [
  { film: 9935, title: "La bola negra", year: 2026, url: "https://madrid.cines-verdi.com/la-bola-negra" },
  {
    film: 11128,
    title: "Dune: Parte Tres",
    year: 2026,
    url: "https://madrid.cines-verdi.com/dune-parte-tres",
  },
];
const months = "ene feb mar abr may jun jul ago sep oct nov dic".split(" ");
const weekdays = "domingo lunes martes miercoles jueves viernes sabado".split(" ");

export function parseVerdi(html, profile) {
  check(
    html.includes('property="og:site_name" content="Cinemes Verdi Madrid"') &&
      html.includes('property="og:url" content="' + profile.url + '"') &&
      html.includes("<dt>Año</dt><dd>" + profile.year + "</dd>") &&
      key(visible(html.match(/<h1>([^<]+)<\/h1>/)?.[1])) === key(profile.title),
  );
  const minutes = Number(html.match(/<dt>Duración<\/dt><dd>([1-9]\d{0,2}) min\.<\/dd>/)?.[1]);
  check(minutes > 0);
  const blocks = [...html.matchAll(/<section class="performances-vert"[^>]*>([\s\S]*?)<\/section>/g)];
  check(blocks.length === 1);
  const days = blocks[0][1].split("<div><time><span>");
  check(days.shift().trim() === "" && days.length > 0);
  const rows = [];
  for (const block of days) {
    const head =
      /^([^<]+)<\/span><strong>(\d\d?) ([^<]+)<\/strong><small>(\d{4})<\/small><\/time><\/div><div>/.exec(
        block,
      );
    check(head);
    const month = months.indexOf(key(head[3])) + 1;
    const date = [head[4], String(month).padStart(2, "0"), head[2].padStart(2, "0")].join("-");
    const dt = new Date(date);
    check(month > 0 && dt.toISOString().slice(0, 10) === date && key(head[1]) === weekdays[dt.getUTCDay()]);
    const anchors = [
      ...block.matchAll(
        /<a href="https:\/\/verdimadrid\.admit-one\.eu\/seats\/\d+\/"[^>]+x-show="!isPast\(&#039;(\d{14})&#039;\)"[^>]*><time>((?:[01]\d|2[0-3]):[0-5]\d)<\/time><small>([^<]+)<\/small><\/a>/g,
      ),
    ];
    check(anchors.length > 0 && anchors.length === block.split("<a ").length - 1);
    for (const [, stamp, hour, label] of anchors) {
      check(stamp === date.replaceAll("-", "") + hour.replace(":", "") + "00");
      const tag = key(label);
      check(["v o sub castellano", "v o sub ingles"].includes(tag));
      rows.push({
        date,
        hour,
        minutes,
        version: tag === "v o sub castellano" ? "V.O.S.E." : "V.O. SUB. INGLÉS",
      });
    }
  }
  return { rows, checked: new Date().toISOString() };
}

const site = {
  id: 16988770,
  root: "https://madrid.cines-verdi.com",
  index: "https://madrid.cines-verdi.com/cartelera",
  name: "cinemes verdi madrid",
  postal: "28015",
  towns: ["madrid"],
  street: "c bravo murillo 28",
  namespace: "verdi-madrid",
  slots: /^https:\/\/verdimadrid\.admit-one\.eu\/seats\/[0-9]{1,14}\/$/,
  groupSize: 6,
  budget: 32,
  timeout: 28000,
  parseIndex: parseVerdiIndex,
  missingOnly: true,
  label(lang) {
    if (lang === "sin dialogos") return ["Sin diálogos", [""]];
    if (lang === "v o sub castellano") return ["V.O.S.E.", ["castellano"]];
    if (lang === "v o sub ingles") return ["V.O. SUB. INGLÉS", ["", "ingles"]];
    check(lang === "castellano");
    return ["Castellano", [""]];
  },
};

export function parseVerdiCard(html, item) {
  return parseFilm(html, item, undefined, site);
}

export function parseVerdiIndex(html) {
  check(key(visible(/<title>([^<]+)<\/title>/.exec(html)?.[1])) === "cartelera cinemes verdi madrid");
  const collection = /<ul class="collection">([\s\S]*?)<\/ul>/.exec(html)?.[1];
  check(collection);
  const items = new Map();
  for (const [, article] of collection.matchAll(/<article\b[^>]*>([\s\S]*?)<\/article>/g)) {
    const link = /<a href="\/?([^"]+)" class="group">[\s\S]*?<figcaption>\s*<h2>([^<]+)<\/h2>/.exec(article);
    check(link);
    const slug = link[1],
      title = visible(link[2]);
    filmURL(slug, site);
    check(key(title) && title.length <= 512);
    // El índice solo acredita el primer corto. La ficha debe confirmar los dos títulos.
    const item =
      title === "El chico" && slug === "el-chico-los-naufragos-del-destino"
        ? { slug, title: "El chico + Los náufragos del destino", feature: title, featureSlug: "el-chico" }
        : { slug, title };
    const identity = key(item.title);
    items.set(identity, items.has(identity) ? null : item);
  }
  check(items.size && items.size <= 100);
  return [...items.values()].filter(Boolean);
}

export async function verdi(rows, cinemas, q, cached, notices) {
  const local = cinemas.filter((c) => c.id === site.id);
  if (local.length !== 1 || q.estrenos || q.name === "get_releases") return false;
  const venue = local[0];
  if (
    venue.codigo_postal !== "28015" ||
    key(venue.nombre) !== "cines verdi madrid" ||
    key(venue.direccion) !== "bravo murillo 28" ||
    key(venue.localidad_nombre) !== "madrid"
  )
    return false;
  let applied = false;
  await Promise.all(
    lookups.map(async (profile) => {
      const candidates = rows.filter(
        (r) =>
          r.id === 16988770 &&
          r.film === profile.film &&
          key(r.title) === key(profile.title) &&
          (!r.year || r.year === profile.year),
      );
      if (candidates.length !== 1) return;
      const original = candidates[0];
      const index = rows.indexOf(original);
      try {
        const data = await cached("verdi-" + profile.film, 900, async () =>
          parseVerdi(await page(profile.url), profile),
        );
        const match = data.rows.filter((s) => s.date === q.date);
        check(match.length === 1);
        const item = { ...original, ...match[0], source: profile.url, checked: data.checked };
        if (item.hour !== original.hour || key(item.version) !== key(original.version)) {
          delete item.ticket;
          delete item.room;
        }
        if (item.hour !== original.hour)
          notices.push(
            "Para " + item.title + " en Verdi Madrid prevalece la hora publicada por el cine. " + profile.url,
          );
        rows[index] = item;
        applied = true;
      } catch {
        rows[index] = { ...original, unverified: true };
        delete rows[index].ticket;
        notices.push(
          "Confirma el horario de " + original.title + " directamente en Verdi Madrid. " + profile.url,
        );
      }
    }),
  );
  // No descargar la cartelera completa cuando ya hay pases para Madrid.
  const target = key(q.pelicula);
  const existing = rows.filter((row) => row.id === site.id);
  if (
    target
      ? existing.some((row) => key(row.title).includes(target) || key(row.original).includes(target))
      : cinemas.length !== 1 && rows.length
  )
    return applied;
  // En una búsqueda amplia reservar margen para seis localidades y tres Renoir.
  const scope = cinemas.length === 1 ? site : { ...site, budget: 19 };
  const { web, partial } = await readSchedule(rows, q.date, cached, scope, target);
  if (partial) notices.push("Cobertura parcial de Verdi Madrid. Comprueba los pases en " + site.index);
  for (const show of web) {
    const ref = lookups.find(
      (x) => x.url === show.source && x.year === show.year && key(x.title) === key(show.title),
    );
    if (ref) show.film = ref.film;
  }
  if (web.length) mergeSchedule(rows, web, notices, site.id);
  if (web.length) notices.push("Pases publicados por Verdi Madrid. Confirma su disponibilidad con el cine.");
  return applied || web.length > 0;
}
