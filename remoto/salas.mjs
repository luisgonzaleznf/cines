// Solo se interpretan las secciones de taquilla identificadas en cada web.
// Un cambio de estructura deja el importe sin confirmar. Nunca se presupone que es cero.
import { data, key } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";

import { source as extraSource, parse as extraPrice, extraUrls } from "./tarifas_extra.mjs";

const renoir = "https://www.cinesrenoir.com/";
const bejar = "https://www.multicinesbejar.com/";
const verdi = "https://madrid.cines-verdi.com/precios";
const broadway = "https://cbroadway.net/broadway.html";
const venues = new Map([
  [16988767, ["Madrid", "Cines Princesa", "cines-princesa"]],
  [16988768, ["Madrid", "Renoir Plaza de España", "renoir-plaza-de-espana"]],
  [16988769, ["Madrid", "Renoir Retiro", "renoir-retiro"]],
  [16750119, ["Barcelona", "Renoir Floridablanca", "renoir-floridablanca"]],
]);
function venue(c) {
  const match = venues.get(c.id);
  return match && key(c.localidad_nombre) === key(match[0]) ? match : null;
}
function pricing(c) {
  const cinema = venue(c);
  if (cinema) return renoir + "precios/" + key(cinema[0]) + "/";
  if (c.id === 16988770 && key(c.localidad_nombre) === "madrid") return verdi;
  if (c.id === 610 && c.recinto_id === "es-valladolid-broadway") return broadway;
  if (c.id === 2000000001 && c.recinto_id === "es-bejar-multicines") return bejar + "precios";
  return extraSource(c);
}

function elements(html, tag) {
  return [...html.matchAll(new RegExp("<" + tag + "\\b[^>]*>([\\s\\S]*?)</" + tag + ">", "gi"))].map(
    (m) => m[1],
  );
}
const content = (html, tag) => elements(html, tag).map(visible);
function section(input, heading, tag) {
  const start = input.indexOf(heading);
  check(start >= 0);
  const rest = input.slice(start + heading.length);
  const i = rest.indexOf("<" + tag),
    end = rest.indexOf("</" + tag + ">");
  check(
    i >= 0 && end > i && !/<h[1-6]\b/i.test(rest.slice(0, i)) && !rest.slice(i + 1, end).includes("<" + tag),
  );
  return rest.slice(i, end);
}
function euros(s) {
  const m = /^([1-9]\d?(?:[,.]\d{2})?)\s*€$/.exec(s);
  check(m);
  return Number(m[1].replace(",", "."));
}
function renoirRates(html, wd) {
  const table = section(html, ">Precios para no socios</h5>", "table");
  const rows = elements(table, "tr").map((r) => content(r, "td"));
  check(rows.length >= 4 && rows.every((r) => r.length === 5));
  check(rows.shift().slice(1).join("|") === "NOMBRE|VALIDEZ|TAQUILLA|PILLALAS.COM");
  const labels = new Map([
    ["Laboral", "Martes y Jueves. No festivos"],
    ["Día del espectador", "Lunes y Miércoles no festivos"],
    ["Fin de semana y festivos", "Viernes, Sábado, Domingo y festivos"],
  ]);
  const prices = new Map();
  for (const [badge, name, when, box] of rows) {
    if (badge) continue;
    check(labels.get(name) === when && !prices.has(name));
    prices.set(name, euros(box));
  }
  check(prices.size === 3);
  const weekend = prices.get("Fin de semana y festivos");
  return {
    euros_no_festivo: wd <= 3 ? prices.get(wd % 2 ? "Laboral" : "Día del espectador") : weekend,
    euros_festivo: weekend,
    condiciones:
      "Taquilla Renoir para no socios. Lunes y miércoles no festivos, día del espectador. De viernes a domingo, tarifa de fin de semana. Se excluyen pases especiales y descuentos de internet.",
  };
}
function verdiRates(html, wd) {
  const rows = elements(section(html, ">Precio ordinario</h2>", "dl"), "div");
  check(
    rows.length === 4 &&
      rows.map((r) => content(r, "dt").join("")).join("|") ===
        "Lunes|Martes a viernes|Sábados, domingos y festivos|Matinales",
  );
  const values = rows.map((r) => content(r, "dd"));
  check(values[3].length === 2 && values[3][1] === "excepto los lunes");
  const [mon, work, weekend] = values.slice(0, 3).map((v) => euros(v[0]?.replace(/\s*\*$/, "")));
  return {
    euros_no_festivo: wd === 0 ? mon : wd < 5 ? work : weekend,
    euros_festivo: weekend,
    condiciones:
      "Precio ordinario Verdi. Se excluyen descuentos con carné. Las matinales tienen tarifa propia excepto los lunes. Confirma el precio al comprar.",
  };
}
function bejarRates(html, wd) {
  check(html.includes(bejar + "precios") && key(content(html, "h1")[0]) === "precios en multicines bejar");
  const block = html.split('class="page-description">')[1]?.split("</div>")[0];
  check(block);
  const lines = content(block, "p").filter((p) => p.includes("€"));
  check(lines.length === 3);
  const normal =
    /^Viernes\s*,\s*sábados\s*,\s*domingos\s*,\s*lunes\s*,\s*miércoles\s*,\s*jueves y festivos\s+(.+€)$/i.exec(
      lines[0],
    );
  const reduced = /^Precio reducido día del espectador \(martes\)\s+(.+€)$/i.exec(lines[1]);
  const extra =
    /^Sesiones 3D\s*:\s*las sesiones en 3D tendr[áa]n un incremento de (.+€) por las gafas\.?$/i.exec(
      lines[2],
    );
  check(normal && reduced && extra);
  const general = euros(normal[1]),
    tuesday = euros(reduced[1]);
  return {
    euros_no_festivo: wd === 1 ? tuesday : general,
    euros_festivo: general,
    suplemento_gafas_3d_euros: euros(extra[1]),
    condiciones:
      "Martes del espectador. Si es festivo, confirma la tarifa con el cine. El suplemento por las gafas 3D se indica aparte.",
  };
}
function broadwayRates(html, wd) {
  check(
    key(content(html, "title")[0]) === "broadway cines broadway" &&
      key(visible(html)).includes("47006 valladolid"),
  );
  const tables = elements(html, "table").filter((t) => t.includes("PRECIOS Y PROMOCIONES"));
  check(tables.length === 1 && visible(tables[0]).includes("Promociones no válidas en festivos."));
  const lines = [...tables[0].matchAll(/<div\b[^>]*>((?:(?!<div\b|<\/div>)[\s\S])*)<\/div>/gi)].map((m) =>
    visible(m[1]),
  );
  const [general, wed, glasses] = ["General", "Miércoles Locos", "Gafas 3D"].map((label) => {
    const found = lines.filter((x) => x.startsWith(label + ":"));
    check(found.length === 1);
    return euros(found[0].slice(label.length + 1).trim());
  });
  return {
    euros_no_festivo: wd === 2 ? wed : general,
    euros_festivo: general,
    suplemento_gafas_3d_euros: glasses,
    condiciones:
      "Miércoles no festivos, precio reducido. Gafas 3D aparte. No incluye bonos ni promociones de grupo.",
  };
}

