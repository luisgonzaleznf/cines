// Carteleras diarias de las sedes verificadas de Renoir y Cine Albéniz.
import { key } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";
import { durationFor, mergeSchedule } from "./programacion.mjs";

const renoir = "https://www.cinesrenoir.com";
const albeniz = "https://cinealbeniz.com/cartelera/";
const days = "domingo lunes martes miercoles jueves viernes sabado".split(" ");
const months =
  "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");
// Nombre, municipio, CP, dirección del directorio y dirección visible del cine.
const venues = new Map([
  [16988767, ["Cines Princesa", "Madrid", "28008", "Princesa 3", "Princesa 3-5", "cines-princesa"]],
  [
    16988768,
    [
      "Renoir Plaza de España",
      "Madrid",
      "28008",
      "Martín de los Heros 12",
      "Martín de los Heros 12",
      "renoir-plaza-de-espana",
    ],
  ],
  [16988769, ["Renoir Retiro", "Madrid", "28009", "Narváez 42", "Narváez 42", "renoir-retiro"]],
  [
    16750119,
    [
      "Renoir Floridablanca",
      "Barcelona",
      "08011",
      "Floridablanca 135",
      "Floridablanca 135",
      "renoir-floridablanca",
    ],
  ],
  [17097798, ["Albéniz Multicines", "Málaga", "29015", "Calle de la Alcazabilla 4", "Alcazabilla 4", ""]],
]);

