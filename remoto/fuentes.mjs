// Consultas acotadas a fuentes públicas. Los filtros de usuario se aplican después.
import { data, distance, isObject, key, townFor, Unavailable } from "./consulta.mjs";

import { extraUrls } from "./tarifas_extra.mjs";

const MCP = "https://www.carteleracines.es/mcp_server.php";
const extraPages = new Set([
  ...extraUrls,
  "https://www.multicinesbejar.com/precios",
  "https://www.multicinesbejar.com/contact",
  "https://cbroadway.net/broadway.html",
  "https://madrid.cines-verdi.com/precios",
  "https://madrid.cines-verdi.com/la-bola-negra",
  "https://madrid.cines-verdi.com/dune-parte-tres",
  "https://www.cinesrenoir.com/precios/madrid/",
  "https://www.cinesrenoir.com/precios/barcelona/",
  ...["cines-princesa", "renoir-plaza-de-espana", "renoir-retiro", "renoir-floridablanca"].map(
    (slug) => "https://www.cinesrenoir.com/cine/" + slug + "/salas/",
  ),
]);
const UA = `CINES/${data.version} (+https://github.com/mugar123/cines)`;
const utf8 = new TextEncoder();
const background = new Map();

export function check(value) {
  if (!value) throw new Unavailable("Cambió la respuesta de una fuente de cartelera.");
}

export function text(value, size = 240) {
  if (typeof value !== "string" || value.length > size) return "";
  return value.replace(/[\x00-\x1f\x7f-\x9f]/g, " ").trim();
}

export async function bounded(stream, max) {
  if (!stream) return "";
  const reader = stream.getReader();
  const dec = new TextDecoder("utf-8", { fatal: true });
  let size = 0,
    body = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return body + dec.decode();
      size += value.byteLength;
      if (size > max) {
        await reader.cancel();
        throw new RangeError();
      }
      body += dec.decode(value, { stream: true });
    }
  } finally {
    reader.releaseLock();
  }
}

// No se almacenan peticiones, IP, filtros, conversaciones ni respuestas al agente.
// Las claves solo identifican una página o un municipio y una fecha ya validados.
export function cacheFor(origin, ctx) {
  return async (label, ttl, load) => {
    const cache = globalThis.caches?.default;
    if (!cache) return load();
    const cacheURL = origin + "/__datos/v2/" + data.version + "/" + encodeURIComponent(label);
    const request = new Request(cacheURL);
    try {
      const hit = await cache.match(request);
      if (hit) {
        if (hit.status === 503) throw new Unavailable();
        return await hit.json();
      }
    } catch (e) {
      if (e instanceof Unavailable) throw e;
    }
    // Compartir exclusivamente datos serializables, nunca streams entre peticiones.
    if (background.has(cacheURL)) return structuredClone(await background.get(cacheURL));
    const task = load();
    background.set(cacheURL, task);
    try {
      const result = await task;
      const response = Response.json(result, { headers: { "Cache-Control": "public, max-age=" + ttl } });
      ctx.waitUntil(cache.put(request, response).catch(() => {}));
      // Response.json ya ha serializado el resultado. Solo los lectores concurrentes
      // necesitan una copia independiente del objeto que acaba de devolver load().
      return result;
    } catch (error) {
      // Reducir reintentos ante un fallo o límite del origen.
      const ttl = error.retryAfter || 30;
      ctx.waitUntil(
        cache
          .put(
            request,
            new Response("", { status: 503, headers: { "Cache-Control": "public, max-age=" + ttl } }),
          )
          .catch(() => {}),
      );
      throw error;
    } finally {
      background.delete(cacheURL);
    }
  };
}

async function read(url, body) {
  let response;
  try {
    const headers = {
      "User-Agent": UA,
      Accept: body ? "application/json, text/event-stream" : "text/html",
    };
    if (body) headers["Content-Type"] = "application/json";
    response = await fetch(url, {
      method: body ? "POST" : "GET",
      headers,
      body,
      redirect: "manual",
      signal: AbortSignal.timeout(7000),
    });
    const kind = (response.headers.get("content-type") ?? "").split(";")[0].trim();
    if (response.status !== 200 || kind !== (body ? "application/json" : "text/html")) {
      await response.body?.cancel();
      throw new Unavailable();
    }
    return await bounded(response.body, body ? 3 * 1024 * 1024 : 512 * 1024);
  } catch {
    const err = new Unavailable("No se pudo consultar la fuente de horarios.");
    if (response?.status === 429 || response?.status === 503) {
      const retry = parseInt(response.headers.get("Retry-After"), 10);
      err.retryAfter = Number.isFinite(retry) ? Math.min(86400, Math.max(retry, 60)) : 300;
    }
    throw err;
  }
}