export function parsePrice(url, html, date) {
  if (extraUrls.includes(url)) return extraPrice(url, html, date);
  const wd = (new Date(date).getUTCDay() + 6) % 7;
  if (url === verdi) return verdiRates(html, wd);
  if (url === bejar + "precios") return bejarRates(html, wd);
  if (url === broadway) return broadwayRates(html, wd);
  check([renoir + "precios/madrid/", renoir + "precios/barcelona/"].includes(url));
  return renoirRates(html, wd);
}
export async function prices(q, cinemas, cached, notices) {
  notices.push(
    "Tarifas orientativas de adulto no socio, por importe ascendente en día no festivo. No se comprueba el calendario de festivos. Confirma el precio de la sesión en taquilla.",
  );
  const reads = new Map();
  const result = await Promise.all(
    cinemas.map(async (c) => {
      const item = {
        cine_id: c.id,
        cine: c.nombre,
        ciudad: c.localidad_nombre,
        km: c.distancia_km,
        recinto_id: c.recinto_id,
      };
      const url = pricing(c);
      if (!url) {
        item.condiciones = "Sin dato. No hay una tarifa verificada para este cine.";
        if (c.id === 33208) item.fuente = "https://ocinerioshopping.es/precios-y-promociones";
        else if (c.url_cartelera) item.fuente = c.url_cartelera;
        return item;
      }
      item.fuente = url;
      const saved = data.datedPrices[url];
      if (saved) {
        if (q.date < saved.checked.slice(0, 10) || q.date > saved.until)
          return { ...item, condiciones: "Sin tarifa vigente verificada. Consulta la web del cine." };
        return {
          ...item,
          euros_no_festivo: saved.week[(new Date(q.date).getUTCDay() + 6) % 7],
          ...(saved.holiday != null && { euros_festivo: saved.holiday }),
          ...saved.extra,
          comprobado_en: saved.checked,
          condiciones: saved.note,
        };
      }
      if (!reads.has(url))
        reads.set(
          url,
          cached("tarifas-" + url + "-" + q.date, 3600, async () => ({
            ...parsePrice(url, await page(url), q.date),
            comprobado_en: new Date().toISOString(),
          })),
        );
      try {
        Object.assign(item, await reads.get(url));
      } catch {
        item.condiciones = "Sin dato. No se pudo consultar o validar la tarifa publicada.";
      }
      return item;
    }),
  );
  result.sort((a, b) => (a.euros_no_festivo ?? Infinity) - (b.euros_no_festivo ?? Infinity));
  return {
    fecha: q.date,
    zona: q.cal.zone,
    consultado_en: q.cal.stamp(q.now),
    moneda: "EUR",
    precios: result,
  };
}

