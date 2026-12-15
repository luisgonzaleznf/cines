import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";
import worker from "./worker.mjs";
import { catalog, copyScript, GUIDE, install } from "./guia.mjs";
import { validate, tools } from "./consulta.mjs";
const origin = "https://cines.invalid";
const limit = { limit: async () => ({ success: true }) };
const env = { LECTURAS: limit, CONSULTAS: limit };
const request = (path, opts = {}) => worker.fetch(new Request(origin + path, opts), env, {});
test("Instinct recibe instrucciones para no perder sesiones si cambia la cartelera al paginar", async () => {
  const markdown = await (await request("/developers/instinct.md")).text();
  assert.match(markdown, /Si cambia total_encontrado.*inicio=0/);
  assert.match(markdown, /sin_confirmar/);
  assert.match(markdown, /formato=SUB%20ESP/);
  assert.match(markdown, /SUB ESP por sí solo no confirma el audio original/);
  assert.match(markdown, /No extrapoles horarios de otros días/);
  assert.match(markdown, /titulos_sugeridos.*sin_sesiones.*sin_enlace/);
  assert.match(markdown, /Título completo en español u original/);
});
test("la guía conserva los enlaces y los comandos sin JavaScript y carga el script con la política original", async () => {
  const page = await request(GUIDE);
  const html = await page.text();
  assert.match(page.headers.get("content-security-policy"), /script-src 'self';/);
  assert.deepEqual(html.match(/<script[^>]*>/g), ['<script src="/copiar.js" defer>']);
  const script = await request("/copiar.js");
  assert.match(script.headers.get("content-type"), /^text\/javascript/);
  assert.equal(await script.text(), copyScript);
  assert.match(html, /href="#tools"/);
  assert.match(html, /id="tools"/);
  for (const { title, path, query } of catalog) {
    const url = (path + "?" + query).replaceAll("&", "&amp;");
    assert(html.includes('aria-label="Ver ejemplo de ' + title + '" href="' + url + '"'));
  }
  for (const [i, command] of Object.values(install(origin)).entries()) {
    assert(html.includes('<code id="cmd' + i + '">' + command + "</code>"));
    assert(html.includes("#a" + i + ":checked~.box #cmd" + i));
  }
  const readme = readFileSync(new URL("../README.md", import.meta.url), "utf8");
  const prompt = readme.match(/^Cuando te pregunte por cine en España,.*$/m)[0];
  assert.equal(install(new URL(prompt.match(/https:\/\/\S+/)[0]).origin).Instinct, prompt);
  assert.match(html, /prefers-reduced-motion:reduce/);
  assert.match(html, /\(hover:hover\) and \(pointer:fine\)/);
  assert.doesNotMatch(html, /transition:\s*all\b|scroll-behavior:\s*smooth/);
});

test("copiar usa el cliente activo, descarta respuestas tardías y selecciona el texto si falla el permiso", async () => {
  const fields = Object.values(install(origin)).map((textContent) => ({ textContent }));
  const button = { dataset: {}, hidden: true, addEventListener: (_, fn) => (button.click = fn) };
  const status = {};
  const timers = new Set();
  const pending = [];
  let active = 0,
    selected;
  const clients = {
    classList: { contains: () => false },
    querySelector: (selector) =>
      ({
        "input:checked": { getAttribute: () => active },
        button,
        "[role=status]": status,
      })[selector],
    querySelectorAll: () => fields,
    addEventListener: (_, fn) => (clients.change = fn),
  };
  const main = { querySelector: () => clients };
  runInNewContext(copyScript, {
    document: {
      querySelector: () => main,
      getElementById: (i) => fields[i],
      addEventListener() {},
      createRange: () => ({ selectNodeContents: (field) => (selected = field) }),
    },
    window: {
      matchMedia: () => ({}),
      getSelection: () => ({ removeAllRanges() {}, addRange() {} }),
    },
    HTMLElement: class {},
    navigator: {
      clipboard: {
        writeText: (text) => new Promise((resolve, reject) => pending.push({ text, resolve, reject })),
      },
    },
    setTimeout: (callback) => {
      timers.add(callback);
      return callback;
    },
    clearTimeout: (callback) => timers.delete(callback),
  });
  assert.equal(button.hidden, false);
  const old = button.click();
  active = 3;
  clients.change();
  assert.deepEqual(
    fields.map((field) => field.inert),
    [true, true, true, false],
  );
  const current = button.click();
  assert.equal(pending[1].text, install(origin).Instinct);
  pending[1].resolve();
  await current;
  pending[0].reject();
  await old;
  assert.equal(status.textContent, "Copiado");
  assert.equal(selected, undefined);
  assert.equal(timers.size, 1);
  const denied = button.click();
  pending[2].reject();
  await denied;
  assert.equal(selected, fields[3]);
  assert.equal(status.textContent, "Copia el texto seleccionado");
  assert.equal(timers.size, 1);
  timers.values().next().value();
  assert.equal(status.textContent, "");
  assert.equal(button.dataset.state, undefined);
});

