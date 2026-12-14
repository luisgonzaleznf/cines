// Solo se leen los pases visibles de la cartelera pública. No se abre la taquilla.
import { isObject, key } from "./consulta.mjs";
import { visible } from "./exhibidores.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { durationFor, mergeSchedule } from "./programacion.mjs";

const sites = new Map([[706, ["Córdoba", "Avenida Arcángel S/N", "14010", "cordoba.cinesaxion.com", "175"]]]);
const code = /^[1-9]\d{0,11}$/;
const time = /^((?:[01]\d|2[0-3]):[0-5]\d)h(?: \((VOSE|VO|3D)\))?$/;
const one = (items) => {
  check(items.length === 1);
  return items[0];
};
function attr(tag, name) {
  const match = new RegExp("\\s" + name + "\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)')", "i").exec(tag);
  return visible(match?.[1] ?? match?.[2]);
}
const has = (node, cls) => node.classes.includes(cls);
const part = (node, cls) => one(node.children.filter((item) => has(item, cls)));

// Conservar el padre y el orden de los div. No evaluar scripts ni confundir el
// resumen de una película con la lista de pases de una fecha.
function blocks(raw) {
  const html = raw.replace(/<!--[\s\S]*?-->|<(style|template|noscript)\b[^>]*>[\s\S]*?<\/\1\s*>/gi, " ");
  const stack = [],
    divs = [],
    titles = [],
    inputs = [];
  const tags =
    /<script\b[^>]*>([\s\S]*?)<\/script\s*>|<title\b[^>]*>[\s\S]*?<\/title\s*>|<input\b[^>]*>|<\/?div\b[^>]*>/gi;
  for (const match of html.matchAll(tags)) {
    const tag = match[0],
      parent = stack.at(-1);
    if (match[1] !== undefined) {
      const data = /^\s*addToJSON\('s',\s*(\{[\s\S]*\})\)\s*;?\s*$/.exec(match[1]);
      if (parent && data) parent.scripts.push(data[1]);
    } else if (/^<title\b/i.test(tag)) titles.push(visible(tag));
    else if (/^<input\b/i.test(tag)) inputs.push(tag);
    else if (tag.startsWith("</")) {
      check(parent);
      parent.body = html.slice(parent.start, match.index);
      stack.pop();
    } else {
      check(stack.length < 64);
      const node = {
        tag,
        start: match.index + tag.length,
        classes: attr(tag, "class").split(" "),
        children: [],
        scripts: [],
      };
      parent?.children.push(node);
      stack.push(node);
      divs.push(node);
    }
  }
  check(!stack.length);
  const input = (id) => attr(one(inputs.filter((tag) => attr(tag, "id") === id)), "value");
  return { title: one(titles), input, divs };
}

function sessions(node) {
  const data = JSON.parse(one(node.scripts));
  check(isObject(data) && Object.values(data).every(isObject));
  return data;
}

