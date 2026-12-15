// Consultas acotadas a fuentes públicas. Los filtros de usuario se aplican después.
import { data, distance, isObject, key, townFor, Unavailable } from "./consulta.mjs";

import { extraUrls } from "./tarifas_extra.mjs";

const MCP = "https://www.carteleracines.es/mcp_server.php";
const guides = new Set(Object.values(data.guides).map(([, slug]) => "https://tucine.app/cine/" + slug + "/"));
const extraPages = new Set([
  ...extraUrls.filter((url) => !data.datedPrices[url]),
  "https://cinesbabel.com/cartelera/",
  "https://cinejuventud.com/",
  "https://www.cinetecamadrid.com/programacion?to=today",
  "https://multicinesnorte.eu/",
  "https://congresosjaca.es/programas/cine-en-jaca/",
  "https://www.numax.org/cinema?locale=es",
  "https://www.cristalcines.com/peliculas/cartelera",
  "https://www.multicinesbejar.com/precios",
  "https://www.multicinesbejar.com/contact",
  "https://cbroadway.net/broadway.html",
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

const chunkSize = 64 * 1024;
export async function bounded(stream, max) {
  if (!stream) return "";
  // El cuerpo de la petición MCP es pequeño. Para las carteleras grandes,
  // dejar que el entorno llene bloques mayores cuando admita flujos de bytes.
  let reader, view;
  if (max >= chunkSize) {
    try {
      reader = stream.getReader({ mode: "byob" });
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
    }
    if (reader) view = new Uint8Array(chunkSize);
  }
  reader ??= stream.getReader();
  const dec = new TextDecoder("utf-8", { fatal: true });
  let size = 0,
    body = "";
  try {
    for (;;) {
      const { value, done } = view ? await reader.read(view) : await reader.read();
      if (done) return body + dec.decode();
      size += value.byteLength;
      if (size > max) throw new RangeError();
      body += dec.decode(value, { stream: true });
      // read transfiere el búfer. La vista devuelta permite reutilizarlo.
      // Al alcanzar el límite se lee un byte más para distinguirlo del final.
      if (view) view = new Uint8Array(value.buffer, 0, Math.min(value.buffer.byteLength, max - size + 1));
    }
  } catch (error) {
    await reader.cancel().catch(() => {});
    throw error;
  } finally {
    reader.releaseLock();
  }
}

// No se almacenan peticiones, IP, filtros, conversaciones ni respuestas al agente.
// Las claves solo identifican una página o un municipio y una fecha ya validados.
// Por consulta, reservar margen para el limitador y una lectura sin caché
// (por ejemplo, un directorio con coordenadas autorizadas). No persistir una
// cuota agotada como si fuera un fallo del proveedor.
export function boundedCache(cache, maximum = 48) {
  let left = maximum;
  function pay(units = 1) {
    if (left < units) {
      const error = new Unavailable("Límite de fuentes por consulta. Acota el cine o el radio.");
      error.quota = true;
      throw error;
    }
    left -= units;
  }
  async function cached(label, ttl, loader) {
    pay(); // Lectura en caché.
    return cache(label, ttl, async () => {
      pay(2); // Una lectura del origen y su escritura en caché.
      return loader();
    });
  }
  cached.extra = pay; // Cada ficha adicional agrupada en la misma clave.
  cached.remaining = () => left;
  return cached;
}

export function cacheFor(origin, ctx) {
  return async (label, ttl, load) => {
    const cache = globalThis.caches?.default;
    if (!cache) return load();
    const cacheURL = origin + "/__datos/v2/" + data.version + "/" + encodeURIComponent(label);
    const request = new Request(cacheURL);
    try {
      const hit = await cache.match(request);
      if (hit) {
        if (hit.status === 503) {
          const error = new Unavailable();
          const until = Number(hit.headers.get("X-Cines-Retry-Until"));
          if (until > Date.now()) error.retryAfter = Math.ceil((until - Date.now()) / 1000);
          throw error;
        }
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
      const lifetime = typeof ttl === "function" ? ttl(result) : ttl;
      const response = Response.json(result, { headers: { "Cache-Control": "public, max-age=" + lifetime } });
      ctx.waitUntil(cache.put(request, response).catch(() => {}));
      // Response.json ya ha serializado el resultado. Solo los lectores concurrentes
      // necesitan una copia independiente del objeto que acaba de devolver load().
      return result;
    } catch (error) {
      if (error.quota) throw error;
      // Reducir reintentos ante un fallo o límite del origen.
      const ttl = error.retryAfter || 30;
      const headers = { "Cache-Control": "public, max-age=" + ttl };
      // Conservar la pausa del origen también cuando se comparte entre peticiones.
      if (error.retryAfter) headers["X-Cines-Retry-Until"] = String(Date.now() + ttl * 1000);
      ctx.waitUntil(cache.put(request, new Response("", { status: 503, headers })).catch(() => {}));
      throw error;
    } finally {
      background.delete(cacheURL);
    }
  };
}

async function read(url, body, jsonData = false) {
  let response;
  try {
    const headers = {
      "User-Agent": UA,
      Accept: body ? "application/json, text/event-stream" : jsonData ? "application/json" : "text/html",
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
    if (response.status !== 200 || kind !== (body || jsonData ? "application/json" : "text/html")) {
      await response.body?.cancel();
      throw new Unavailable();
    }
    const text = await bounded(response.body, body ? 3 * 1024 * 1024 : 512 * 1024);
    return jsonData ? JSON.parse(text) : text;
  } catch {
    const err = new Unavailable("No se pudo consultar la fuente de horarios.");
    if (response?.status === 429 || response?.status === 503) {
      const value = response.headers.get("Retry-After")?.trim() ?? "";
      const retry = /^\d+$/.test(value) ? Number(value) : Math.ceil((Date.parse(value) - Date.now()) / 1000);
      err.retryAfter = Number.isFinite(retry) ? Math.min(86400, Math.max(retry, 60)) : 300;
    }
    throw err;
  }
}

export function page(url) {
  if (
    /^https:\/\/api\.euskadi\.eus\/culture\/events\/v1\.0\/events\/byDate\/\d{4}\/(?:[1-9]|1[0-2])\/(?:[1-9]|[12]\d|3[01])\/byMunicipality\/20\/82(?:\?_page=[2-4])?$/.test(
      url,
    )
  )
    return read(url, undefined, true);
  const valid =
    extraPages.has(url) ||
    guides.has(url) ||
    /^https:\/\/congresosjaca\.es\/evento\/cine-(?=.{1,180}\/$)[a-z0-9]+(?:-[a-z0-9]+)*\/$/.test(url) ||
    (url.length <= "https://www.cinetecamadrid.com/programacion/".length + 140 &&
      /^https:\/\/www\.cinetecamadrid\.com\/programacion\/[a-z0-9]+(?:-[a-z0-9]+)*$/.test(url)) ||
    (url.length <= "https://filmotecazaragoza.com/".length + 161 &&
      /^https:\/\/filmotecazaragoza\.com\/[a-z0-9]+(?:-[a-z0-9]+)*\/$/.test(url)) ||
    /^https:\/\/www\.golem\.es\/golem\/golem-yamaguchi\/\d{8}$/.test(url) ||
    (/^https:\/\/madrid\.cines-verdi\.com\/[a-z0-9]+(?:-[a-z0-9]+)*$/.test(url) &&
      url.length <= "https://madrid.cines-verdi.com/".length + 120) ||
    (/^https:\/\/www\.cines7infantes\.com\/(?:[a-z0-9]+(?:-[a-z0-9]+)*)?$/.test(url) && url.length <= 151) ||
    /^https:\/\/www\.cinesrenoir\.com\/cine\/(?:cines-princesa|renoir-plaza-de-espana|renoir-retiro|renoir-floridablanca)\/cartelera\/\?fecha=\d{4}-\d\d-\d\d$/.test(
      url,
    ) ||
    /^https:\/\/cinealbeniz\.com\/cartelera\/\?fecha_sesion=\d{4}-\d\d-\d\d$/.test(url) ||
    url === "https://multicinestenerife.com/cartelera-tenerife" ||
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

const hexBytes = Array.from({ length: 256 }, (_, i) => i.toString(16).padStart(2, "0"));
export async function digest(value) {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", utf8.encode(value)));
  let out = "";
  for (let i = 0; i < 8; i++) out += hexBytes[hash[i]];
  return out;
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
        const row = {
          title: item.title,
          original: item.original,
          film: item.film,
          minutes: item.minutes,
          year: item.year,
          release: item.release,
          id: venue.id,
          hour: s.hora.slice(0, 5),
          version: text(s.version, 120),
        };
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
