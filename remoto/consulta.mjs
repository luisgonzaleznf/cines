// El contrato público no utiliza el perfil del equipo.
import data from "./municipios.json" with { type: "json" };
import { tools, Invalid, Unavailable, isObject, params } from "./contrato.mjs";

export { data, tools, Invalid, Unavailable, isObject };
export const key = (value) => {
  let lower = String(value ?? "").toLowerCase();
  // Los nombres ASCII sin signos ni espacios sobrantes ya tienen la forma de búsqueda.
  if (!/[^a-z0-9 ]|  |^ | $/.test(lower)) return lower;
  if (/[^\x00-\x7f]/.test(lower)) {
    lower = lower.normalize("NFD").replace(/\p{Mn}/gu, "");
    if (/[^\x00-\x7f]/.test(lower)) return lower.replace(/[^\p{L}\p{Nd}]+/gu, " ").trim();
  }
  return lower.replace(/[^a-z0-9]+/g, " ").trim();
};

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
  // Una fecha se valida una vez por consulta. Los dos desfases siguen
  // comprobándose por hora, incluso en los días de cambio de horario.
  const midnight = new Map();
  function local(date, time) {
    if (!clock.test(time) || !/^\d{4}-\d\d-\d\d$/.test(date)) return null;
    if (!midnight.has(date)) {
      const ms = Date.parse(date + "T00:00:00Z");
      midnight.set(date, Number.isFinite(ms) && isoDay(ms) === date ? ms : null);
    }
    const zero = midnight.get(date);
    if (zero === null) return null;
    const hhmm = String(time);
    const wall = zero + (Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3))) * minute;
    const h = island ? 0 : 1;
    const first = wall - h * 3600000;
    const second = first - 3600000;
    const a = offset(first) === h;
    const b = offset(second) === h + 1;
    return a === b ? null : a ? first : second;
  }
  const today = stamp(now).slice(0, 10);
  return { stamp, local, zone, today, plus: (n) => isoDay(Date.parse(today) + n * day) };
}

function reference(coords) {
  if (!/^-?\d{1,2}(?:\.\d{1,12})?,\s*-?\d{1,3}(?:\.\d{1,12})?$/.test(coords))
    throw new Invalid("Usa latitud,longitud con punto decimal.");
  const [lat, lng] = coords.split(",").map(Number);
  const island = lat >= 27.5 && lat <= 29.5 && lng >= -18.3 && lng <= -13.2;
  if (!island && !(lat >= 35 && lat <= 44 && lng >= -9.5 && lng <= 4.5))
    throw new Invalid("Usa una referencia en España.");
  // Solo se emplea el prefijo del INE para decidir la zona. Nunca se comparte
  // una entrada de caché municipal con una búsqueda por coordenadas.
  return { lat, lng, ine: island ? "35" : "00", nombre: "Punto de referencia" };
}