export async function parseAxion(id, raw, q) {
  const [city, , , host, venue] = sites.get(id);
  const source = "https://" + host + "/index?pag=cartelera";
  const { title: pageTitle, input, divs } = blocks(raw);
  check(q.cal.zone === "Europe/Madrid" && key(pageTitle) === key(city + " | Cines Axion"));
  check(input("idRecinto") === venue && input("idPag") === "cartelera");
  const cards = divs.filter(
    (item) => has(item, "cartelera") && has(item, "columna2") && !has(item, "to-delete"),
  );
  check(
    cards.length &&
      cards.length <= 100 &&
      cards.length === divs.filter((d) => has(d, "lista-sesiones")).length,
  );
  const checked = new Date().toISOString();
  const rows = [],
    seen = new Set(),
    occupied = new Set(),
    films = new Set();
  for (const card of cards) {
    const heading = part(part(card, "cartelera-titulo"), "ver-ficha");
    const title = visible(heading.body),
      movie = attr(heading.tag, "id-ficha");
    check(key(title) && title.length <= 512 && code.test(movie) && !films.has(movie));
    films.add(movie);
    const image = part(card, "cartelera-imagen").body;
    const link = attr(one([...image.matchAll(/<a\b[^>]*>/gi)])[0], "href");
    const poster = one([...image.matchAll(/<img\b[^>]*>/gi)])[0];
    check(attr(poster, "id-ficha") === movie);
    const timing = durationFor(link, title, "poster", [attr(poster, "src")]);
    const prefix = "https://" + host + "/index?pag=ficha&evento=";
    check(link.startsWith(prefix) && code.test(link.slice(prefix.length)));
    const hash = await digest("axion-" + venue + ":" + movie);
    const film = 8000000000000000 + parseInt(hash.slice(0, 12), 16);
    const parts = part(card, "lista-sesiones").children;
    const summary = sessions(card),
      days = new Set();
    check(parts.length && Object.keys(summary).length * 2 === parts.length);
    for (let i = 0; i < parts.length; i += 2) {
      const label = parts[i],
        group = parts[i + 1];
      check(has(label, "fch-format") && has(group, "sesiones-dia"));
      const value = visible(label.body),
        date = value.split("/").reverse().join("-");
      check(/^\d\d\/\d\d\/\d{4}$/.test(value) && !days.has(date));
      days.add(date);
      const data = sessions(group);
      const sample = one(Object.keys(data).filter((k) => Object.hasOwn(summary, k)));
      check(
        ["Id", "IdRecinto", "FechaSesion", "Horatxt", "NombreEvento"].every(
          (field) => summary[sample][field] === data[sample][field],
        ),
      );
      check(group.children.length === Object.keys(data).length);
      for (const button of group.children) {
        const number = attr(button.tag, "id-ses"),
          slot = time.exec(visible(button.body));
        check(has(button, "cont-ses") && code.test(number) && slot && !seen.has(number) && seen.size < 500);
        seen.add(number);
        const hour = slot[1],
          version = slot[2] || "";
        const item = data[venue + "-" + number],
          room = item?.Sala;
        check(
          item?.IdRecinto === venue &&
            item.Id === Number(number) &&
            item.Fecha === value &&
            item.FechaSesion === value &&
            item.Horatxt === hour &&
            item.Formato === (version ? "(" + version + ")" : "") &&
            item.PasePrivado === 0 &&
            typeof item.Hora === "string" &&
            item.Hora.trim() === (item.Formato + " " + hour).trim() &&
            typeof item.NombreEvento === "string" &&
            key(item.NombreEvento) === key(title) &&
            typeof room === "string" &&
            /^[1-9]\d?$/.test(room) &&
            item.IdSala === Number(room) &&
            q.cal.local(date, hour) !== null,
        );
        const place = date + "T" + hour + "/" + room;
        check(!occupied.has(place));
        occupied.add(place);
        rows.push({
          id,
          film,
          title,
          date,
          hour,
          version,
          room,
          source,
          checked,
          minutes: 0,
          year: 0,
          ...timing,
        });
      }
    }
  }
  // El carrusel puede repetir películas. Nunca aporta sesiones por sí solo.
  for (const slider of divs.filter((d) => has(d, "titulo-slider"))) {
    for (const link of slider.children.filter((d) => has(d, "ver-ficha")))
      check(films.has(attr(link.tag, "id-ficha")));
  }
  check(rows.length && seen.size === divs.filter((d) => has(d, "cont-ses")).length);
  check(seen.size === divs.filter((d) => attr(d.tag, "id-ses")).length);
  return rows;
}

function applies(cinemas, id) {
  const matches = cinemas.filter((c) => c.id === id);
  if (matches.length !== 1) return false;
  const [site] = matches,
    [city, address, postcode] = sites.get(id);
  return (
    (site.recinto_id === undefined || site.recinto_id === "cc-" + id) &&
    site.codigo_postal === postcode &&
    key(site.nombre) === key("Cines Axion " + city) &&
    key(site.localidad_nombre) === key(city) &&
    key(site.direccion) === key(address)
  );
}

function merge(rows, current, id, date, name, url, notices) {
  const selected = (row) => row.id === id && (!row.date || row.date === date);
  let original = rows.filter(selected);
  const old = new Set(original.map((r) => r.hour)),
    fresh = new Set(current.map((r) => r.hour));
  // Una preventa o una portada recortada no basta para retirar pases de la guía.
  // Exigir al menos tantos pares de título y hora y como máximo una hora ausente.
  const common = [...old].filter((h) => fresh.has(h)).length;
  const slot = (r) => key(r.title) + "|" + r.hour;
  const before = new Set(original.map(slot)),
    after = new Set(current.map(slot));
  const complete =
    [...before].filter((k) => after.has(k)).length >= 8 &&
    10 * common >= 9 * Math.max(old.size, fresh.size) &&
    after.size >= before.size &&
    old.size - common <= 1;
  mergeSchedule(original, current, notices, id);
  const official = original.filter((r) => r.source === url);
  if (official.length < original.length) {
    if (complete && official.length === current.length) {
      original = official;
      notices.push("Hay discrepancias con la guía. Se usa la cartelera de " + name + ". " + url);
    } else notices.push("Hay pases del proveedor sin confirmar en la web de " + name + ". " + url);
  }
  rows.splice(0, rows.length, ...rows.filter((r) => !selected(r)), ...original);
}

export async function axion(rows, cinemas, q, cached, notices) {
  let confirmed = false;
  for (const [id, [city, , , host]] of sites) {
    if (!applies(cinemas, id)) continue;
    const name = "Cines Axion " + city,
      url = "https://" + host + "/index?pag=cartelera";
    let received = false;
    try {
      const schedule = await cached("axion-" + id + "-" + q.cal.today, 1800, async () => {
        const html = await page(url);
        received = true;
        return parseAxion(id, html, q);
      });
      const current = schedule.filter((row) => row.date === q.date);
      if (!current.length) {
        notices.push("Sin horarios confirmados de " + name + " para el " + q.date + ". " + url);
        continue;
      }
      merge(rows, current, id, q.date, name, url, notices);
      confirmed = true;
    } catch {
      const reason = received
        ? "La página no permite validar todos los pases."
        : "La fuente no está disponible.";
      notices.push("No se pudo contrastar la cartelera de " + name + ". " + reason + " " + url);
    }
  }
  return confirmed;
}
