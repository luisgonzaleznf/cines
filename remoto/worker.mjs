// Adaptador público de lectura. Sin perfiles, OAuth, discos o credenciales.
import {
  data,
  Invalid,
  Unavailable,
  tools,
  validate,
  isObject,
  matchesCinema,
  sessions,
} from "./consulta.mjs";
import { bounded, cacheFor, directory, cityShows } from "./fuentes.mjs";
import { siteShows } from "./exhibidores.mjs";
import { vanDyck } from "./vandyck.mjs";

const PATHS = new Map([
  ["/v1/cines", "cines_cerca"],
  ["/v1/sesiones", "buscar_sesiones"],
  ["/v1/plan", "plan_movie"],
]);
const VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26"];
const INFO = { name: "cines", title: "CINES · Cartelera de España", version: data.version };
const HELP =
  "Consulta la cartelera de España. Usa la ciudad o el municipio. Las distancias parten de su referencia municipal. " +
  "Indica trayectos en minutos. No envíes identidad, coordenadas, calendarios, claves ni cuentas personales.";
const SIZE = 16384;
const base = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
};
const json = (body, status = 200, extra = {}) =>
  Response.json(body, { status, headers: { ...base, ...extra } });
const method = (allow) => json({ error: "Método no admitido." }, 405, { Allow: allow });
const fail = (id, code, message, status = 200) =>
  json({ jsonrpc: "2.0", id, error: { code, message } }, status);

export async function consult(q, cached) {
  const notices = [
    "Distancias desde la referencia del municipio. Comprueba el acceso en la ficha del cine.",
  ];
  const cinemas = (await directory(q, cached, notices)).filter((c) => matchesCinema(c, q.cine));
  if (!cinemas.length) notices.push("No hay cines verificados con esos filtros y radio.");
  const out = {
    servidor: "cines",
    version: data.version,
    ciudad: q.town.nombre,
    fuente: "CINES · catálogo de recintos y CarteleraCines.es",
    avisos: notices,
  };
  if (q.name === "cines_cerca") return { ...out, total_encontrado: cinemas.length, cines: cinemas };
  const sites = [],
    towns = new Map();
  for (const c of cinemas) {
    const site = data.venues.find((v) => v.id === c.id);
    if (site && ["tucine", "bejar"].includes(site.adaptador)) {
      sites.push(site);
      continue;
    }
    const original = data.identities[c.id];
    const city =
      original?.municipio === c.localidad_nombre && original?.actual === c.nombre
        ? original.localidad
        : c.localidad_nombre;
    if (!towns.has(city)) towns.set(city, new Set());
    towns.get(city).add(c.id);
  }
  if (towns.size > 6) notices.push("Cobertura parcial. Solo se han consultado seis localidades cercanas.");
  // Como máximo seis municipios, dos fichas de directorio local y un contraste en Salamanca.
  const checks = [...towns.entries()].slice(0, 6).map(async ([city, ids]) => {
    try {
      const rows = await cityShows(city, q.date, cached);
      return rows.filter((r) => ids.has(r.id));
    } catch {
      notices.push(`No se pudo confirmar la cartelera general para ${city}.`);
      return null;
    }
  });
  const special = sites.map(async (site) => {
    try {
      return await siteShows(site, q, cached, notices);
    } catch {
      notices.push(`Sin horarios confirmados de ${site.nombre}. ${site.url_cartelera}`);
      return null;
    }
  });
  const general = await Promise.all(checks);
  const [rows, extra] = await Promise.all([
    vanDyck(general.filter(Boolean).flat(), cinemas, q, cached),
    Promise.all(special),
  ]);
  if (cinemas.length && ![...general, ...extra].some((x) => x !== null))
    throw new Unavailable(notices.slice(1).join(" ") || "No se pudo comprobar la cartelera.");
  const available = rows.concat(extra.filter(Boolean).flat());
  if (available.some((x) => x.source?.startsWith("https://tucine.app/"))) out.fuente += " · Tu Cine";
  if (available.some((x) => x.source?.startsWith("https://salamanca.cinesvandyck.com/")))
    out.fuente += " · Cines Van Dyck Salamanca";
  if (available.some((x) => x.source?.startsWith("https://www.multicinesbejar.com/")))
    out.fuente += " · Multicines Béjar";
  if (!q.ida && !q.vuelta)
    notices.push("Sin desplazamiento. Indica ida y vuelta en minutos si las conoces.");
  const result = sessions(q, available, cinemas, notices);
  if (result.sesiones.length)
    notices.push("Las horas de fin son estimaciones. Confirma los horarios antes de ir.");
  return { ...out, ...result };
}

function description(origin) {
  return {
    ...INFO,
    descripcion: HELP,
    mcp: origin + "/mcp",
    transporte: "Streamable HTTP · POST JSON-RPC sin sesión",
    herramientas: tools.map((t) => t.name),
    openapi: origin + "/openapi.json",
    ejemplos: [
      "/v1/cines?ciudad=Madrid",
      "/v1/sesiones?ciudad=Salamanca&fecha=hoy&desde=19:00",
      "/v1/plan?ciudad=Salamanca&cine=OCINE%20Tormes&ida=20&antelacion=10",
    ].map((p) => origin + p),
    repositorio: "https://github.com/mugar123/cines",
    municipios: data.credit,
  };
}
function openapi(origin) {
  const paths = {};
  for (const [path, name] of PATHS) {
    const tool = tools.find((t) => t.name === name);
    const parameters = Object.entries(tool.inputSchema.properties).map(([field, schema]) => ({
      name: field,
      in: "query",
      required: field === "ciudad",
      schema,
    }));
    paths[path] = {
      get: {
        operationId: name,
        summary: tool.description,
        parameters,
        responses: {
          200: {
            description: "Cartelera y avisos de cobertura.",
            content: { "application/json": { schema: { type: "object" } } },
          },
          400: { description: "Comprueba los filtros." },
          429: { description: "Espera un minuto." },
          503: { description: "Datos sin confirmar." },
        },
      },
    };
  }
  return {
    openapi: "3.1.0",
    info: { title: INFO.title, version: data.version, description: HELP },
    servers: [{ url: origin }],
    paths,
  };
}