function occupied(raw, cal, date) {
  let a, b;
  if (/^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$/.test(raw)) {
    const [start, end] = raw.split("-");
    a = cal.local(date, start);
    b = cal.local(end < start ? isoDay(Date.parse(date) + day) : date, end);
  } else {
    const pair = raw.split("/");
    const stamp =
      /^(\d{4}-\d\d-\d\d)T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:[.,]\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/;
    if (pair.length === 2 && pair.every((s) => stamp.test(s) && cal.local(s.slice(0, 10), "12:00") !== null))
      [a, b] = pair.map((s) => Date.parse(s.replace(",", ".")));
  }
  if (!Number.isFinite(a) || !Number.isFinite(b) || a >= b)
    throw new Invalid("Intervalo ocupado no válido. Usa HH:MM-HH:MM o RFC3339/RFC3339.");
  return [a, b];
}
const formatsAllowed = new Set(["vose", "sub esp", "imax", "4dx", "dolby", "doblada", "3d"]);
function labels(value) {
  const tags = value ? value.split(",").map((v) => key(v).replace(/^v o s e$/, "vose")) : [];
  if (tags.some((t) => !formatsAllowed.has(t)))
    throw new Invalid("Formato desconocido. Usa VOSE, SUB ESP, IMAX, 4DX, Dolby, 3D o doblada.");
  return tags;
}
export function validate(name, args, isGet = false, now = Date.now()) {
  const tool = tools.find((t) => t.name === name);
  if (!tool || !isObject(args)) throw new Invalid("Herramienta o parámetros no válidos.");
  const raw = params(tool.inputSchema, args, isGet);
  if (name === "get_movie") return { ...raw, name };
  if (!!raw.ciudad === !!raw.coords)
    throw new Invalid(isGet ? "Indica la ciudad." : "Indica ciudad o coords, solo una ubicación.");
  const town = raw.coords ? reference(raw.coords) : townFor(raw.ciudad);
  const cal = calendar(town.ine, now);
  const q = {
    name,
    town,
    cal,
    now,
    radio: 10,
    limite: tool.inputSchema.properties.limite?.default ?? 10,
    inicio: 0,
    dias: 7,
    margen: 15,
    ida: 0,
    vuelta: 0,
    antelacion: 0,
    criterio: "cercania",
    ...raw,
  };
  if (name === "cines_cerca") return q;
  if (name === "get_cinema" && !q.cine && !q.cine_id && !q.recinto_id)
    throw new Invalid("Indica cine, cine_id o recinto_id para identificar el cine.");
  const value = key(q.fecha ?? "hoy");
  const date = value === "hoy" ? cal.today : value === "manana" ? cal.plus(1) : q.fecha;
  if (!date || date < cal.today || date > cal.plus(13) || cal.local(date, "12:00") === null)
    throw new Invalid("Usa hoy, mañana o una fecha real de los próximos 14 días.");
  if (q.hora) q.desde = q.hasta = q.hora;
  for (const field of ["desde", "hasta"]) {
    if (q[field] && cal.local(date, q[field]) === null)
      throw new Invalid("Hora inexistente o ambigua. Usa HH:MM.");
  }
  if (q.desde && q.hasta && q.hasta < q.desde) throw new Invalid("El inicio del intervalo supera al final.");
  if (q.antes_de) {
    const [d, h] = q.antes_de.includes("T") ? q.antes_de.split("T") : [date, q.antes_de];
    q.deadline = cal.local(d, h);
    if (q.deadline === null || d < date || d > isoDay(Date.parse(date) + day))
      throw new Invalid("Indica cuándo quieres volver con HH:MM o YYYY-MM-DDTHH:MM.");
  }
  if (q.pelicula && q.estrenos) throw new Invalid("Consulta la película por separado o usa estrenos.");
  if (q.agenda && !q.ocupado)
    throw new Invalid(
      "Consulta antes la disponibilidad autorizada y pasa ocupado con las franjas, o [] si está libre.",
    );
  if (!!q.modo !== !!q.trayectos || (q.modo && (raw.ida !== undefined || raw.vuelta !== undefined)))
    throw new Invalid(
      "Con modo, aporta trayectos por cine calculados en tu agente. Para tiempos manuales usa solo ida y vuelta.",
    );
  const routes = new Map();
  for (const route of q.trayectos ?? []) {
    const token = route.cine_id + "@" + (route.hora ?? "");
    if (routes.has(token)) throw new Invalid("Indica un único trayecto por cine y hora.");
    routes.set(token, route);
  }
  const knownOut = !!q.modo || raw.ida !== undefined;
  const knownBack = !!q.modo || raw.vuelta !== undefined;
  if (!knownOut && (q.max_ida_min !== undefined || q.criterio === "trayecto"))
    throw new Invalid("Indica los minutos de ida o aporta trayectos.");
  if (!knownBack && (q.max_vuelta_min !== undefined || ["regreso", "trayecto"].includes(q.criterio)))
    throw new Invalid("Indica los minutos de vuelta o aporta trayectos.");
  const busy = (q.ocupado ?? []).map((x) => occupied(x, cal, date)).sort((a, b) => a[0] - b[0]);
  return {
    ...q,
    date,
    routes,
    busy,
    knownOut,
    knownBack,
    tags: labels(q.formato),
    preferred: labels(q.formato_preferido),
    titleKey: key(q.pelicula),
  };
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

function hasTags(version, tags) {
  if (!tags.length) return true;
  const normalized = key(version)
    .replace(/\bv o s e\b/g, "vose")
    .replace(/\bdoblado\b/g, "doblada");
  const labels = normalized.split(" ");
  // VOSE implica subtítulos en español. La implicación inversa no es válida.
  if (
    tags.includes("sub esp") &&
    (labels.includes("vose") || /(?:^| )sub (?:esp|espanol)(?: |$)/.test(normalized))
  )
    labels.push("sub esp");
  return tags.every((t) => labels.includes(t));
}
export function passes(q, x, allowPartial = q.name !== "get_ticket_link") {
  if ((q.desde && x.hour < q.desde) || (q.hasta && x.hour > q.hasta)) return false;
  if (q.pelicula) {
    const wanted = q.titleKey ?? key(q.pelicula);
    const check = (title) => (allowPartial ? key(title).includes(wanted) : key(title) === wanted);
    if (!check(x.title) && !check(x.original)) return false;
  }
  return hasTags(x.version, q.tags);
}

const orders = {
  cercania: "Menor distancia al cine.",
  inicio: "Inicio más temprano.",
  regreso: "Regreso estimado más temprano. Las horas desconocidas van al final de cada grupo.",
  trayecto: "Menor suma de ida y vuelta.",
};
function difference(row, first) {
  const d = { km: Math.round(1000 * (row.km - first.km)) / 1000 };
  for (const [k, dest] of [
    ["inicio", "inicio_min"],
    ["fin_estimado", "fin_min"],
    ["regreso_estimado", "regreso_min"],
  ])
    if (row[k] && first[k]) d[dest] = (Date.parse(row[k]) - Date.parse(first[k])) / minute;
  if (row.trayecto_min !== undefined && first.trayecto_min !== undefined)
    d.trayecto_min = row.trayecto_min - first.trayecto_min;
  return d;
}
function explain(s, q) {
  const hour = (v) =>
    v.slice(11, 16) + (v.slice(0, 10) === q.date ? "" : " del " + v.slice(8, 10) + "/" + v.slice(5, 7));
  let msg = s.pelicula + " en " + s.cine + " a las " + hour(s.inicio) + ". ";
  if (s.sin_confirmar) msg += "Confirma el pase con el cine antes de desplazarte. ";
  if (s.salir)
    msg +=
      "Sal a las " +
      hour(s.salir) +
      (s.llegar_antes_de ? " para estar allí a las " + hour(s.llegar_antes_de) : "") +
      ". ";
  if (s.regreso_estimado) msg += "Regreso estimado a las " + hour(s.regreso_estimado) + ". ";
  if (!s.fin_estimado) msg += "Duración sin confirmar. ";
  if (s.cumple_preferencia === false) msg += "Ninguna sesión compatible cumple el formato preferido. ";
  const options = s.cumple_preferencia ? "las sesiones con el formato preferido" : "las sesiones compatibles";
  if (q.criterio === "inicio") return msg + "Es la primera de " + options + ".";
  if (q.criterio === "regreso")
    return (
      msg +
      (s.regreso_estimado
        ? "Es la que permite volver antes entre " + options + "."
        : "Falta la duración para estimar la vuelta.")
    );
  if (q.criterio === "trayecto")
    return (
      msg +
      "Entre " +
      options +
      ", tiene el trayecto más corto, " +
      s.trayecto_min +
      " minutos de ida y vuelta."
    );
  return msg + "Entre " + options + ", es la del cine más cercano, a " + s.km + " km.";
}

// Separar los pases simultáneos antes de paginar o recomendar una entrada.
// Únicamente se utilizan URL previamente validadas por el adaptador de origen.
export function screeningKey(x, start) {
  return JSON.stringify([x.id, x.film, x.title, start, x.version || "", x.room || "", x.ticket || ""]);
}

// En la cartelera el primer criterio siempre es la hora. Contar todos
// los pases, pero ordenar solo los empates que afectan a la página.
function chronologicalPage(times, from, until, compare) {
  const page = [];
  let offset = 0;
  for (const { items } of [...times.values()].sort((a, b) => a.start - b.start)) {
    if (offset + items.length > from)
      page.push(...items.sort(compare).slice(Math.max(0, from - offset), until - offset));
    offset += items.length;
    if (offset >= until) break;
  }
  return page;
}

export function sessions(q, rows, cinemas, notices) {
  const byId = new Map(cinemas.map((c) => [c.id, c]));
  const times = new Map();
  const valid = [];
  const planning = q.name === "plan_movie" || q.name === "compare_sessions";
  let unknown = 0,
    overlap = 0,
    missingRoute = 0;
  const movieIds = new Set(q.peliculas ?? []);
  const wanted = q.name === "get_ticket_link" ? (q.titleKey ?? key(q.pelicula)) : "";
  const suggestions = new Set();
  for (const x of rows) {
    const site = byId.get(x.id);
    if (
      !site ||
      !passes(q, x, true) ||
      (q.pelicula_id && q.pelicula_id !== x.film) ||
      (movieIds.size && !movieIds.has(x.film))
    )
      continue;
    const hour = String(x.hour);
    let group = times.get(hour);
    if (!group) {
      group = { start: q.cal.local(q.date, x.hour), seen: new Map(), items: [] };
      times.set(hour, group);
    }
    const { start, seen } = group;
    if (start === null || start < q.now) continue;
    // Los títulos parciales sirven como pista, nunca como autorización para elegir el pase.
    if (wanted && key(x.title) !== wanted && key(x.original) !== wanted) {
      if (x.title && x.title.length <= 512) suggestions.add(x.title);
      continue;
    }
    const route = q.modo && (q.routes.get(x.id + "@" + x.hour) ?? q.routes.get(x.id + "@"));
    if (q.modo && !route) {
      missingRoute++;
      continue;
    }
    const ida = route ? route.ida : q.ida,
      vuelta = route ? route.vuelta : q.vuelta;
    if (ida > q.max_ida_min || vuelta > q.max_vuelta_min) continue;
    const depart = start - (ida + q.antelacion) * minute;
    if (depart < q.now) continue;
    const end = x.minutes ? start + (x.minutes + q.margen) * minute : null;
    if (!end && (q.deadline || q.busy.length || q.agenda || q.modo || (planning && x.source))) {
      unknown++;
      continue;
    }
    const back = end === null ? null : end + vuelta * minute;
    if (q.deadline && back > q.deadline) continue;
    if (q.busy.some(([a, b]) => depart < b && back > a)) {
      overlap++;
      continue;
    }
    // Cada grupo ya representa una hora. En caso de colisión, mantener
    // la clave íntegra, incluidos el título y el enlace de venta.
    const slot = x.id + "/" + x.film;
    const prior = seen.get(slot);
    if (prior === undefined) seen.set(slot, x);
    else {
      const keys = prior instanceof Set ? prior : new Set([screeningKey(prior, start)]);
      const ident = screeningKey(x, start);
      if (keys.has(ident)) continue;
      keys.add(ident);
      seen.set(slot, keys);
    }
    const preferred = planning && q.preferred.length > 0 && hasTags(x.version, q.preferred);
    const rank = !planning
      ? 0
      : q.criterio === "regreso"
        ? (back ?? Infinity)
        : q.criterio === "trayecto"
          ? ida + vuelta
          : q.criterio === "cercania"
            ? site.distancia_km
            : 0;
    const item = { x, site, start, depart, end, back, ida, vuelta, rank, preferred };
    valid.push(item);
    if (!planning) group.items.push(item);
  }
  for (const [count, reason] of [
    [unknown, "por falta de duración confirmada"],
    [overlap, "por coincidir con una franja ocupada"],
    [missingRoute, "sin trayecto facilitado por el agente"],
  ]) {
    if (!count) continue;
    const message = count === 1 ? "Se ha omitido un pase" : "Se han omitido " + count + " pases";
    notices.push(message + " " + reason + ".");
  }
  for (const { x } of valid) if (x.after_note && !notices.includes(x.after_note)) notices.push(x.after_note);
  if (valid.some((v) => v.x.durations))
    notices.push(
      "Las fuentes indican duraciones distintas. Para esos pases, el fin estimado usa la más larga. Confirma la duración con el cine.",
    );
  if (valid.some((v) => v.x.durationConflict))
    notices.push(
      "La duración de la ficha del cine difiere de la del proveedor. El fin estimado usa la del cine.",
    );
  if (valid.some((v) => v.x.refs))
    notices.push("Los pases confirmados por Van Dyck Salamanca en ambas fichas se cuentan una vez.");
  if (valid.some((v) => v.x.unverified && [17103630, 17103631].includes(v.x.id)))
    notices.push(
      "Hay pases sin confirmar en Van Dyck. Los posibles duplicados se conservan. https://salamanca.cinesvandyck.com/cartelera",
    );
  if (planning && !q.knownBack && (q.antes_de || q.knownOut))
    notices.push("Sin tiempo de vuelta, solo se comprueba el horario hasta el fin estimado.");
  if (planning && !q.knownOut && q.knownBack)
    notices.push("Sin tiempo de ida, solo se comprueba el horario desde el inicio.");
  const compare = (a, b) =>
    Number(b.preferred) - Number(a.preferred) ||
    a.rank - b.rank ||
    a.start - b.start ||
    a.site.distancia_km - b.site.distancia_km ||
    a.site.id - b.site.id ||
    alphabet.compare(a.x.title, b.x.title) ||
    alphabet.compare(a.x.version ?? "", b.x.version ?? "") ||
    alphabet.compare(a.x.room ?? "", b.x.room ?? "") ||
    (a.x.ticket || "").localeCompare(b.x.ticket || "", "en");
  const stamp = q.cal.stamp;
  const until = q.inicio + q.limite;
  const page = planning
    ? valid.sort(compare).slice(q.inicio, until)
    : chronologicalPage(times, q.inicio, until, compare);
  const items = page.map(({ x, site, start, depart, end, back, ida, vuelta, preferred }) => {
    const out = {
      cine_id: site.id,
      recinto_id: site.recinto_id,
      cine: site.nombre,
      ciudad: site.localidad_nombre,
      km: site.distancia_km,
      pelicula: x.title,
      version: x.version || "",
      inicio: stamp(start),
    };
    if (!planning || q.knownOut) Object.assign(out, { salir: stamp(depart), ida_min: ida });
    if (!planning || q.knownBack) out.vuelta_min = vuelta;
    if (planning && q.knownOut && q.knownBack) out.trayecto_min = ida + vuelta;
    if (planning && q.preferred.length) out.cumple_preferencia = preferred;
    if (x.film) out.pelicula_id = x.film;
    if (x.room) out.sala = x.room;
    if (x.cycle) out.ciclo = x.cycle;
    if (q.antelacion) out.llegar_antes_de = stamp(start - q.antelacion * minute);
    if (end) {
      out.duracion_min = x.minutes;
      if (x.duration_source) out.fuente_duracion = x.duration_source;
      if (x.durations) {
        out.duraciones_publicadas = x.durations;
        if (x.guide_url) out.fuente_contraste = x.guide_url;
        if (x.cinema_minutes_source) {
          out.fuente_duracion_cine = x.cinema_minutes_source;
          out.fecha_duracion_cine = x.cinema_minutes_date;
        }
      }
      out.fin_estimado = stamp(end);
      if (!planning || q.knownBack) out.regreso_estimado = stamp(back);
    }
    if (site.url_cartelera) out.url_cartelera = site.url_cartelera;
    if (x.source) out.fuente_sesion = x.source;
    if (x.film_page) out.ficha_cine = x.film_page;
    if (x.version_source) {
      out.fuente_version = x.version_source;
      out.version_comprobada_en = x.version_checked;
    }
    if (x.checked) out.comprobado_en = x.checked;
    if (x.refs) out.fichas_origen = x.refs;
    if (x.unverified) out.sin_confirmar = true;
    if (x.duplicate) out.posible_duplicado = true;
    if (x.ticket && !x.unverified && !x.duplicate) out.entrada = x.ticket;
    return out;
  });
  if (items.some((s) => !s.version))
    notices.push("Cuando falta la versión, comprueba el idioma con el cine.");
  if (items.some((s) => !s.duracion_min))
    notices.push("Sin duración confirmada no se puede estimar el fin de ese pase.");
  const result = {
    zona: q.cal.zone,
    fecha: q.date,
    margen_min: q.margen,
    total_encontrado: valid.length,
    inicio: q.inicio,
    hay_mas: valid.length > q.inicio + items.length,
    sesiones: items,
  };
  if (!valid.length && suggestions.size)
    result.titulos_sugeridos = [...suggestions].sort().slice(0, 3);
  if (planning) {
    result.criterio = q.criterio;
    result.orden =
      (q.preferred.length ? "Primero las sesiones con " + q.formato_preferido + ". " : "") +
      orders[q.criterio] +
      " En caso de empate, primero el inicio más temprano y después la menor distancia.";
    if (items.length && q.name === "plan_movie") result.recomendacion = explain(items[0], q);
    if (q.name === "compare_sessions")
      for (const row of items) row.diferencia_con_primera = difference(row, items[0]);
  }
  return result;
}