export function parseRooms(html, name) {
  const blocks = html.split(/<h5\b[^>]*>/i).slice(1);
  check(blocks.length > 0 && blocks.length <= 60);
  const unique = new Set();
  return blocks.map((block) => {
    const [head, body] = block.split("</h5>");
    const h = /^\s*Sala ([1-9]\d{0,3})\s*<span\b[^>]*>([^<]+)<\/span>\s*$/.exec(head);
    check(h && body && h[2].trim() === name && !unique.has(h[1]));
    unique.add(h[1]);
    const tables = elements(body, "table");
    check(tables.length === 1);
    const fields = new Map();
    for (const row of elements(tables[0], "tr")) {
      const cells = content(row, "td");
      check(cells.length === 3 && !fields.has(cells[1]) && cells[2].length <= 512);
      fields.set(cells[1], cells[2]);
    }
    const capacity = fields.get("Aforo"),
      mobility = fields.get("Personas con movilidad reducida"),
      sound = fields.get("Sonido");
    check(/^[1-9]\d{0,5}$/.test(capacity) && mobility && sound);
    return { numero: Number(h[1]), aforo: Number(capacity), movilidad_reducida: mobility, sonido: sound };
  });
}
export function parseFacility(html) {
  check(
    html.includes(bejar + "contact") &&
      key(visible(html)).includes("calle obispo zarranz 5 bejar 37700 salamanca"),
  );
  const m = /\b([1-9]\d?) salas de cine sistema digital y 3d\b/.exec(key(content(html, "footer")[0]));
  check(m);
  return {
    numero_salas: Number(m[1]),
    equipamiento: ["Digital", "3D"],
    direccion: "Calle Obispo Zarranz 5",
    fuente: bejar + "contact",
  };
}
async function building(c, date) {
  const site = data.buildings.sedes[c.id];
  if (
    !site ||
    !Number.isSafeInteger(c.id) ||
    c.recinto_id !== "cc-" + c.id ||
    ![c.nombre, c.localidad_nombre, c.codigo_postal, c.direccion].every((v) => typeof v === "string") ||
    key(c.nombre) !== key(site.nombre) ||
    key(c.localidad_nombre) !== key(site.localidad) ||
    (await digest(c.codigo_postal + "|" + key(c.direccion))) !== site.huella
  )
    return {};
  const value = { fuente_salas: site.url };
  if (date >= site.comprobado_en.slice(0, 10) && date <= data.buildings.hasta) {
    value.instalaciones = {
      numero_salas: site.numero_salas,
      fuente: site.url,
      tipo_fuente: site.fuente,
      comprobado_en: site.comprobado_en,
      ...(site.aforo_total && { aforo_total: site.aforo_total }),
    };
  }
  return value;
}

export async function facilities(c, cached, notices, date) {
  const info = venue(c);
  const value = {};
  try {
    if (info) {
      const url = renoir + "cine/" + info[2] + "/salas/";
      value.fuente_salas = url;
      value.salas = await cached("salas-" + info[2], 86400, async () => parseRooms(await page(url), info[1]));
    } else if (c.id === 2000000001 && c.recinto_id === "es-bejar-multicines") {
      value.instalaciones = await cached("salas-bejar", 86400, async () => ({
        ...parseFacility(await page(bejar + "contact")),
        comprobado_en: new Date().toISOString(),
      }));
    } else {
      Object.assign(value, await building(c, date));
    }
  } catch {
    notices.push("No se pudo actualizar la información de instalaciones del cine.");
  }
  notices.push(
    value.instalaciones || value.salas
      ? "Comprueba la sala y la accesibilidad de la sesión con el cine."
      : "Instalaciones sin confirmar. Las versiones de los pases no acreditan el equipamiento de cada sala.",
  );
  return value;
}
