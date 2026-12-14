import test from "node:test";
import assert from "node:assert/strict";
import { calendar, sessions, validate } from "./consulta.mjs";
import { filmoteca, parseFilmoteca, parseFilmotecaDetails } from "./filmoteca.mjs";

// Horarios ficticios. Las pruebas no dependen de la cartelera vigente.
const now = Date.parse("2027-01-18T10:00:00Z");
const q = { date: "2027-01-19", cal: calendar("50", now) };
const root = "https://filmotecazaragoza.com/",
  home = root + "programacion/",
  url = root + "scrooged/";
const site = {
  id: 2000000002,
  recinto_id: "es-zaragoza-filmoteca",
  adaptador: "filmoteca",
  nombre: "Filmoteca de Zaragoza",
  localidad_nombre: "Zaragoza",
  url_cartelera: home,
  distancia_km: 1.2,
};
const time = "Martes 19 enero 2027 | 17:00h";
const place = `<span class="elementor-icon-list-text">Palacio de los Morlanes.<br>
Plaza San Carlos, 4.<br>50001 Zaragoza</span>`;
const head = `<title>Toda la programación de la Filmoteca de Zaragoza</title>
<link rel="canonical" href="${home}">${place}`;
function card(title = "Scrooged", post = "24297", link = url, label = time, cycle = "", poster = "Cartel") {
  return `<article class="elementor-post post-${post} status-publish category-film-actual ${cycle}">
  <a class="elementor-post__thumbnail__link" href="${link}"><img alt="${poster}"></a>
  <h2 class="elementor-post__title"><a href="${link}">${title}</a></h2>
  <div class="elementor-post__excerpt"><p>${label}</p></div></article>`;
}
function detail(
  title = "Scrooged",
  post = "24297",
  link = url,
  label = time,
  director = "Richard Donner, 1988",
) {
  return `<title>${title}</title><link rel="canonical" href="${link}">
  <meta property="og:description" content="${label}"><body class="single-post postid-${post}">
  <div class="elementor-widget-container">Próximas sesiones</div>
  <div class="elementor-widget-container">${label}</div>
  <h1 class="elementor-heading-title">${title}</h1>
  <h2 class="elementor-heading-title">${director}</h2><p>Inglés (VOSE). 93 min.</p>
  <p>Films del ciclo</p><p>${time}</p>${place}</body>`;
}

test("Una portada, ninguna charla y un solo pase con los dos títulos", async (t) => {
  const talk = card(
    "Encuentro",
    "51",
    root + "encuentro/",
    "Lunes 18 enero 2027 | 17:00h",
    "category-navidades-de-cine",
    "Navidades de Cine",
  );
  const archive = card().replace("category-film-actual", "category-film-pasado");
  const upcoming = card("Mañana", "52", root + "manana/", "Miércoles 20 enero 2027 | 18:00h");
  const index = head + talk + archive + card() + card("Los fantasmas atacan al jefe") + upcoming;
  const pages = new Map([
    [home, index],
    [url, detail()],
  ]);
  const requests = [],
    cache = new Map(),
    notices = [];
  t.mock.method(globalThis, "fetch", async (address, init) => {
    requests.push(address);
    assert.equal(init.redirect, "manual");
    assert(pages.has(address));
    return new Response(pages.get(address), { headers: { "Content-Type": "text/html" } });
  });
  const cached = async (key, ttl, load) => {
    if (!cache.has(key)) cache.set(key, await load());
    return cache.get(key);
  };
  assert.deepEqual(await filmoteca(site, { ...q, date: q.cal.today }, cached, notices), []);
  assert.match(notices[0], /Sin proyecciones/);
  const rows = await filmoteca(site, q, cached, notices);
  assert.equal(rows.length, 1);
  const [row] = rows;
  assert.deepEqual(
    [row.id, row.title, row.original, row.film, row.year],
    [site.id, "Los fantasmas atacan al jefe", "Scrooged", 8153725305290463, 1988],
  );
  assert.deepEqual([row.date, row.hour, row.minutes, row.version], [q.date, "17:00", 93, "VOSE"]);
  assert.deepEqual([row.source, row.film_page, row.duration_source], [home, url, url]);
  assert(!row.ticket);
  assert.match(notices.join(" "), /Ayuntamiento de Zaragoza/);
  for (const pelicula of ["Scrooge", "fantasmas", "Otra película"]) {
    const filter = validate("buscar_sesiones", { ciudad: "Zaragoza", fecha: q.date, pelicula }, false, now);
    const result = sessions(filter, await filmoteca(site, filter, cached, []), [site], []);
    assert.equal(result.sesiones.length, pelicula === "Otra película" ? 0 : 1);
  }
  assert.deepEqual(requests, [home, url]);
});

