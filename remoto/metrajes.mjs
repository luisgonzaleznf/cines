// Referencias fechadas para el cálculo de la vuelta. Una lectura directa del
// exhibidor tiene prioridad. Las referencias no añaden sesiones ni entradas.
import { data, key } from "./consulta.mjs";

export function reconcileLengths(rows, cinemas, day) {
  const { checked, until, sites } = data.cinemaLengths;
  if (day < checked || day > until) return;
  const selected = new Map();
  for (const c of cinemas) {
    const site = sites[c.id];
    if (
      site &&
      day >= (site.checked ?? checked) &&
      key(c.nombre) === key(site.name) &&
      key(c.localidad_nombre) === key(site.city)
    )
      selected.set(c.id, site);
  }
  if (!selected.size) return;
  for (let i = 0; i < rows.length; i++) {
    const row = rows[i];
    const site = selected.get(row.id);
    if (
      !site ||
      (row.date ?? day) !== day ||
      row.duration_source ||
      row.after_note ||
      row.cycle ||
      !row.minutes
    )
      continue;
    const film = site.films[row.film];
    if (!film || key(row.title) !== key(film.title)) continue;
    if (!row.durations && film.minutes === row.minutes) continue;
    const provider = row.minutes_from_guide || row.slug ? "Tu Cine" : "CarteleraCines.es";
    const values = row.durations || { [provider]: row.minutes };
    rows[i] = {
      ...row,
      durations: { ...values, Cine: film.minutes },
      minutes: Math.max(film.minutes, ...Object.values(values)),
      cinema_minutes_source: film.source ?? site.source,
      cinema_minutes_date: site.checked ?? checked,
    };
  }
}
