import assert from "node:assert/strict";
import test from "node:test";
import worker from "./worker.mjs";
import { catalog } from "./guia.mjs";
import { validate, tools } from "./consulta.mjs";
const origin = "https://cines.invalid";
const limit = { limit: async () => ({ success: true }) };
const env = { LECTURAS: limit, CONSULTAS: limit };
const request = (path, opts = {}) => worker.fetch(new Request(origin + path, opts), env, {});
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