test("La segunda traducción exige ID, título, URL, dirección y año", async () => {
  const args = ["Edward Scissorhands", "24305", root + "edward-scissorhands/"];
  const [item] = parseFilmoteca(head + card(...args), q);
  const html = detail(...args, time, "Tim Burton, 1990");
  assert.equal((await parseFilmotecaDetails(html, item, q)).title, "Eduardo Manostijeras");
  for (const [a, b] of [
    ["1990", "1991"],
    ["Tim Burton", "Otros"],
    ["24305", "24306"],
    ["edward-scissorhands/", "otra/"],
    ["Edward Scissorhands", "Edward"],
  ]) {
    const [other] = parseFilmoteca(head + card(...args).replaceAll(a, b), q);
    const row = await parseFilmotecaDetails(html.replaceAll(a, b), other, q);
    assert.notEqual(row.title, "Eduardo Manostijeras");
  }
});

test("Una ficha ajena o la hora de otro filme del ciclo no confirma el pase", async () => {
  const [item] = parseFilmoteca(head + card(), q);
  for (const html of [
    detail("Scrooged", "9"),
    detail("Otra"),
    detail("Scrooged", "24297", root + "otra/"),
    detail("Scrooged", "24297", url, "Miércoles 20 enero 2027 | 17:00h"),
    detail().replace("17:00h", "19:00h"),
    detail().replace("50001", "50002"),
    detail().replace("Próximas sesiones", "Films del ciclo"),
    detail().replace(">" + time + "</div>", ">Sin fecha</div>"),
  ])
    await assert.rejects(parseFilmotecaDetails(html, item, q));
});

test("Solo fuentes cerradas, fechas reales y programación vigente", async () => {
  for (const link of [
    "https://example.org/a/",
    root + "hola/?id=1",
    root + "../otra/",
    root + "x".repeat(161) + "/",
    home,
  ])
    assert.throws(() => parseFilmoteca(head + card("Scrooged", "24297", link), q));
  for (const label of [
    "Lunes 19 enero 2027 | 17:00h",
    "Martes 19 | 17:00h",
    time.replace("17:", "27:"),
    "Miércoles 31 febrero 2027 | 17:00h",
  ])
    assert.throws(() => parseFilmoteca(head + card("Scrooged", "24297", url, label), q));
  for (const old of ["50001", home, "Filmoteca de Zaragoza"])
    assert.throws(() => parseFilmoteca(head.replace(old, "otra") + card(), q));
  assert.deepEqual(
    parseFilmoteca(head + card(), { cal: calendar("50", Date.parse("2027-01-20T12:00:00Z")) }),
    [],
  );
  for (const bad of [
    { id: 1 },
    { recinto_id: "otro" },
    { adaptador: "otro" },
    { nombre: "Otra" },
    { url_cartelera: root },
  ])
    await assert.rejects(filmoteca({ ...site, ...bad }, q, async () => [], []));
});

test("No se inventan versiones ni proyecciones de fragmentos", async () => {
  const [item] = parseFilmoteca(head + card(), q);
  const row = await parseFilmotecaDetails(detail().replace("(VOSE)", ""), item, q);
  assert.equal(row.version, "");
  assert.equal(
    await parseFilmotecaDetails(
      detail().replace("Richard Donner, 1988", "Encuentro con fragmentos"),
      item,
      q,
    ),
    null,
  );
  for (const value of ["Programa de cortos", "100 y 80 min.", "2000 min.", "A confirmar"])
    assert.equal(await parseFilmotecaDetails(detail().replace("93 min.", value), item, q), null);
});

test("Dos películas a la misma hora se conservan por separado", () => {
  const other = card("Otro filme", "510", root + "otro-filme/");
  assert.equal(parseFilmoteca(head + card() + other, q).length, 2);
  assert.throws(() => parseFilmoteca(head + card() + card("Scrooged", "24297", root + "otro/"), q));
});
