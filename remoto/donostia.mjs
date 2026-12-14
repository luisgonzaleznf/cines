// Agenda pública de Kulturklik para el Teatro Principal de Donostia.
import { isObject, key } from "./consulta.mjs";
import { check, digest, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";

const home = "https://www.donostiakultura.eus/es/visitanos/teatros-salas/teatro-principal";
const api = "https://api.euskadi.eus/culture/events/v1.0/events/";
const notice =
  "Agenda Kulturklik del Gobierno Vasco (Open Data Euskadi, " +
  api +
  "). " +
  "CINES selecciona proyecciones por sala, día y hora. Cada programa doble cuenta como una sesión.";
const place = "teatro principal de donostia antzoki zaharra";
const limit = 4,
  size = 20;
const eventPage = /^https:\/\/www\.donostiakultura\.eus\/es\/agenda\/[a-z0-9]+(?:-[a-z0-9]+)*\/?$/;
const cancelled = /\b(?:cancelad[ao]|aplazad[ao]|suspendid[ao]|anulad[ao]|bertan behera)\b/;
const label = (value) => (typeof value === "string" ? key(value) : "");

function url(date, number) {
  const [year, month, day] = date.split("-").map(Number);
  return (
    api +
    "byDate/" +
    [year, month, day].join("/") +
    "/byMunicipality/20/82" +
    (number > 1 ? "?_page=" + number : "")
  );
}

async function screening(event, q) {
  const stamp = q.date + "T00:00:00Z";
  const hour = event.openingHoursEs,
    link = event.sourceUrlEs;
  if (
    event.type !== 9 ||
    label(event.typeEs) !== "cine y audiovisuales" ||
    event.provinceNoraCode !== "20" ||
    event.municipalityNoraCode !== "82" ||
    label(event.municipalityEs) !== "donostia san sebastian" ||
    label(event.establishmentEs) !== place ||
    (Object.hasOwn(event, "urlNameEs") && label(event.urlNameEs) !== place) ||
    event.urlEventEs !== home ||
    label(event.sourceNameEs) !== "donostia kultura" ||
    typeof link !== "string" ||
    link.length > 240 ||
    !eventPage.test(link) ||
    typeof event.id !== "string" ||
    !/^\d{16}$/.test(event.id) ||
    event.startDate !== stamp ||
    event.endDate !== stamp ||
    typeof hour !== "string" ||
    !/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(hour) ||
    (Object.hasOwn(event, "openingHoursEu") && event.openingHoursEu !== hour)
  )
    return null;
  if (typeof event.nameEs !== "string" || /[<>]/.test(event.nameEs)) return null;
  const title = visible(event.nameEs);
  if (
    !key(title) ||
    title.length > 512 ||
    /[<>\x00-\x1f\x7f]/.test(title) ||
    cancelled.test(key(title)) ||
    cancelled.test(label(event.nameEu))
  )
    return null;
  check(q.cal.local(q.date, hour) !== null);
  const code = await digest("donostia-principal:" + event.id);
  // El idioma del acto no identifica la versión de la película. El enlace de compra puede
  // apuntar a la misma ficha informativa del organizador.
  return {
    film: 8000000000000000 + parseInt(code.slice(0, 12), 16),
    title,
    date: q.date,
    hour,
    version: "",
    minutes: 0,
    source: home,
    film_page: link,
  };
}

export async function parseDonostia(data, q, number, expected) {
  check(isObject(data));
  const { totalItems: count, totalPages: pages, currentPage: current, items } = data;
  check(
    [count, pages, current].every(Number.isSafeInteger) &&
      count >= 0 &&
      (pages === Math.ceil(count / size) || (count === 0 && pages === 1)) &&
      current === number &&
      current >= 1 &&
      current <= Math.max(1, pages) &&
      (!expected || (count === expected.count && pages === expected.pages)) &&
      Array.isArray(items) &&
      items.length === Math.min(size, count - (number - 1) * size) &&
      items.every(isObject),
  );
  return {
    count,
    pages,
    rows: (await Promise.all(items.map((event) => screening(event, q)))).filter(Boolean),
  };
}

async function agenda(q, cached) {
  const rows = new Map(),
    conflicts = new Set(),
    notices = [];
  let expected, quota;
  for (let i = 1; i <= limit; i++) {
    try {
      // Compartir una única clave de fecha y contar cada petición adicional al origen.
      if (i > 1) cached.extra?.(1);
      expected = await parseDonostia(await page(url(q.date, i)), q, i, expected);
    } catch (error) {
      if (i === 1) throw error;
      notices.push(
        "Agenda incompleta del Teatro Principal de Donostia. No se pudo verificar " +
          "la página " +
          i +
          " de Kulturklik. " +
          url(q.date, 1),
      );
      if (error.quota) quota = error;
      break;
    }
    for (const row of expected.rows) {
      const previous = rows.get(row.film);
      if (
        previous &&
        (previous.hour !== row.hour || previous.title !== row.title || previous.film_page !== row.film_page)
      )
        conflicts.add(row.film);
      rows.set(row.film, row);
    }
    if (i >= expected.pages) break;
    if (i === limit)
      notices.push(
        "Agenda incompleta del Teatro Principal de Donostia. Se han comprobado " +
          limit +
          " de " +
          expected.pages +
          " páginas de Kulturklik. " +
          url(q.date, 1),
      );
  }
  if (conflicts.size) notices.push("Se omitieron eventos contradictorios del Teatro Principal de Donostia.");
  for (const id of conflicts) rows.delete(id);
  const result = { rows: [...rows.values()], notices, checked: new Date().toISOString() };
  // Un presupuesto escaso de esta consulta no debe dejar la agenda truncada en la caché común.
  if (quota) {
    quota.partialAgenda = result;
    throw quota;
  }
  return result;
}

export async function donostia(site, q, cached, notices) {
  check(
    site.id === 2000000004 &&
      site.recinto_id === "es-donostia-principal" &&
      site.adaptador === "donostia" &&
      key(site.nombre) === "teatro principal de donostia" &&
      site.url_cartelera === home,
  );
  check(q.date >= q.cal.today && q.date <= q.cal.plus(13) && q.cal.local(q.date, "12:00") !== null);
  let result;
  try {
    result = await cached("donostia-principal-" + q.date, 900, () => agenda(q, cached));
  } catch (error) {
    if (!error.quota || !error.partialAgenda) throw error;
    result = error.partialAgenda;
  }
  notices.push(notice, ...result.notices);
  if (!result.rows.length)
    notices.push(
      "Sin proyecciones verificadas en el Teatro Principal de Donostia para el " + q.date + ". " + home,
    );
  return result.rows.map((row) => ({ ...row, id: site.id, checked: result.checked }));
}