test("la entrada de herramientas se activa solo al llegar, respeta el movimiento reducido y recalcula la pestaña sin animarla", () => {
  function surface(reduce) {
    const events = {},
      fields = [{ textContent: "Cines" }],
      status = {};
    const labels = [{ offsetLeft: 92, offsetTop: 10, offsetHeight: 43, offsetWidth: 105 }];
    const ink = { style: {}, offsetHeight: 3 };
    const list = () => {
      const values = new Set();
      return {
        add: (k) => values.add(k),
        remove: (k) => values.delete(k),
        contains: (k) => values.has(k),
        toggle: (k, on) => (on ? values.add(k) : values.delete(k)),
      };
    };
    const button = { dataset: {}, addEventListener() {} };
    const heading = { classList: list(), addEventListener: (type, fn) => (events[type] = fn) };
    const clients = {
      classList: list(),
      querySelector: (sel) =>
        ({
          ".ink": ink,
          button,
          "[role=status]": status,
          "input:checked": { labels, getAttribute: () => 0 },
        })[sel],
      querySelectorAll: (sel) => (sel === "code" ? fields : labels),
      addEventListener: (type, fn) => (events[type] = fn),
    };
    const main = { classList: list(), querySelector: (sel) => (sel === "#tools" ? heading : clients) };
    class ResizeObserver {
      constructor(fn) {
        events.resize = fn;
      }
      observe() {}
    }
    class IntersectionObserver {
      constructor(fn) {
        events.view = fn;
      }
      observe(node) {
        assert.equal(node, heading);
      }
      disconnect() {
        delete events.view;
      }
    }
    runInNewContext(copyScript, {
      document: {
        querySelector: () => main,
        getElementById: () => fields[0],
        addEventListener: (type, fn) => (events[type] = fn),
      },
      window: { matchMedia: () => ({ matches: reduce }), IntersectionObserver, ResizeObserver },
      ResizeObserver,
      IntersectionObserver,
      HTMLElement: class {},
      clearTimeout() {},
    });
    return { heading, clients, events, ink, labels, main };
  }
  const { heading, clients, events, ink, labels, main } = surface(false);
  assert(!heading.classList.contains("arrive"));
  events.view([{ isIntersecting: true, intersectionRatio: 0.1 }]);
  assert(!heading.classList.contains("arrive"));
  events.pointerdown({ type: "pointerdown" });
  assert(clients.classList.contains("moving"));
  assert(main.classList.contains("pointer"));
  labels[0].offsetLeft = 0;
  labels[0].offsetWidth = 122;
  events.resize();
  assert(!clients.classList.contains("moving"));
  assert.equal(ink.style.transform, "translate(0px,50px) scaleX(122)");
  events.view([{ isIntersecting: true, intersectionRatio: 1 }]);
  assert(heading.classList.contains("arrive"));
  assert.equal(events.view, undefined);
  events.animationend();
  assert(!heading.classList.contains("arrive"));
  events.keydown({ type: "keydown" });
  assert(!main.classList.contains("pointer"));
  const reduced = surface(true);
  reduced.events.pointerdown({ type: "pointerdown" });
  assert.equal(reduced.events.view, undefined);
  assert(!reduced.main.classList.contains("pointer"));
  assert(reduced.main.classList.contains("fade"));
  assert(!reduced.clients.classList.contains("moving"));
});