async function allowed(req, env, expensive) {
  const rule = expensive ? env.CONSULTAS : env.LECTURAS;
  if (!rule) return false;
  const ip = req.headers.get("CF-Connecting-IP") || "local";
  return (await rule.limit({ key: ip })).success;
}
const limited = () =>
  json({ error: "Demasiadas consultas. Vuelve a intentarlo en un minuto." }, 429, { "Retry-After": "60" });

async function invoke(name, args, req, env, ctx, id) {
  const isGet = req.method === "GET";
  let result, status;
  try {
    const q = validate(name, args, isGet);
    if (!(await allowed(req, env, true))) return limited();
    result = await consult(q, cacheFor(new URL(req.url).origin, ctx));
    status = 200;
  } catch (e) {
    status = e instanceof Invalid ? 400 : 503;
    const message =
      (e instanceof Invalid || e instanceof Unavailable) && e.message
        ? e.message
        : "No se pudo verificar la cartelera. Inténtalo más tarde.";
    result = { servidor: "cines", error: message };
  }
  if (isGet) return json(result, status);
  const value = { content: [{ type: "text", text: JSON.stringify(result) }] };
  if (status !== 200) value.isError = true;
  else value.structuredContent = result;
  return json({ jsonrpc: "2.0", id, result: value });
}

async function mcp(req, env, ctx) {
  if (req.method !== "POST") return method("POST");
  if (req.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json")
    return json({ error: "Usa application/json." }, 415);
  const protocol = req.headers.get("MCP-Protocol-Version");
  if (protocol && !VERSIONS.includes(protocol)) return fail(null, -32600, "Versión MCP no admitida.", 400);
  if (Number(req.headers.get("content-length")) > SIZE)
    return json({ error: "Petición demasiado grande." }, 413);
  let body;
  try {
    body = JSON.parse(await bounded(req.body, SIZE));
  } catch (e) {
    if (e instanceof RangeError) return json({ error: "Petición demasiado grande." }, 413);
    return fail(null, -32700, "JSON no válido.", 400);
  }
  if (!isObject(body) || body.jsonrpc !== "2.0")
    return fail(null, -32600, "Petición JSON-RPC no válida.", 400);
  const { method: op, id, params = {} } = body;
  if (typeof op !== "string" || (id !== undefined && !Number.isSafeInteger(id) && typeof id !== "string"))
    return fail(null, -32600, "Petición JSON-RPC no válida.", 400);
  if (id === undefined) return new Response(null, { status: 202, headers: base });
  if (!isObject(params)) return fail(id, -32602, "Parámetros no válidos.");
  const ok = (result) => json({ jsonrpc: "2.0", id, result });
  if (op === "initialize")
    return ok({
      protocolVersion: VERSIONS.includes(params.protocolVersion) ? params.protocolVersion : VERSIONS[0],
      capabilities: { tools: { listChanged: false } },
      serverInfo: INFO,
      instructions: HELP,
    });
  if (op === "ping") return ok({});
  if (op === "tools/list") return ok({ tools });
  if (op !== "tools/call") return fail(id, -32601, "Método no disponible.");
  if (!tools.some((t) => t.name === params.name))
    return fail(id, -32602, "Herramienta no disponible en CINES público.");
  return invoke(params.name, params.arguments, req, env, ctx, id);
}

async function handle(req, env, ctx, url) {
  if (!(await allowed(req, env, false))) return limited();
  if (req.method === "OPTIONS" && (url.pathname === "/mcp" || PATHS.has(url.pathname))) {
    return new Response(null, {
      status: 204,
      headers: {
        ...base,
        "Access-Control-Allow-Methods": url.pathname === "/mcp" ? "POST" : "GET",
        "Access-Control-Allow-Headers": "Content-Type, Accept, MCP-Protocol-Version",
        "Access-Control-Max-Age": "600",
      },
    });
  }
  if (url.pathname === "/mcp") return mcp(req, env, ctx);
  if (req.method !== "GET") return method("GET");
  if (url.pathname === "/") return json(description(url.origin));
  if (url.pathname === "/openapi.json") return json(openapi(url.origin));
  const name = PATHS.get(url.pathname);
  if (!name) return json({ error: "Ruta no encontrada." }, 404);
  const args = Object.create(null);
  if (req.url.length > 3000) return json({ error: "Consulta demasiado larga." }, 414);
  for (const [field, value] of url.searchParams) {
    if (Object.hasOwn(args, field)) return json({ error: "Parámetro repetido." }, 400);
    args[field] = value;
  }
  return invoke(name, args, req, env, ctx);
}

const origins = new Set(["https://instinct.com", "https://app.instinct.com"]);
export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    const origin = req.headers.get("Origin");
    if (origin !== null && origin !== url.origin && !origins.has(origin))
      return json({ error: "Origen no admitido." }, 403);
    const response = await handle(req, env, ctx, url);
    if (origins.has(origin)) {
      response.headers.set("Access-Control-Allow-Origin", origin);
      response.headers.set("Vary", "Origin");
    }
    return response;
  },
};
