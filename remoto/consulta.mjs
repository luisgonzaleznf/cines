// Contrato público. Solo se aceptan municipios y filtros de cartelera.
import data from "./municipios.json" with { type: "json" };

export { data };
export class Invalid extends Error {}
export class Unavailable extends Error {}
export const key = (value) =>
  String(value ?? "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{Mn}/gu, "")
    .replace(/[^\p{L}\p{Nd}]+/gu, " ")
    .trim();
export const isObject = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
const string = (description, maxLength) => ({ type: "string", minLength: 1, maxLength, description });
const minutes = (description, maximum = 600) => ({ type: "integer", minimum: 0, maximum, description });
const hour = { type: "string", pattern: "^([01][0-9]|2[0-3]):[0-5][0-9]$" };
const place = {
  ciudad: string("Municipio de España. Si hay homónimos, añade la provincia tras una coma.", 120),
  radio: {
    type: "number",
    minimum: 0.1,
    maximum: 25,
    default: 10,
    description: "Kilómetros desde el municipio.",
  },
  cine: string("Nombre actual, parte de él o nombre anterior completo del cine.", 120),
};
const shows = {
  ...place,
  fecha: string("hoy, mañana o YYYY-MM-DD dentro de los próximos 14 días. Por defecto hoy.", 10),
  pelicula: string("Título o parte del título.", 180),
  desde: { ...hour, description: "Primera hora de inicio (inclusive)." },
  hasta: { ...hour, description: "Última hora de inicio (inclusive)." },
  formato: string("VOSE, IMAX, 4DX, Dolby, 3D o doblada. Separa con comas para exigir varios.", 64),
  ida: minutes("Minutos de ida indicados por el usuario."),
  vuelta: minutes("Minutos de vuelta indicados por el usuario."),
  antelacion: minutes("Minutos de antelación para llegar al cine.", 180),
  antes_de: string("Hora límite para volver, HH:MM o YYYY-MM-DDTHH:MM.", 16),
  margen: { ...minutes("Publicidad y tráileres en minutos.", 180), default: 15 },
  limite: { type: "integer", minimum: 1, maximum: 50, default: 10 },
  inicio: {
    type: "integer",
    minimum: 0,
    maximum: 10000,
    default: 0,
    description: "Sesiones que se saltan, para paginar.",
  },
};
export const tools = [
  ["cines_cerca", "Cines cercanos a un municipio español y enlaces disponibles del exhibidor.", place],
  [
    "buscar_sesiones",
    "Cartelera de España. Devuelve sesiones futuras, fuentes y el total antes de paginar.",
    shows,
  ],
  [
    "plan_movie",
    "Selecciona la primera sesión compatible con las horas y los trayectos que indiques.",
    shows,
  ],
].map(([name, description, properties]) => ({
  name,
  description,
  inputSchema: { type: "object", properties, required: ["ciudad"], additionalProperties: false },
  annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true },
}));

export function townFor(name) {
  let tag = key(name);
  let prefix = "";
  if (!Object.hasOwn(data.names, tag) && name.includes(",")) {
    const split = name.lastIndexOf(",");
    tag = key(name.slice(0, split));
    prefix = key(name.slice(split + 1));
    if (!prefix) throw new Invalid("Indica la provincia tras la coma.");
  }
  if (!Object.hasOwn(data.names, tag)) throw new Invalid("Indica un municipio de España reconocido.");
  const chosen = data.names[tag];
  if (chosen && !prefix) return data.towns[chosen];
  const options = (data.options[tag] ?? [chosen]).filter(
    (id) => id && (!prefix || data.provinces[id.slice(0, 2)].includes(prefix)),
  );
  if (options.length === 1) return data.towns[options[0]];
  if (options.length > 1)
    throw new Invalid(
      "Añade la provincia al municipio. Opciones disponibles " +
        options
          .slice(0, 5)
          .map((id) => data.towns[id].provincia)
          .join(", ") +
        ".",
    );
  throw new Invalid("No hay coincidencia entre el municipio y la provincia.");
}

export function distance(a, b) {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lng - a.lng) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.min(1, Math.sqrt(h)));
}