function verified(cinemas, id) {
  const matches = cinemas.filter((c) => c.id === id);
  const [name, city, code, street] = venues.get(id);
  const c = matches[0];
  return (
    matches.length === 1 &&
    key(c.nombre) === key(name) &&
    key(c.localidad_nombre) === key(city) &&
    c.codigo_postal === code &&
    key(c.direccion) === key(street)
  );
}
function url(id, date) {
  const slug = venues.get(id)[5];
  return slug ? renoir + "/cine/" + slug + "/cartelera/?fecha=" + date : albeniz + "?fecha_sesion=" + date;
}
function one(values) {
  check(values.length === 1);
  return values[0];
}
const attributes = new Map();
function attr(tag, name) {
  if (!attributes.has(name))
    attributes.set(name, new RegExp("(?:^|\\s)" + name + "=[\"']([^\"']*)[\"']", "i"));
  return attributes.get(name).exec(tag)?.[1] ?? "";
}
function has(tag, word) {
  return attr(tag, "class").split(/\s+/).includes(word);
}
// Las etiquetas son constantes del adaptador. No se recompila el mismo
// patrón para cada hora del cine. El cursor se reinicia al usarlo.
const tags = new Map();
function blocks(html, tag) {
  if (!tags.has(tag)) tags.set(tag, new RegExp("<" + tag + "\\b([^>]*)>([\\s\\S]*?)</" + tag + ">", "gi"));
  const regex = tags.get(tag);
  regex.lastIndex = 0;
  const result = [];
  for (let match; (match = regex.exec(html)); ) result.push({ attrs: match[1], body: match[2] });
  return result;
}
// Las fichas contienen div anidados. No buscar pases después del cierre de cada ficha.
function divs(html, ...classes) {
  const out = [];
  let depth = 0,
    start = 0;
  const pattern = /<\/?div\b[^>]*>/gi;
  for (let match; (match = pattern.exec(html)); ) {
    if (match[0][1] === "/") {
      if (depth && !--depth) out.push(html.slice(start, match.index));
    } else if (depth) depth++;
    else if (match[0].includes(classes[0]) && classes.every((name) => has(match[0], name))) {
      depth = 1;
      start = match.index + match[0].length;
    }
  }
  check(!depth);
  return out;
}
// Buscar hasta la última etiqueta pertinente, aunque aparezca después de
// la cartelera. Así se siguen rechazando títulos o selectores duplicados.
function metadataPrefix(html, pattern) {
  let end = 0;
  while (pattern.exec(html)) end = pattern.lastIndex;
  return html.slice(0, end);
}
function* renoirRows(html, id, q, label, title) {
  const [name, city, , , , slug] = venues.get(id);
  const headings = [
    key("Cartelera para " + label + " " + q.date.slice(0, 4) + " de " + name + " | Web oficial"),
  ];
  if (q.date === q.cal.today) headings.push(key("Cartelera para hoy de " + name + " | Web oficial"));
  check(headings.includes(title));
  const section = one(blocks(html, "section").filter((x) => has(x.attrs, "shop_list_area"))).body;
  const heading = metadataPrefix(section, /<\/(?:h5|select)>/gi);
  check(key(visible(one(blocks(heading, "h5")).body)) === key("Pases de " + name + " para el " + label));
  const selector = one(blocks(heading, "select").filter((x) => attr(x.attrs, "id") === "elige-dia"));
  const selected = one(
    blocks(selector.body, "option").filter((x) => key(visible(x.body)).includes("seleccionado")),
  );
  check(
    attr(selected.attrs, "value") === url(id, q.date).slice(renoir.length) &&
      key(visible(selected.body)) === label + " seleccionado",
  );
  const path = slug.replace("plaza-de-espana", "plaza-espana");
  const base = "https://www.pillalas.com/pase/" + key(city) + "/" + path + "/";
  const cards = divs(section, "my-account-content", "d-lg-block");
  check(cards.length && cards.length <= 100);
  for (const card of cards) {
    const info = one(divs(card, "col-4"));
    const link = one(blocks(info, "a").filter((x) => attr(x.attrs, "href").startsWith("/pelicula/")));
    const movie = /^\/pelicula\/([a-z0-9-]{1,180})\/$/.exec(attr(link.attrs, "href"));
    const name = visible(link.body);
    const lengths = [],
      versions = [];
    for (const detail of blocks(info, "small")) {
      const text = visible(detail.body);
      const duration = /^Duración ([1-9]\d{0,2}) minutos$/.exec(text);
      if (duration) lengths.push(duration);
      else {
        const label = key(text);
        if (label.startsWith("version "))
          versions.push(label === "version original subtitulada a castellano" ? "VOSE" : text);
      }
    }
    const length = one(lengths),
      version = one(versions);
    check(movie && key(name) && name.length <= 512 && version.length <= 120);
    const slots = divs(card, "pase-cartelera");
    check(slots.length);
    for (const slot of slots) {
      const room = /^sala (0?[1-9]\d?)$/.exec(key(visible(blocks(slot, "span")[0]?.body)));
      const button = one(blocks(slot, "a").filter((x) => has(x.attrs, "btn")));
      const hour = visible(button.body);
      // Se verifica el destino que figura en el HTML, sin visitarlo ni devolverlo.
      const prefix = base + movie[1] + "/";
      const href = attr(button.attrs, "href");
      check(room && href.startsWith(prefix) && /^[1-9]\d{0,14}\/$/.test(href.slice(prefix.length)));
      const cycle = has(button.attrs, "btn-evento") && /^(.+) \[([^\[\]]{1,100})\]$/.exec(name);
      yield {
        identity: "renoir:" + movie[1],
        title: cycle ? cycle[1] : name,
        cycle: cycle ? cycle[2] : "",
        version,
        minutes: Number(length[1]),
        hour,
        room: String(Number(room[1])),
      };
    }
  }
}
function* albenizRows(html, q, label, title) {
  check(title === "cine albeniz cartelera");
  const trigger = one(blocks(html, "span").filter((x) => attr(x.attrs, "id") === "cinema-trigger-text"));
  check(key(visible(trigger.body)) === label);
  const selected = one(
    blocks(html, "li").filter((x) => has(x.attrs, "cinema-option-item") && key(visible(x.body)) === label),
  );
  const value = attr(selected.attrs, "data-value");
  check(value === q.date || (value === "today" && q.date === q.cal.today));
  const cards = divs(html, "e-loop-item");
  check(cards.length && cards.length <= 100);
  for (const card of cards) {
    const headings = blocks(card, "h2").map((x) => visible(x.body));
    check([6, 7].includes(headings.length) && key(headings[0]) && /^[12]\d{3}$/.test(headings[2]));
    const title = headings[0],
      year = Number(headings[2]);
    const version = headings.at(-1).replace(/^\|/, "").trim();
    check(
      title.length <= 512 &&
        year >= 1800 &&
        year <= Number(q.date.slice(0, 4)) + 1 &&
        version &&
        version.length <= 120,
    );
    const links = blocks(card, "a")
      .map((x) => attr(x.attrs, "href"))
      .filter((u) => u.startsWith("https://cinealbeniz.com/pelicula/"));
    const timing = links.length === 1 ? durationFor(links[0], title, "director", [headings[1]], year) : {};
    const sessions = blocks(card, "p").filter((x) => has(x.attrs, "loop-sesion-hoy-sala"));
    check(sessions.length);
    for (const block of sessions) {
      const line = /^Sesi(?:ón|ones)( hoy)? (.+?) \| Sala ([1-9]\d?)$/.exec(visible(block.body));
      check(line && (!line[1] || q.date === q.cal.today));
      const times = line[2].replace(/ \(Presentación[^()]{0,300}\)$/, "");
      for (const part of times.split("/")) {
        check(part.trim().endsWith(" h"));
        const hour = part.trim().slice(0, -2).replace(".", ":");
        yield {
          identity: "albeniz:" + key(title) + ":" + year,
          title,
          version,
          hour,
          year,
          room: line[3],
          minutes: 0,
          ...timing,
        };
      }
    }
  }
}
export async function parseAutor(html, id, q, films = new Map()) {
  const [, city, code, , street, slug] = venues.get(id);
  html = html.replace(/<!--[\s\S]*?-->|<(script|style|noscript|template)\b[^>]*>[\s\S]*?<\/\1>/gi, "");
  const source = url(id, q.date);
  const head = metadataPrefix(html, /<link\b[^>]*>|<\/title>/gi);
  const links = [...head.matchAll(/<link\b[^>]*>/gi)]
    .map((m) => m[0])
    .filter((tag) => attr(tag, "rel") === "canonical");
  check(attr(one(links), "href") === source.split("?")[0]);
  const address = key(street + " " + code + " " + city);
  const localAddress =
    slug && /<h6>\s*Dirección\s*<\/h6>\s*<p>\s*(<b>[^<]{1,140}<\/b>[^<]{1,100})<br\b/i.exec(html);
  check(
    (localAddress && key(visible(localAddress[1])) === address) ||
      (" " + key(visible(html)) + " ").includes(" " + address + " "),
  );
  const title = key(visible(one(blocks(head, "title")).body));
  const when = new Date(q.date);
  const label =
    days[when.getUTCDay()] + " " + when.getUTCDate() + (slug ? " " : " de ") + months[when.getUTCMonth()];
  const items = slug ? renoirRows(html, id, q, label, title) : albenizRows(html, q, label, title);
  const checked = new Date().toISOString();
  const rows = [];
  for (const { identity, ...row } of items) {
    check(rows.length < 500 && q.cal.local(q.date, row.hour) !== null);
    if (!films.has(identity)) {
      const hash = await digest(identity);
      films.set(identity, 8000000000000000 + parseInt(hash.slice(0, 12), 16));
    }
    rows.push({ ...row, id, film: films.get(identity), date: q.date, source, checked });
  }
  check(rows.length);
  return rows;
}

