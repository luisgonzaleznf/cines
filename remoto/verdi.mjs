// Solo contrastes con ficha inequívoca. Nunca se trasladan enlaces de venta de otra sesión.
import { key } from "./consulta.mjs";
import { check, page } from "./fuentes.mjs";
import { visible } from "./exhibidores.mjs";

const lookups = [
  { film: 9935, title: "La bola negra", year: 2026, url: "https://madrid.cines-verdi.com/la-bola-negra" },
  {
    film: 11128,
    title: "Dune: Parte Tres",
    year: 2026,
    url: "https://madrid.cines-verdi.com/dune-parte-tres",
  },
];
const months = "ene feb mar abr may jun jul ago sep oct nov dic".split(" ");
const weekdays = "domingo lunes martes miercoles jueves viernes sabado".split(" ");

export function parseVerdi(html, profile) {
  check(
    html.includes('property="og:site_name" content="Cinemes Verdi Madrid"') &&
      html.includes('property="og:url" content="' + profile.url + '"') &&
      html.includes("<dt>Año</dt><dd>" + profile.year + "</dd>") &&
      key(visible(html.match(/<h1>([^<]+)<\/h1>/)?.[1])) === key(profile.title),
  );
  const minutes = Number(html.match(/<dt>Duración<\/dt><dd>([1-9]\d{0,2}) min\.<\/dd>/)?.[1]);
  check(minutes > 0);
  const blocks = [...html.matchAll(/<section class="performances-vert"[^>]*>([\s\S]*?)<\/section>/g)];
  check(blocks.length === 1);
  const days = blocks[0][1].split("<div><time><span>");
  check(days.shift().trim() === "" && days.length > 0);
  const rows = [];
  for (const block of days) {
    const head =
      /^([^<]+)<\/span><strong>(\d\d?) ([^<]+)<\/strong><small>(\d{4})<\/small><\/time><\/div><div>/.exec(
        block,
      );
    check(head);
    const month = months.indexOf(key(head[3])) + 1;
    const date = [head[4], String(month).padStart(2, "0"), head[2].padStart(2, "0")].join("-");
    const dt = new Date(date);
    check(month > 0 && dt.toISOString().slice(0, 10) === date && key(head[1]) === weekdays[dt.getUTCDay()]);
    const anchors = [
      ...block.matchAll(
        /<a href="https:\/\/verdimadrid\.admit-one\.eu\/seats\/\d+\/"[^>]+x-show="!isPast\(&#039;(\d{14})&#039;\)"[^>]*><time>((?:[01]\d|2[0-3]):[0-5]\d)<\/time><small>([^<]+)<\/small><\/a>/g,
      ),
    ];
    check(anchors.length > 0 && anchors.length === block.split("<a ").length - 1);
    for (const [, stamp, hour, label] of anchors) {
      check(stamp === date.replaceAll("-", "") + hour.replace(":", "") + "00");
      const tag = key(label);
      check(["v o sub castellano", "v o sub ingles"].includes(tag));
      rows.push({
        date,
        hour,
        minutes,
        version: tag === "v o sub castellano" ? "V.O.S.E." : "V.O. SUB. INGLÉS",
      });
    }
  }
  return { rows, checked: new Date().toISOString() };
}

export async function verdi(rows, cinemas, q, cached, notices) {
  if (
    !cinemas.some(
      (c) =>
        c.id === 16988770 &&
        c.codigo_postal === "28015" &&
        key(c.nombre) === "cines verdi madrid" &&
        key(c.direccion) === "bravo murillo 28" &&
        key(c.localidad_nombre) === "madrid",
    )
  )
    return false;
  let applied = false;
  await Promise.all(
    lookups.map(async (profile) => {
      const candidates = rows.filter(
        (r) =>
          r.id === 16988770 &&
          r.film === profile.film &&
          key(r.title) === key(profile.title) &&
          (!r.year || r.year === profile.year),
      );
      if (candidates.length !== 1) return;
      const original = candidates[0];
      const index = rows.indexOf(original);
      try {
        const data = await cached("verdi-" + profile.film, 900, async () =>
          parseVerdi(await page(profile.url), profile),
        );
        const match = data.rows.filter((s) => s.date === q.date);
        check(match.length === 1);
        const item = { ...original, ...match[0], source: profile.url, checked: data.checked };
        if (item.hour !== original.hour || key(item.version) !== key(original.version)) {
          delete item.ticket;
          delete item.room;
        }
        if (item.hour !== original.hour)
          notices.push(
            "Para " + item.title + " en Verdi Madrid prevalece la hora publicada por el cine. " + profile.url,
          );
        rows[index] = item;
        applied = true;
      } catch {
        rows[index] = { ...original, unverified: true };
        notices.push(
          "Confirma el horario de " + original.title + " directamente en Verdi Madrid. " + profile.url,
        );
      }
    }),
  );
  return applied;
}