const minute = 60000;
const day = 86400000;
export const isoDay = (ms) => new Date(ms).toISOString().slice(0, 10);
const clock = /^([01]\d|2[0-3]):[0-5]\d$/;
// Solo se comparten formateadores de las dos zonas y el orden alfabético.
// Las fechas y los filtros se calculan de nuevo en cada petición.
const formats = new Map(
  ["Europe/Madrid", "Atlantic/Canary"].map((timeZone) => [
    timeZone,
    new Intl.DateTimeFormat("en", { timeZone, timeZoneName: "shortOffset" }),
  ]),
);
const alphabet = new Intl.Collator("es");
export function calendar(ine, now) {
  const island = /^(35|38)/.test(ine);
  const zone = island ? "Atlantic/Canary" : "Europe/Madrid";
  const fmt = formats.get(zone);
  const memo = new Map();
  const stamps = new Map();
  function offset(ms) {
    const h = Math.floor(ms / 3600000);
    if (!memo.has(h)) {
      const part = fmt.formatToParts(ms).find((x) => x.type === "timeZoneName").value;
      const n = Number(part.slice(3) || 0);
      if (![0, 1, 2].includes(n)) throw new Unavailable("Zona horaria no disponible.");
      memo.set(h, n);
    }
    return memo.get(h);
  }
  function stamp(ms) {
    if (stamps.has(ms)) return stamps.get(ms);
    const n = offset(ms);
    const iso = new Date(ms + n * 3600000).toISOString().slice(0, 19) + (n ? `+0${n}:00` : "Z");
    stamps.set(ms, iso);
    return iso;
  }
  function local(date, time) {
    if (!clock.test(time) || !/^\d{4}-\d\d-\d\d$/.test(date)) return null;
    const wall = Date.parse(date + "T" + time + ":00Z");
    if (!Number.isFinite(wall) || isoDay(wall) !== date) return null;
    const possible = (island ? [0, 1] : [1, 2])
      .map((h) => wall - h * 3600000)
      .filter((ms) => ms + offset(ms) * 3600000 === wall);
    return possible.length === 1 ? possible[0] : null;
  }
  const today = stamp(now).slice(0, 10);
  return { stamp, local, zone, today, plus: (n) => isoDay(Date.parse(today) + n * day) };
}

export function validate(name, args, isGet = false, now = Date.now()) {
  const tool = tools.find((t) => t.name === name);
  if (!tool || !isObject(args)) throw new Invalid("Herramienta o parámetros no válidos.");
  const props = tool.inputSchema.properties;
  const q = { radio: 10, limite: 10, inicio: 0, margen: 15, ida: 0, vuelta: 0, antelacion: 0 };
  for (let [field, value] of Object.entries(args)) {
    if (!Object.hasOwn(props, field)) throw new Invalid("Parámetro no admitido en la cartelera pública.");
    const spec = props[field];
    if (spec.type === "string") {
      if (
        typeof value !== "string" ||
        !value.trim() ||
        value.length > (spec.maxLength ?? 5) ||
        /[\x00-\x1f\x7f]/.test(value) ||
        !key(value)
      )
        throw new Invalid(`Comprueba el campo ${field}.`);
      q[field] = value.trim();
    } else {
      if (isGet && typeof value === "string" && /^\d{1,5}(\.\d{1,3})?$/.test(value)) value = Number(value);
      if (
        !Number.isFinite(value) ||
        value < spec.minimum ||
        value > spec.maximum ||
        (spec.type === "integer" && !Number.isInteger(value))
      )
        throw new Invalid(`Comprueba el campo ${field}.`);
      q[field] = value;
    }
  }
  if (!q.ciudad) throw new Invalid("Indica la ciudad.");
  const town = townFor(q.ciudad);
  if (name === "cines_cerca") return { ...q, name, town };
  const cal = calendar(town.ine, now);
  const value = key(q.fecha ?? "hoy");
  const date = value === "hoy" ? cal.today : value === "manana" ? cal.plus(1) : q.fecha;
  if (!date || date < cal.today || date > cal.plus(13) || cal.local(date, "12:00") === null)
    throw new Invalid("Usa hoy, mañana o una fecha real de los próximos 14 días.");
  for (const field of ["desde", "hasta"]) {
    if (q[field] && cal.local(date, q[field]) === null)
      throw new Invalid("Hora inexistente o ambigua. Usa HH:MM.");
  }
  if (q.desde && q.hasta && q.hasta < q.desde)
    throw new Invalid("El inicio del intervalo supera al final.");
  if (q.antes_de) {
    const [d, h] = q.antes_de.includes("T") ? q.antes_de.split("T") : [date, q.antes_de];
    q.deadline = cal.local(d, h);
    if (q.deadline === null || d < date || d > isoDay(Date.parse(date) + day))
      throw new Invalid("Indica cuándo quieres volver con HH:MM o YYYY-MM-DDTHH:MM.");
  }
  const tags = q.formato ? q.formato.split(",").map(key) : [];
  if (tags.some((t) => !["vose", "imax", "4dx", "dolby", "doblada", "3d"].includes(t)))
    throw new Invalid("Formato desconocido. Usa VOSE, IMAX, 4DX, Dolby, 3D o doblada.");
  return { ...q, name, town, cal, date, now, tags, titleKey: key(q.pelicula) };
}

