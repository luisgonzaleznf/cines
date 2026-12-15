// Herramientas de lectura que no requieren identidad ni recursos del usuario.
import { Invalid, isObject, isoDay, key, matchesCinema, screeningKey } from "./consulta.mjs";
import { check, movieDetails, text } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";

const day = 86400000;
function validDate(v) {
  return (
    typeof v === "string" &&
    /^\d{4}-\d\d-\d\d$/.test(v) &&
    Number.isFinite(Date.parse(v)) &&
    isoDay(Date.parse(v)) === v
  );
}
export function selected(c, q) {
  return (
    (!q.cine_id || c.id === q.cine_id) &&
    (!q.recinto_id || q.recinto_id === c.recinto_id) &&
    (!q.cines?.length || q.cines.includes(c.id)) &&
    matchesCinema(c, q.cine)
  );
}
export function parseMovie(d, q) {
  check(isObject(d) && Number.isSafeInteger(d.id) && d.id > 0 && key(text(d.titulo, 512)));
  const year = Number(d.ano || text(d.fecha_estreno).slice(0, 4)),
    mins = Number(d.duracion);
  if (
    ![d.titulo, d.titulo_original].map(key).includes(key(q.pelicula)) ||
    (q.anio && q.anio !== year) ||
    (q.pelicula_id && q.pelicula_id !== d.id)
  )
    throw new Invalid(
      "La ficha devuelta no coincide. Prueba con el título completo, el año o el título original.",
    );
  const film = { fuente: "CarteleraCines.es", pelicula_id: d.id, titulo: text(d.titulo, 512) };
  const original = text(d.titulo_original, 512);
  if (original) film.titulo_original = original;
  if (Number.isInteger(year) && year >= 1800 && year <= 3000) film.anio = year;
  if (Number.isInteger(mins) && mins > 0 && mins <= 1440) film.duracion_min = mins;
  if (validDate(d.fecha_estreno)) film.fecha_estreno = d.fecha_estreno;
  for (const [k, v] of Object.entries({
    pais: d.pais,
    sinopsis: d.sinopsis,
    direccion: d.directores_texto,
    reparto: d.actores_texto,
    generos: d.generos_texto,
    calificacion:
      Number.isSafeInteger(d.calificacion) && d.calificacion >= 0 ? String(d.calificacion) : d.calificacion,
  })) {
    const value = visible(text(v, 16384));
    if (value) film[k] = value;
  }
  return film;
}
export async function movie(q) {
  return parseMovie(await movieDetails(q.pelicula), q);
}

export function through(q) {
  return isoDay(Date.parse(q.date) + (q.dias - 1) * day);
}
export function releases(q, rows, notices) {
  const films = new Map(),
    seen = new Set(),
    last = through(q),
    horas = new Map(),
    primera = new Map();
  for (const r of rows) {
    const date = r.date ?? q.date;
    if (!r.film || !r.title || date < q.date || date > last) continue;
    const k = date + r.hour;
    if (!horas.has(k)) horas.set(k, q.cal.local(date, r.hour));
    const start = horas.get(k);
    if (start === null || start < q.now) continue;
    const token = screeningKey(r, start);
    if (seen.has(token)) continue;
    seen.add(token);
    const film = films.get(r.film) ?? {
      pelicula_id: r.film,
      titulo: r.title,
      estado: "sin_fecha",
      primera_sesion: q.cal.stamp(start),
      sesiones: 0,
      cines: [],
    };
    if (film.fecha_estreno !== r.release && validDate(r.release)) {
      film.fecha_estreno = r.release;
      film.estado = r.release > q.cal.today ? "proximo" : "en_cartelera";
    }
    if (start < (primera.get(r.film) ?? Infinity)) {
      primera.set(r.film, start);
      film.primera_sesion = q.cal.stamp(start);
    }
    film.sesiones++;
    if (!film.cines.includes(r.id)) film.cines.push(r.id);
    films.set(r.film, film);
  }
  const items = [...films.values()].filter((f) => !q.solo_proximos || f.estado === "proximo");
  for (const f of items) f.cines.sort((a, b) => a - b);
  items.sort(
    (a, b) =>
      Date.parse(a.primera_sesion) - Date.parse(b.primera_sesion) ||
      a.titulo.localeCompare(b.titulo, "es") ||
      a.pelicula_id - b.pelicula_id,
  );
  notices.push(
    "Solo estrenos etiquetados con pases publicados en la zona. Un preestreno puede preceder a la fecha oficial.",
  );
  return {
    zona: q.cal.zone,
    desde: q.date,
    hasta: last,
    peliculas: items.slice(0, q.limite),
    total_encontrado: items.length,
  };
}

export function ticket(result, notices) {
  const { total_encontrado, sesiones } = result;
  const out = {
    total_encontrado,
    estado: "sin_sesiones",
    sesiones: sesiones.slice(0, 10).map(({ entrada, ...row }) => row),
  };
  if (total_encontrado > 1) {
    out.estado = "varias_sesiones";
    notices.push("Elige un cine, hora y versión antes de pedir el enlace. Se muestran hasta diez opciones.");
  } else if (total_encontrado === 1) {
    const s = sesiones[0];
    if (s.entrada && !s.sin_confirmar && !s.posible_duplicado) {
      out.entrada = s.entrada;
      out.estado = "disponible";
    } else {
      out.estado = "sin_enlace";
      notices.push("No hay un enlace de venta verificado para este pase. Consulta la web del cine.");
    }
  } else if (result.titulos_sugeridos?.length) {
    out.titulos_sugeridos = result.titulos_sugeridos;
    notices.push(
      "Hay coincidencias parciales. Confirma la película y vuelve a pedir la entrada con el título completo.",
    );
  } else {
    notices.push(
      "No hay coincidencias exactas con esos filtros. Comprueba el título completo, el cine y la hora en buscar_sesiones.",
    );
  }
  return out;
}
