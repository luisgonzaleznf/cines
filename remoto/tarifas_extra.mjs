// Tarifas de adulto. Sin red ni dependencia de los módulos de descarga.
import { key } from "./consulta.mjs";

const venues = new Map([
  [4593, ["Neocine Premium Myrtea", "Murcia", "https://www.neocine.es/cine/5/premium-myrtea", "NEOCINE"]],
  [
    17097802,
    [
      "Golem Yamaguchi",
      "Pamplona",
      "https://www.golem.es/golem/golem-yamaguchi",
      "Cartelera golem yamaguchi",
    ],
  ],
  [
    706,
    [
      "Cines Axion Córdoba",
      "Córdoba",
      "https://cordoba.cinesaxion.com/index?pag=promociones",
      "Córdoba | Cines Axion",
    ],
  ],
  [
    16746220,
    [
      "Numax",
      "Santiago de Compostela",
      "https://www.numax.org/info/informacion-xeral?locale=es",
      "Información general - NUMAX",
    ],
  ],
  [689, ["Cines Cristal", "Lugo", "https://www.cristalcines.com/footer/entradas", "Cristal Cines Lugo"]],
  [16940461, ["Cines 7 Infantes", "Logroño", "https://www.cines7infantes.com/precios", "Precios"]],
]);
export const extraUrls = Object.freeze([...venues.values()].map((row) => row[2]));
const [myrtea, golem, axion, numax, cristal, infantes] = extraUrls;

export function source(cinema) {
  if (typeof cinema?.nombre !== "string" || typeof cinema.localidad_nombre !== "string") return "";
  const row = venues.get(cinema.id);
  return row && key(cinema.nombre) === key(row[0]) && key(cinema.localidad_nombre) === key(row[1])
    ? row[2]
    : "";
}
function check(ok) {
  if (!ok) throw new Error("No se pudo identificar la tarifa y sus condiciones.");
}
const entities = {
  euro: "€",
  nbsp: " ",
  amp: "&",
  aacute: "á",
  eacute: "é",
  iacute: "í",
  oacute: "ó",
  uacute: "ú",
  ntilde: "ñ",
  bull: "•",
  rarr: "→",
};
function text(html) {
  return html
    .replace(/<[^>]*>/g, " ")
    .replace(/&(#x[\da-f]+|#\d+|[a-z]+);/gi, (original, entity) => {
      if (entity.startsWith("#")) {
        const n = entity[1].toLowerCase() === "x" ? parseInt(entity.slice(2), 16) : Number(entity.slice(1));
        return n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : original;
      }
      const value = entities[entity.toLowerCase()];
      return typeof value === "string"
        ? entity[0] === entity[0].toUpperCase()
          ? value.toUpperCase()
          : value
        : original;
    })
    .replace(/\s+/g, " ")
    .trim();
}
function block(page, start, end) {
  const parts = page.split(start);
  check(parts.length === 2);
  const position = parts[1].indexOf(end);
  check(position > 0 && position < 3000);
  return parts[1].slice(0, position).trim();
}
function rates(s, n) {
  const parts = s.split(/([1-9]\d?(?:[,.]\d{1,2})?)\s*€/);
  check(parts.length === n * 2 + 1 && s.split("€").length === n + 1);
  return [
    parts.filter((_, i) => i % 2 === 0).map((v) => v.trim()),
    parts.filter((_, i) => i % 2).map((v) => Number(v.replace(",", "."))),
  ];
}
const euros = (n) => n.toFixed(2).replace(/\.00$/, "").replace(".", ",") + " €";

