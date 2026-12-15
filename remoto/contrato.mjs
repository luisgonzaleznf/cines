// Los mismos nombres y filtros de lectura que en tools.json. El agente aporta
// tiempos y disponibilidad despersonalizados. No existen perfiles en el Worker.
export class Invalid extends Error {}
export class Unavailable extends Error {}
export const isObject = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
const string = (description, maxLength) => ({ type: "string", minLength: 1, maxLength, description });
const integer = (description, minimum, maximum) => ({ type: "integer", minimum, maximum, description });
const flag = (description) => ({ type: "boolean", description });
const hour = (description) => ({
  ...string(description, 5),
  pattern: "^([01][0-9]|2[0-3]):[0-5][0-9]$",
});
const id = (description) => integer(description, 1, Number.MAX_SAFE_INTEGER);
const ids = (description) => ({ type: "array", items: id("Identificador"), maxItems: 100, description });
const minutes = (description) => integer(description, 0, 600);
const limit = (n) => ({ ...integer("Número máximo de resultados.", 1, 100), default: n });
const location = {
  ciudad: string("Municipio de España. Si hay homónimos, añade la provincia tras una coma.", 120),
  coords: string(
    "Latitud,longitud de un punto de referencia público en España, en lugar de ciudad. Solo con permiso. Se consulta al proveedor sin guardar el punto.",
    50,
  ),
  radio: {
    type: "number",
    exclusiveMinimum: 0,
    maximum: 200,
    default: 10,
    description: "Radio en kilómetros.",
  },
};
const place = {
  ...location,
  cine: string("Nombre actual, parte de él o nombre anterior completo del cine.", 120),
  recinto_id: string("Identificador estable de la sede devuelto por cines_cerca.", 120),
};
const fecha = string("hoy, mañana o YYYY-MM-DD dentro de los próximos 14 días. Por defecto hoy.", 10);
const pelicula = string("Título en español u original.", 512);
const pelicula_id = id("Identificador de la película.");
const cine_id = id("Identificador del cine en la zona solicitada.");
const cines = ids("Identificadores de cines admitidos.");
const formato = string(
  "Combina con comas. VOSE, SUB ESP, IMAX, 4DX, Dolby, 3D o doblada. SUB ESP incluye VOSE y otros pases con subtítulos en español. Solo VOSE exige audio original.",
  64,
);
const shows = {
  ...place,
  fecha,
  pelicula,
  desde: hour("Primera hora de inicio (inclusive)."),
  hasta: hour("Última hora de inicio (inclusive)."),
  formato,
  estrenos: flag("Solo estrenos etiquetados con pases en la fecha."),
  ocupado: {
    type: "array",
    maxItems: 100,
    items: string("HH:MM-HH:MM o RFC3339/RFC3339", 80),
    description: "Franjas ocupadas. Obtén solo la disponibilidad con permiso, sin títulos ni asistentes.",
  },
  agenda: flag(
    "Usa la disponibilidad consultada por el agente. Con true envía ocupado, incluso si es []. El servidor no accede a cuentas.",
  ),
  ida: minutes("Minutos de ida indicados por el usuario."),
  vuelta: minutes("Minutos de vuelta indicados por el usuario."),
  modo: {
    type: "string",
    enum: ["pie", "coche", "transporte"],
    description: "Modo del trayecto. Calcula las rutas en el agente y envía trayectos por cine. Sin claves.",
  },
  trayectos: {
    type: "array",
    minItems: 1,
    maxItems: 50,
    items: {
      type: "object",
      properties: {
        cine_id,
        ida: minutes("Ida"),
        vuelta: minutes("Vuelta"),
        hora: hour("Inicio de la sesión, para tiempos que varían según el pase."),
      },
      required: ["cine_id", "ida", "vuelta"],
      additionalProperties: false,
    },
    description:
      "Duraciones por cine y opcionalmente por sesión, según el modo elegido. Se excluyen opciones sin trayecto.",
  },
  antelacion: integer("Minutos de antelación para llegar al cine.", 0, 180),
  antes_de: string("Hora límite para volver, HH:MM o YYYY-MM-DDTHH:MM.", 16),
  margen: { ...integer("Publicidad y tráileres en minutos.", 0, 180), default: 15 },
  limite: limit(10),
  inicio: integer("Sesiones que se saltan, para paginar desde cero.", 0, 10000),
};
const planning = {
  ...shows,
  cines,
  peliculas: ids("Identificadores de películas admitidas."),
  criterio: {
    type: "string",
    enum: ["cercania", "inicio", "regreso", "trayecto"],
    default: "cercania",
    description: "regreso exige una vuelta conocida y trayecto exige ida y vuelta.",
  },
  formato_preferido: string("Prioriza estas etiquetas sin excluir otras versiones.", 64),
  max_ida_min: minutes("Máximo de ida. Requiere ida o trayectos."),
  max_vuelta_min: minutes("Máximo de vuelta. Requiere vuelta o trayectos."),
};
export const tools = [
  [
    "cines_cerca",
    "Busca cines por municipio español o punto de referencia y devuelve enlaces y distancias.",
    place,
  ],
  [
    "buscar_sesiones",
    "Cartelera y pases futuros. Filtra por horario, disponibilidad y formato. Devuelve el total antes de paginar.",
    shows,
  ],
  [
    "get_movie",
    "Obtén la ficha por título completo. Usa año o identificador para descartar homónimos.",
    { pelicula, anio: integer("Año de la película.", 1800, 3000), pelicula_id },
    ["pelicula"],
  ],
  [
    "get_cinema",
    "Identifica un cine por nombre o identificador, consulta sus instalaciones y las versiones anunciadas para el día.",
    { ...place, cine_id, fecha },
  ],
  [
    "get_releases",
    "Lista estrenos con pases en la zona y distingue el estreno oficial de la primera sesión.",
    {
      ...location,
      fecha,
      dias: { ...integer("Días desde la fecha inicial.", 1, 14), default: 7 },
      solo_proximos: flag("Solo películas con fecha oficial posterior a hoy."),
      limite: limit(20),
    },
  ],
  [
    "plan_movie",
    "Recomienda una sesión compatible. Ordena por cercanía, horario, vuelta o trayecto y explica el resultado.",
    { ...planning, limite: limit(3) },
  ],
  [
    "compare_sessions",
    "Compara pases de una fecha. Las diferencias de minutos y kilómetros se calculan respecto al primero.",
    planning,
  ],
  [
    "get_prices",
    "Compara tarifas orientativas de adulto sin descuentos, según las fuentes disponibles. No acredita plazas.",
    { ...place, fecha, cines },
  ],
  [
    "get_ticket_link",
    "Busca una entrada por título completo y pase único. Si recibes títulos sugeridos, confirma la película antes de volver a pedir el enlace. No compra entradas.",
    {
      ...place,
      pelicula: string("Título completo en español u original. Puedes obtenerlo de buscar_sesiones.", 512),
      pelicula_id,
      cine_id,
      fecha,
      hora: hour("Hora de inicio de la sesión."),
      formato,
    },
    ["pelicula"],
  ],
].map(([name, description, properties, required = []]) => ({
  name,
  description,
  inputSchema: { type: "object", properties, required, additionalProperties: false },
  annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true },
}));

