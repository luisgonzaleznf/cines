// El cruce siempre se limita a una fecha y una sede. No se asignan entradas
// cuando la identidad, la sala o la versión del pase son ambiguas.
import { data, key, screeningKey } from "./consulta.mjs";

// Solo reutilizar la duración de la ficha exacta, con el título íntegro
// y un único cartel o director. No se consulta la ficha durante la búsqueda.
export function durationFor(url, title, field, values, year) {
  const fact = data.durations[url];
  if (!fact || title !== fact.title || !fact[field] || values.length !== 1 || values[0] !== fact[field])
    return {};
  if (fact.year !== year) return {};
  if (!Number.isInteger(fact.minutes) || fact.minutes <= 0 || fact.minutes > 1440) return {};
  return { minutes: fact.minutes, duration_source: fact.duration_source ?? url };
}

function alternate(row, ref) {
  const short = key(ref.title);
  if (
    short.includes(" ") &&
    / \([^()]+\)$/.test(row.title) &&
    key(row.title.replace(/ \([^()]+\)$/, "")) === short
  )
    return true;
  if (
    row.title.includes(":") &&
    row.minutes &&
    row.minutes === ref.minutes &&
    key(row.title.split(":")[0]) === short
  )
    return true;
  return row.title === "2+2" && short === "dos dos" && ref.title.includes("+") && row.year === ref.year;
}
function agreement(a, b, fields = ["version", "room", "ticket"]) {
  let score = 0;
  const normalize = (v) =>
    key(v)
      .replace(/\bv o s e\b/g, "vose")
      .replace(/\bdoblado\b/g, "doblada");
  for (const field of fields) {
    if (!a[field] || !b[field]) continue;
    if (a[field] === b[field]) {
      score++;
      continue;
    }
    const value = (x) => (field === "version" ? normalize(x[field]) : String(x[field]));
    if (value(a) !== value(b)) return -1;
    score++;
  }
  return score;
}

function unique(rows) {
  const seen = new Set();
  return rows.filter((x) => {
    const k = screeningKey(x, (x.date || "") + "T" + x.hour);
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

// El proveedor a veces entrega dos copias idénticas. Cada enlace de venta
// distinto sigue siendo una opción distinta, aunque se desconozca la sala.
export function mergeSchedule(rows, web, notices, id = 610) {
  const official = unique(web.filter((x) => x.id === id));
  const existing = unique(rows.filter((x) => x.id === id));
  // El cruce solo compara pases de la misma hora. Las fechas opcionales
  // se comprueban después para conservar las filas sin día explícito.
  function byHour(items) {
    const groups = new Map();
    for (const row of items) {
      if (!groups.has(row.hour)) groups.set(row.hour, []);
      groups.get(row.hour).push(row);
    }
    return groups;
  }
  const mainByHour = byHour(existing),
    officialByHour = byHour(official);
  const names = new Map();
  const normalized = (name) => {
    if (!names.has(name)) names.set(name, key(name));
    return names.get(name);
  };
  const sameTitle = (a, b) => a.title === b.title || normalized(a.title) === normalized(b.title);
  const sameTime = (a, b) => a.hour === b.hour && (!a.date || !b.date || a.date === b.date);
  const warn = (note) => {
    if (!notices.includes(note)) notices.push(note);
  };
  const replaced = new Map(),
    extra = [];
  for (const ref of official) {
    const slot = (mainByHour.get(ref.hour) ?? []).filter((x) => sameTime(x, ref));
    const atHour = officialByHour.get(ref.hour);
    let candidates = slot.filter((x) => sameTitle(x, ref));
    if (!candidates.length) {
      const other = slot.filter(
        (x) =>
          !replaced.has(x) && !atHour.some((r) => sameTime(x, r) && sameTitle(x, r)) && alternate(x, ref),
      );
      if (other.length === 1) candidates = other;
    }
    if (!candidates.length) {
      extra.push(ref);
      continue;
    }
    const variants = atHour.filter((r) => sameTime(r, ref) && sameTitle(r, ref));
    const scores = candidates.map((x) => agreement(x, ref));
    const best = Math.max(...scores);
    const conflict =
      best < 0 &&
      candidates.length === 1 &&
      variants.length === 1 &&
      agreement(candidates[0], ref, ["room", "ticket"]) >= 0;
    if (best < 0 && !conflict) {
      extra.push(ref);
      continue;
    }
    const options = candidates.filter((x, i) => scores[i] === best);
    if (options.length > 1) {
      warn("Se mantienen las distintas versiones o salas del proveedor para un mismo horario.");
      continue;
    }
    const orig = options[0];
    const ranking = variants.length === 1 ? [best] : variants.map((r) => agreement(orig, r));
    if (replaced.has(orig) || best < Math.max(...ranking)) {
      extra.push(ref);
      continue;
    }
    if (ranking.filter((s) => s === best).length > 1) {
      replaced.set(orig, null);
      extra.push(ref);
      warn("Hay varios pases del cine para un horario sin identificar. Comprueba las entradas con el cine.");
      continue;
    }
    if (orig.year && ref.year && orig.year !== ref.year) {
      warn("Años distintos entre fuentes. Se conserva el pase del cine sin mezclar entradas.");
      replaced.set(orig, ref);
      continue;
    }
    const item = { ...orig };
    // La duración de una ficha general solo rellena un dato ausente.
    if (ref.minutes && (!ref.duration_source || !orig.minutes)) {
      item.minutes = ref.minutes;
      delete item.duration_source;
      if (ref.duration_source) item.duration_source = ref.duration_source;
    }
    for (const field of ["year", "original", "room", "cycle", "source", "checked"]) {
      if (ref[field]) item[field] = ref[field];
    }
    if (conflict) {
      warn("Versiones contradictorias para una sesión. Consulta la web del cine.");
      item.version = "";
      delete item.ticket;
    } else item.version = ref.version || orig.version || "";
    replaced.set(orig, item);
  }
  // No se modifican los objetos que pueden compartir las cachés de los proveedores.
  const next = existing.map((x) => (replaced.has(x) ? replaced.get(x) : x)).filter(Boolean);
  rows.splice(0, rows.length, ...rows.filter((x) => x.id !== id), ...next, ...extra);
}