export function parse(url, html, date) {
  const row = [...venues.values()].find((r) => r[2] === url);
  check(row && typeof html === "string" && html.length > 0 && html.length <= 512 * 1024);
  check(typeof date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(date) && !date.startsWith("0000"));
  const day = new Date(date);
  check(Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === date);
  const wd = (day.getUTCDay() + 6) % 7;
  const raw = html.replace(
    /<!--[\s\S]*?-->|<(script|style|noscript|template)\b[^>]*>[\s\S]*?<\/\1\s*>/gi,
    " ",
  );
  const titles = [...raw.matchAll(/<title\b[^>]*>([\s\S]*?)<\/title>/gi)].map((m) => text(m[1]));
  check(titles.length === (url === infantes ? 2 : 1) && titles[0] === row[3]);
  if (url === infantes) check(titles[1] === "Precios - Cines 7infantes");
  const page = text(raw);
  let value, note;
  const extra = {};
  if (url === myrtea) {
    check(page.includes("NEOCINE PREMIUM MYRTEA") && page.includes("MURCIA"));
    const [l, p] = rates(block(page, "PRECIOS:", "PRECIOS 3D (Gafa incluida):"), 6);
    check(
      l[0] === "Lunes, Martes, Jueves y Viernes:" &&
        l[1].startsWith("Lunes, Martes, Jueves y Viernes (no festivos) con Carnet Joven"),
    );
    check(l[2] === "Descuento diario La Verdad:" && l[3] === "Miércoles día del espectador (no festivo):");
    check(
      l[4].startsWith("Jueves (no festivos) con tarjeta de fidelización") &&
        l[5] === "Sábados, Domingos y festivos:" &&
        !l[6],
    );
    value = wd === 2 ? p[3] : wd > 4 ? p[5] : p[0];
    extra.euros_festivo = p[5];
    note =
      "Tarifa 2D de Myrtea. Miércoles no festivos, día del espectador. Se excluyen 3D, carnés y promociones.";
  } else if (url === golem) {
    check(page.includes("Plaza Yamaguchi, 9 31008 Pamplona"));
    const [l, p] = rates(block(page, "Entrada :", "Carnet Joven:"), 2);
    check(
      !l[0] &&
        !l[2] &&
        l[1].replace("míercoles", "miércoles") ===
          "Lunes y miércoles • Día del espectador (excepto festivo):",
    );
    value = wd === 0 || wd === 2 ? p[1] : p[0];
    note =
      "Entrada general de Golem Yamaguchi. Lunes y miércoles no festivos, día del espectador. Sin carné joven. Festivos sin confirmar.";
  } else if (url === axion) {
    const [l, p] = rates(block(page, "PROMOCIONES Tarifas", "#titulo-2#"), 6);
    check(
      l[0] === "Tarifa ordinaria en taquilla o web" && l[1].startsWith("Tarifa reducida en taquilla o web:"),
    );
    check(
      l[2] === "Matinales sábado y domingo:" &&
        l[3] === "web -" &&
        l[4] === "taquilla Miércoles día del espectador:",
    );
    check(l[5] === "(Excepto festivos) Suplemento alquiler de gafas 3D:" && !l[6]);
    value = wd === 2 ? p[4] : p[0];
    extra.suplemento_gafas_3d_euros = p[5];
    note =
      "Tarifa ordinaria de taquilla o web. Miércoles no festivos, día del espectador. Matinales de sábado y domingo, " +
      euros(p[3]) +
      " en taquilla y " +
      euros(p[2]) +
      " en web. Gafas 3D aparte. Festivos sin confirmar.";
  } else if (url === numax) {
    check(page.includes("15702 Santiago de Compostela"));
    const [l, p] = rates(block(page, "Precio del cine", "NUMAX, S. Coop. Galega"), 6);
    check(
      l[0] === "Personas abonadas:" &&
        l[1] === "Cualquier día de la semana a cualquier hora. Entrada reducida de lunes a jueves:",
    );
    check(
      l[2].startsWith("Hasta las 17h para todas las personas. A cualquier hora para:") &&
        l[2].endsWith("Viernes a domingo, festivos o vísperas de festivos antes de las 17h:"),
    );
    check(
      l[3] ===
        "Para todas las personas. Entrada reducida de viernes a domingo, festivos y vísperas de festivos después de las 17h:",
    );
    check(l[4].startsWith("Para personas ") && l[4].endsWith("Entrada general de lunes a jueves:"));
    check(
      l[5] === "Después de las 17h. Entrada general de fin de semana:" &&
        l[6] === "De viernes a domingo, festivos y vísperas de festivos.",
    );
    value = wd < 4 ? p[4] : p[5];
    extra.euros_festivo = p[5];
    note =
      "Entrada general después de las 17 h. De lunes a jueves hasta las 17 h, " +
      euros(p[1]) +
      ". De viernes a domingo, festivos y vísperas antes de las 17 h, " +
      euros(p[2]) +
      ". En vísperas rige la tarifa de festivo. Confirma la sesión de las 17 h.";
  } else if (url === cristal) {
    const [l, p] = rates(block(page, "Tabla de precios", "→ Comprar entradas"), 4);
    check(
      l[0] === "Entrada Normal" &&
        l[1].startsWith("Entrada Reducida *") &&
        l[2].startsWith("Tarjeta Cristal Gold Fidelity *"),
    );
    check(l[3] === "Día del espectador Miércoles no festivos" && !l[4]);
    value = wd === 2 ? p[3] : p[0];
    note =
      "Entrada normal de Cristal Cines. Miércoles no festivos, día del espectador. Sin tarjeta ni descuentos. Festivos sin confirmar.";
  } else {
    check(page.includes("Cines 7 Infantes.") && page.includes("Logroño"));
    const [l, p] = rates(block(page, "Cines 7 Infantes.", "Contacto Síguenos"), 3);
    check(
      l[0] === "Entrada Estándar" &&
        l[1] ===
          "Tarifa General Acceso a cualquier sesión de lunes a domingo (excepto promociones especiales). Popular Reducida",
    );
    check(l[2].startsWith("Descuento aplicado ") && l[2].endsWith(" Día Especial"));
    check(
      l[3] ===
        "Tarifa Única Válido para los siguientes días (no festivos): Martes Miércoles Club 7 Infantes También disponible los Jueves para socios.",
    );
    value = wd === 1 || wd === 2 ? p[2] : p[0];
    note =
      "Entrada estándar de 7 Infantes. Martes y miércoles no festivos, precio especial. Los jueves solo se aplica a socios. Festivos sin confirmar.";
  }
  return { euros_no_festivo: value, condiciones: note, ...extra };
}