export function page(url) {
  const valid =
    extraPages.has(url) ||
    data.venues.some((v) => v.fuente_pases === url) ||
    /^https:\/\/www\.multicinesbejar\.com\/(?:pelicula\/[a-z0-9-]{1,180})?$/.test(url) ||
    /^https:\/\/salamanca\.cinesvandyck\.com\/[a-z0-9-]{1,120}$/.test(url) ||
    /^https:\/\/tucine\.app\/pelicula\/[1-9]\d{0,9}-[a-z0-9-]{1,180}\/$/.test(url);
  check(valid);
  return read(url);
}

async function rpc(name, args) {
  const reply = JSON.parse(
    await read(
      MCP,
      JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "tools/call",
        params: { name, arguments: args },
      }),
    ),
  );
  const item = reply?.result?.content?.[0];
  check(reply.id === 1 && !reply.error && !reply.result?.isError && item?.type === "text");
  const payload = JSON.parse(item.text);
  check(payload?.ok === true && payload.data !== null);
  return payload.data;
}

export async function digest(value) {
  const hash = await crypto.subtle.digest("SHA-256", utf8.encode(value));
  return [...new Uint8Array(hash).slice(0, 8)].map((n) => n.toString(16).padStart(2, "0")).join("");
}

// El título puede proceder de una conversación. No se usa como clave de caché.
export function movieDetails(title) {
  return rpc("get_movie_details", { pelicula: title });
}

export async function normalize(row) {
  const link = data.links[row.id];
  if (
    link &&
    key(row.nombre) === key(link[0]) &&
    key(row.localidad_nombre) === key(link[1]) &&
    (await digest((row.codigo_postal ?? "") + "|" + key(row.direccion))) === link[2]
  ) {
    row = { ...row, url_cartelera: link[3] };
  }
  const rule = data.identities[row.id];
  if (!rule || key(row.nombre) !== key(rule.nombre) || key(row.localidad_nombre) !== key(rule.localidad))
    return row;
  const fingerprint = await digest((row.codigo_postal ?? "") + "|" + key(row.direccion));
  if (fingerprint !== rule.huella) return row;
  if (rule.retirada || rule.sucesor) return null;
  const result = { ...row, nombre: rule.actual };
  if (rule.municipio) result.localidad_nombre = rule.municipio;
  if (rule.url_cartelera) result.url_cartelera = rule.url_cartelera;
  return result;
}

function allowedTown(town, city, radius) {
  // Algunas fichas usan distritos o nombres bilingües sin código municipal.
  try {
    return distance(town, townFor(city)) <= radius + 60;
  } catch {
    return true;
  }
}