test("la ficha se abre en navegador y los clientes MCP mantienen el protocolo", async () => {
  for (const path of ["/mcp", "/mcp/cines"]) {
    const browser = await request(path, { headers: { Accept: "text/html, */*" } });
    assert.equal(browser.status, 303);
    assert.equal(browser.headers.get("location"), "/developers/mcp/cines");
    const page = await request(browser.headers.get("location"));
    assert.equal(page.status, 200);
    assert.match(await page.text(), /Conector MCP/);
    const get = await request(path, { headers: { Accept: "text/event-stream" } });
    assert.equal(get.status, 405);
    assert.equal(get.headers.get("Allow"), "POST");
    const list = await request(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 0, method: "tools/list" }),
    });
    assert.deepEqual(
      (await list.json()).result.tools.map((t) => t.name),
      tools.map((t) => t.name),
    );
  }
});
test("el catálogo web, el Markdown y las consultas públicas comparten las nueve herramientas", async () => {
  const discovery = await (await request("/")).json();
  assert.equal(discovery.mcp, origin + "/mcp");
  const docs = await request("/developers/instinct.md");
  assert.match(docs.headers.get("content-type"), /^text\/markdown/);
  const md = await docs.text();
  assert.equal(catalog.length, 9);
  assert(!md.includes("codex mcp add"));
  assert.match(await (await request("/developers/mcp/cines.md")).text(), /codex mcp add cines --url/);
  for (const { tool, path, query } of catalog) {
    assert.equal(discovery.enlaces[tool.name], origin + path);
    assert(md.includes(origin + path + "?" + query));
    assert(!md.includes("- coords"));
    validate(tool.name, Object.fromEntries(new URLSearchParams(query)), true);
    const response = await request(path + "?ocupado=secreto");
    assert.equal(response.status, 400);
    assert.match(response.headers.get("Content-Type"), /^text\/plain/);
    assert(!(await response.text()).includes("secreto"));
  }
  assert.equal((await request("/mcp/cines/get_watchlist")).status, 404);
  assert.equal((await request("/mcp/cines/create_alert")).status, 404);
  assert.equal((await request("/mcp/cines/cines_cerca?ciudad=Madrid&ciudad=Vigo")).status, 400);
  assert.deepEqual(validate("get_prices", { ciudad: "Madrid", cines: "[12,34]" }, true).cines, [12, 34]);
});
test("las tres vías de lectura devuelven exactamente la misma ficha", async (t) => {
  const prior = globalThis.fetch;
  globalThis.fetch = async () =>
    Response.json({
      jsonrpc: "2.0",
      id: 1,
      result: {
        content: [
          {
            type: "text",
            text: JSON.stringify({ ok: true, data: { id: 42, titulo: "Faro", duracion: 92, ano: 2026 } }),
          },
        ],
      },
    });
  t.after(() => {
    globalThis.fetch = prior;
  });
  const v1 = await request("/v1/pelicula?pelicula=Faro");
  const friendly = await request("/mcp/cines/get_movie?pelicula=Faro");
  const rpc = await request("/mcp/cines", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: 7,
      method: "tools/call",
      params: { name: "get_movie", arguments: { pelicula: "Faro" } },
    }),
  });
  const data = await v1.json();
  assert.equal(v1.status, 200);
  assert.equal(data.pelicula_id, 42);
  assert.deepEqual(JSON.parse(await friendly.text()), data);
  assert.deepEqual((await rpc.json()).result.structuredContent, data);
});