// Un título con o sin subtítulo comercial no basta para atribuir un enlace de venta.
function preferOfficial(rows, web, id, name, notices) {
  const groups = (list) => {
    const result = new Map();
    for (const x of list) {
      if (x.id !== id) continue;
      const slot = (x.date || web[0].date) + " " + x.hour + " " + key(x.title.split(":")[0]);
      if (!result.has(slot)) result.set(slot, []);
      result.get(slot).push(x);
    }
    return result;
  };
  const existing = groups(rows),
    removed = new Set();
  for (const [slot, refs] of groups(web)) {
    const old = existing.get(slot);
    if (old?.length !== 1 || refs.length !== 1) continue;
    const left = old[0],
      right = refs[0];
    if (left.title.includes(":") === right.title.includes(":")) continue;
    const version = key(left.version).replace("v o s e", "vose");
    if (!version || version !== key(right.version)) continue;
    if (["room", "year"].some((k) => left[k] && right[k] && left[k] !== right[k])) continue;
    removed.add(left);
  }
  if (removed.size) {
    rows.splice(0, rows.length, ...rows.filter((x) => !removed.has(x)));
    notices.push(
      "Hay diferencias de subtítulo en " +
        name +
        ". Se conservan esos pases del cine sin atribuirles entradas.",
    );
  }
}

export async function autor(rows, cinemas, q, cached, notices) {
  let confirmed = false;
  // Las sedes de una cadena comparten identificadores de película.
  // El mapa solo vive durante esta consulta.
  const films = new Map();
  for (const [id, [name, , , , , slug]] of venues) {
    if (!verified(cinemas, id)) continue;
    const source = url(id, q.date);
    let web;
    try {
      web = await cached("autor-" + id + "-" + q.date, 900, async () =>
        parseAutor(await page(source), id, q, films),
      );
    } catch {
      notices.push("No se pudo comprobar la cartelera de " + name + " para el " + q.date + ". " + source);
      continue;
    }
    confirmed = true;
    if (slug) preferOfficial(rows, web, id, name, notices);
    for (const x of web) {
      if (x.cycle && (!q.pelicula || key(x.title).includes(key(q.pelicula)))) {
        const note = name + " anuncia " + x.title + " en el ciclo " + x.cycle + ".";
        if (!notices.includes(note)) notices.push(note);
      }
    }
    mergeSchedule(rows, web, notices, id);
  }
  return confirmed;
}