// Los campos privados no se admiten en la URL (historial del navegador, registros HTTP).
export const postOnly = new Set(["coords", "ocupado", "agenda", "modo", "trayectos"]);
function parse(field, spec, value, isGet) {
  const fail = () => {
    throw new Invalid("Comprueba el campo " + field + ".");
  };
  if (isGet && spec.type === "array" && typeof value === "string") {
    if (value.startsWith("[")) {
      try {
        value = JSON.parse(value);
      } catch {
        fail();
      }
    } else value = value.split(",");
  }
  if (spec.type === "array") {
    if (!Array.isArray(value) || value.length > spec.maxItems || value.length < (spec.minItems ?? 0)) fail();
    return value.map((v) => parse(field, spec.items, v, isGet));
  }
  if (spec.type === "object") {
    if (!isObject(value)) fail();
    return params(spec, value, isGet);
  }
  if (spec.type === "boolean") {
    if (isGet && (value === "true" || value === "false")) return value === "true";
    if (typeof value !== "boolean") fail();
    return value;
  }
  if (spec.type === "string") {
    if (
      typeof value !== "string" ||
      !value.trim() ||
      value.length > (spec.maxLength ?? 40) ||
      /[\x00-\x1f\x7f-\x9f]/.test(value) ||
      !/[\p{L}\p{Nd}]/u.test(value)
    )
      fail();
    value = value.trim();
    if (spec.enum && !spec.enum.includes(value)) fail();
    if (spec.pattern && !new RegExp(spec.pattern).test(value)) fail();
    return value;
  }
  if (isGet && typeof value === "string" && /^\d{1,16}(\.\d{1,6})?$/.test(value)) value = Number(value);
  if (
    !Number.isFinite(value) ||
    value < spec.minimum ||
    value <= spec.exclusiveMinimum ||
    value > spec.maximum ||
    (spec.type === "integer" && !Number.isSafeInteger(value))
  )
    fail();
  return value;
}
export function params(schema, args, isGet) {
  const result = {};
  for (const [field, value] of Object.entries(args)) {
    if (!Object.hasOwn(schema.properties, field) || (isGet && postOnly.has(field)))
      throw new Invalid("Parámetro no admitido en este canal.");
    if (value !== null) result[field] = parse(field, schema.properties[field], value, isGet);
  }
  for (const field of schema.required) {
    if (!Object.hasOwn(result, field)) throw new Invalid("Falta el parámetro " + field + ".");
  }
  return result;
}