const km = (d) => Math.round(d * 1000) / 1000;
const local = new Map(data.venues.map((v) => [v.id, v]));
const localNames = new Map();
for (const v of data.venues) {
  if (v.estado === "cerrado") continue;
  const label = key(v.nombre);
  if (!localNames.has(label)) localNames.set(label, []);
  localNames.get(label).push(v);
}
export async function directory(q, cached, notices) {
  const { town, radio } = q;
  const nearby = new Map();
  const places = new Map();
  for (const v of data.venues) {
    if (v.estado === "cerrado" || !Number.isFinite(v.lat)) continue;
    const d = distance(town, v);
    if (d <= radio) {
      const { id, nombre, direccion, localidad_nombre, codigo_postal, recinto_id, url_cartelera } = v;
      nearby.set(id, {
        id,
        nombre,
        direccion,
        localidad_nombre,
        codigo_postal,
        recinto_id,
        url_cartelera,
        distancia_km: km(d),
      });
    }
  }
  let rows;
  const radius = radio <= 10 ? 10 : radio <= 25 ? 25 : radio;
  try {
    const readDirectory = async () => {
      const result = await rpc("find_nearby_cines", {
        lat: town.lat,
        lng: town.lng,
        radio_km: radius,
        limit: 50,
      });
      check(Array.isArray(result) && result.length <= 50);
      const clean = [];
      for (const raw of result) {
        if (
          !isObject(raw) ||
          !Number.isSafeInteger(raw.id) ||
          raw.id <= 0 ||
          !text(raw.nombre) ||
          !text(raw.localidad_nombre) ||
          !Number.isFinite(raw.distancia_km) ||
          raw.distancia_km < 0 ||
          raw.distancia_km > radius
        )
          continue;
        const row = {
          id: raw.id,
          nombre: text(raw.nombre),
          direccion: text(raw.direccion, 512),
          localidad_nombre: text(raw.localidad_nombre),
          distancia_km: raw.distancia_km,
          recinto_id: "cc-" + raw.id,
        };
        if (raw.codigo_postal != null && /^\d{5}$/.test(String(raw.codigo_postal)))
          row.codigo_postal = String(raw.codigo_postal);
        clean.push(await normalize(row));
      }
      return clean;
    };
    rows =
      q.coords || radio > 25
        ? await readDirectory()
        : await cached("cines-" + town.ine + "-" + radius, 3600, readDirectory);
  } catch {
    if (!nearby.size)
      throw new Unavailable("El directorio no responde. Vuelve a intentarlo en unos minutos.");
    notices.push("Cobertura parcial. Solo están disponibles los cines del catálogo de CINES.");
    rows = [];
  }
  if (rows.includes(null))
    notices.push("Se han omitido fichas antiguas por cierre o cambio de operador confirmado.");
  if (rows.length === 50) notices.push("El directorio general devuelve como máximo 50 cines cercanos.");
  for (const row of rows) {
    if (!row || row.distancia_km > radio || local.has(row.id) || nearby.has(row.id)) continue;
    const city = row.localidad_nombre;
    if (!places.has(city)) places.set(city, allowedTown(town, city, radio));
    if (!places.get(city)) continue;
    if (
      localNames
        .get(key(row.nombre))
        ?.some(
          (v) =>
            key(v.localidad_nombre) === key(row.localidad_nombre) &&
            key(v.direccion) === key(row.direccion) &&
            v.codigo_postal === row.codigo_postal,
        )
    )
      continue;
    nearby.set(row.id, { ...row, distancia_km: km(row.distancia_km) });
  }
  return [...nearby.values()].sort((a, b) => a.distancia_km - b.distancia_km);
}

export function parseShows(batch, city, date, through = date) {
  check(isObject(batch) && key(batch.localidad?.nombre) === key(city) && Array.isArray(batch.peliculas));
  const result = [];
  for (const movie of batch.peliculas) {
    if (!text(movie?.titulo, 512) || !Number.isSafeInteger(movie.id) || movie.id <= 0) continue;
    if (Array.isArray(movie.cines) && movie.cines.length === 0) continue;
    check(isObject(movie.cines));
    const n = Number(movie.duracion);
    const item = {
      title: text(movie.titulo, 512),
      original: text(movie.titulo_original, 512),
      film: movie.id,
      minutes: Number.isInteger(n) && n > 0 && n <= 1440 ? n : 0,
      year: Number(movie.ano || text(movie.fecha_estreno).slice(0, 4)) || 0,
      release: text(movie.fecha_estreno),
    };
    for (const venue of Object.values(movie.cines)) {
      check(Number.isSafeInteger(venue?.id) && Array.isArray(venue.sesiones));
      for (const s of venue.sesiones) {
        if (
          !/^\d{4}-\d\d-\d\d$/.test(s?.fecha) ||
          s.fecha < date ||
          s.fecha > through ||
          (s.id_cine && s.id_cine !== venue.id) ||
          !/^([01]\d|2[0-3]):[0-5]\d(?::00)?$/.test(s.hora)
        )
          continue;
        const row = { ...item, id: venue.id, hour: s.hora.slice(0, 5), version: text(s.version, 120) };
        if (through !== date) row.date = s.fecha;
        if (typeof s.sala === "string" && text(s.sala, 32)) row.room = text(s.sala, 32);
        if (Number.isSafeInteger(s.sala) && s.sala > 0) row.room = String(s.sala);
        if (
          typeof s.urlticket === "string" &&
          s.urlticket.length <= 2048 &&
          /^https:\/\/www\.carteleracines\.es\/tickets\/click\/[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*\/?$/.test(
            s.urlticket,
          )
        )
          row.ticket = s.urlticket;
        result.push(row);
      }
    }
  }
  return result;
}

export function cityShows(city, date, cached, releases = false, through = date) {
  const label = (releases ? "estrenos-" + through + "-" : "sesiones-") + city + "-" + date;
  return cached(label, 900, async () => {
    const batch = await rpc("get_cartelera_localidad", {
      localidad: city,
      fecha_inicio: date,
      fecha_fin: through,
      ...(releases ? { solo_estrenos: true } : {}),
    });
    return parseShows(batch, city, date, through);
  });
}