export function matchesCinema(row, filter) {
  if (!filter) return true;
  const token = key(filter).replace(/^o cine\b/, "ocine");
  if (key(row.nombre).includes(token)) return true;
  const site = data.venues.find((v) => v.recinto_id === row.recinto_id);
  if (site?.alias?.some((label) => key(label).includes(token))) return true;
  const item = data.identities[row.id];
  if (
    !item?.actual ||
    key(item.actual) !== key(row.nombre) ||
    key(item.municipio ?? item.localidad) !== key(row.localidad_nombre)
  )
    return false;
  return (
    key(item.nombre) === token ||
    Object.values(data.identities).some((rule) => rule.sucesor === row.id && key(rule.nombre) === token)
  );
}

export function passes(q, x) {
  if ((q.desde && x.hour < q.desde) || (q.hasta && x.hour > q.hasta)) return false;
  if (q.pelicula) {
    const wanted = q.titleKey ?? key(q.pelicula);
    if (!key(x.title).includes(wanted) && !key(x.original).includes(wanted)) return false;
  }
  if (q.tags.length) {
    const labels = key(x.version)
      .replace(/\bv o s e\b/g, "vose")
      .replace(/\bdoblado\b/g, "doblada")
      .split(" ");
    if (q.tags.some((t) => !labels.includes(t))) return false;
  }
  return true;
}

export function sessions(q, rows, cinemas, notices) {
  const byId = new Map(cinemas.map((c) => [c.id, c]));
  const times = new Map();
  const valid = [];
  const seen = new Set();
  let unknown = 0;
  for (const x of rows) {
    const site = byId.get(x.id);
    if (!site || !passes(q, x)) continue;
    if (!times.has(x.hour)) times.set(x.hour, q.cal.local(q.date, x.hour));
    const start = times.get(x.hour);
    if (start === null || start < q.now) continue;
    const depart = start - (q.ida + q.antelacion) * minute;
    if (depart < q.now) continue;
    const end = x.minutes ? start + (x.minutes + q.margen) * minute : null;
    if (q.deadline && !end) {
      unknown++;
      continue;
    }
    if (q.deadline && end + q.vuelta * minute > q.deadline) continue;
    const ident = JSON.stringify([x.id, x.film, x.title, start, x.version]);
    if (seen.has(ident)) continue;
    seen.add(ident);
    valid.push({ x, site, start, depart, end });
  }
  if (unknown)
    notices.push(`Se han omitido ${unknown} pases sin duración para respetar tu hora de vuelta.`);
  if (valid.some((v) => v.x.refs))
    notices.push("Los pases confirmados por Van Dyck Salamanca en ambas fichas se cuentan una vez.");
  if (valid.some((v) => v.x.unverified))
    notices.push(
      "Hay pases sin confirmar en Van Dyck. Los posibles duplicados se conservan. https://salamanca.cinesvandyck.com/cartelera",
    );
  valid.sort(
    (a, b) =>
      a.start - b.start ||
      a.site.distancia_km - b.site.distancia_km ||
      a.site.id - b.site.id ||
      alphabet.compare(a.x.title, b.x.title),
  );
  const stamp = q.cal.stamp;
  const items = valid.slice(q.inicio, q.inicio + q.limite).map(({ x, site, start, depart, end }) => {
    const out = {
      cine_id: site.id,
      recinto_id: site.recinto_id,
      cine: site.nombre,
      ciudad: site.localidad_nombre,
      km: site.distancia_km,
      pelicula: x.title,
      version: x.version || "",
      inicio: stamp(start),
      salir: stamp(depart),
      ida_min: q.ida,
      vuelta_min: q.vuelta,
    };
    if (x.film) out.pelicula_id = x.film;
    if (q.antelacion) out.llegar_antes_de = stamp(start - q.antelacion * minute);
    if (end)
      Object.assign(out, {
        duracion_min: x.minutes,
        fin_estimado: stamp(end),
        regreso_estimado: stamp(end + q.vuelta * minute),
      });
    if (site.url_cartelera) out.url_cartelera = site.url_cartelera;
    if (x.source) out.fuente_sesion = x.source;
    if (x.refs) out.fichas_origen = x.refs;
    if (x.unverified) out.sin_confirmar = true;
    if (x.duplicate) out.posible_duplicado = true;
    return out;
  });
  const result = {
    zona: q.cal.zone,
    fecha: q.date,
    margen_min: q.margen,
    total_encontrado: valid.length,
    inicio: q.inicio,
    hay_mas: valid.length > q.inicio + items.length,
    sesiones: items,
  };
  if (q.name === "plan_movie" && items.length) {
    const s = items[0];
    result.recomendacion =
      `${s.pelicula} en ${s.cine} a las ${s.inicio.slice(11, 16)}. ` +
      (q.ida || q.antelacion ? `Sal a las ${s.salir.slice(11, 16)}. ` : "") +
      (s.regreso_estimado
        ? `Regreso estimado a las ${s.regreso_estimado.slice(11, 16)}.`
        : "Duración sin confirmar.");
  }
  return result;
}
