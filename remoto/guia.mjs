// El catálogo, las URL legibles y OpenAPI comparten el contrato de tools/list.
import { tools, postOnly } from "./contrato.mjs";

const examples = {
  cines_cerca: ["cines", "Cines cercanos", "ciudad=Sevilla&radio=4"],
  buscar_sesiones: ["sesiones", "Cartelera", "ciudad=Madrid&fecha=manana&desde=19:00&limite=10"],
  get_movie: ["pelicula", "Ficha de película", "pelicula=La%20bola%20negra"],
  get_cinema: ["cine", "Ficha de cine", "ciudad=Madrid&cine=Renoir%20Retiro"],
  get_releases: ["estrenos", "Estrenos", "ciudad=Valencia&dias=3"],
  plan_movie: ["plan", "Plan de cine", "ciudad=Bilbao&fecha=manana&ida=15&vuelta=15&antes_de=23:30"],
  compare_sessions: ["comparar", "Comparar sesiones", "ciudad=Madrid&fecha=manana&criterio=inicio&limite=3"],
  get_prices: ["precios", "Precios", "ciudad=Madrid&cine=Renoir&fecha=manana"],
  get_ticket_link: ["entrada", "Enlace de entrada", "ciudad=Madrid&pelicula=La%20bola%20negra&fecha=manana"],
};
export const MCP = new Set(["/mcp", "/mcp/cines"]);
export const GUIDE = "/developers/mcp/cines";
export const INSTINCT = "/developers/instinct.md";
export const catalog = tools.map((tool) => {
  const [slug, title, query] = examples[tool.name];
  const path = "/mcp/cines/" + tool.name;
  return { tool, path, title, query, api: "/v1/" + slug };
});
export const paths = new Map(catalog.map((row) => [row.api, row.tool.name]));
export const byTool = new Map(catalog.map((row) => [row.path, row.tool.name]));
export const install = (origin) => ({
  "Conector MCP": origin + "/mcp",
  Codex: "codex mcp add cines --url " + origin + "/mcp",
  "Claude Code": "claude mcp add --transport http --scope user cines " + origin + "/mcp",
  Instinct:
    "Cuando te pregunte por cine en España, consulta las URL de " +
    origin +
    INSTINCT +
    " y comprueba la fecha, la fuente y los avisos antes de responder.",
});

export function markdown(origin, webOnly) {
  const options = install(origin);
  const out = [
    "# Cines de España",
    "",
    "Horarios en la zona del cine. Solo lectura, sin cuenta. Los pases ya empezados se omiten. Una lista vacía no confirma que el cine esté cerrado.",
    "Los precios son orientativos. Los enlaces no acreditan disponibilidad y no se realizan compras.",
    "",
  ];
  if (!webOnly)
    out.push(
      "## Conexión",
      "",
      "MCP Streamable HTTP sin autenticación. POST " + options["Conector MCP"] + ".",
      "Elige solo el cliente que utilizas. Si ya hay una conexión a CINES, revisa su configuración antes de cambiarla.",
      "",
      "    " + options.Codex,
      "    " + options["Claude Code"],
      "",
      "Un conector web admite la misma URL. Clientes que solo leen enlaces: " + origin + INSTINCT,
      "",
      "Con MCP se puede indicar una referencia pública en coords en lugar de ciudad. Con permiso, el agente puede aportar minutos de viaje por cine y franjas ocupadas. Los datos personales y los tokens quedan fuera de CINES.",
      "",
    );
  out.push(
    "## Consultas por URL",
    "",
    "GET sin clave. La respuesta es texto JSON. Los enlaces de ejemplo admiten otros municipios y filtros. Las listas de identificadores se separan con comas. Usa UTF-8 y codificación de URL.",
    "Las fechas admiten hoy, mañana o YYYY-MM-DD dentro de los 14 días que empiezan hoy. En las consultas de sesiones, hay_mas indica si hay otra página. inicio es el número de resultados que ya has leído.",
    "No se admiten direcciones personales, credenciales, calendarios ni coordenadas en la URL. Si recibes 429, espera el tiempo de Retry-After. Si recibes 503, la fuente no se pudo comprobar.",
    "",
  );
  for (const { tool, path, title, query } of catalog) {
    out.push("### " + title + " · " + tool.name, "", tool.description, "", origin + path + "?" + query, "");
    if (tool.name === "get_cinema")
      out.push("Es necesario indicar cine, cine_id o recinto_id además del municipio.", "");
    for (const [name, spec] of Object.entries(tool.inputSchema.properties)) {
      if (postOnly.has(name)) continue;
      const required = tool.inputSchema.required.includes(name) || name === "ciudad";
      out.push(
        "- " +
          name +
          (required ? " (obligatorio)" : "") +
          " — " +
          spec.description +
          (spec.default !== undefined ? " Por defecto, " + spec.default + "." : ""),
      );
    }
    out.push("");
  }
  return out.join("\n");
}

const escape = (s) =>
  s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
export function html(origin) {
  const links = Object.entries(install(origin));
  return `<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cines · Conecta tu agente</title>
<meta name="description" content="Busca películas, compara sesiones y consulta precios de cines en España desde tu agente.">
<style>
*{box-sizing:border-box} body{margin:0;color:#171715;background:#f9f8f5;font:17px/1.5 -apple-system,BlinkMacSystemFont,"Helvetica Neue",Arial,sans-serif;letter-spacing:-.02em}
main{width:min(980px,90%);margin:0 auto}header,footer,.row{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
header{margin:32px 0 clamp(56px,8vh,92px)}.logo{display:flex;align-items:center;gap:9px;font-weight:720;font-size:30px;letter-spacing:-.07em}
a{color:inherit;text-underline-offset:.2em}a:hover{text-decoration-color:#f65325}nav{display:flex;gap:20px;font-size:15px}h1{font-size:clamp(48px,7vw,86px);letter-spacing:-.075em;line-height:1.02;margin:0;font-weight:600;max-width:16ch;text-wrap:balance}
p{margin:12px 0;max-width:60ch;color:#535350}.intro{font-size:clamp(19px,2.4vw,25px);line-height:1.35;max-width:43ch;margin:22px 0 34px}
fieldset{border:0;margin:0;padding:0;min-width:0}legend{position:absolute;clip-path:inset(100%);height:1px;overflow:hidden}
label{cursor:pointer;display:inline-block;margin:4px 16px 8px 0;padding:6px 0;border-bottom:3px solid transparent;font-weight:550}
input{position:absolute;clip-path:inset(100%)}input:checked+label{border-color:#f65325}input:focus-visible+label,button:focus-visible,a:focus-visible{outline:3px solid #1667c6;outline-offset:3px}
.box{display:none;background:white;border:1px solid #d5d4ce;border-radius:16px;padding:14px 14px 14px 20px;align-items:center;gap:18px;justify-content:space-between}
${links.map((_, i) => "#a" + i + ":checked~.b" + i).join(",")}{display:flex}code{overflow-wrap:anywhere;font:15px/1.6 ui-monospace,Menlo,monospace;letter-spacing:-.035em;user-select:all}
button{color:white;background:#171715;padding:12px 19px;font:inherit;font-weight:500;cursor:pointer;border:none;border-radius:30px}button:hover{background:#393936}
small{display:block;color:#656561;margin-top:12px;font-size:15px}h2{font-size:clamp(32px,5vw,47px);letter-spacing:-.06em;line-height:1.1;margin:68px 0 24px}
.row{border-top:1px solid #d5d4ce;padding:22px 0;display:grid;grid-template-columns:1fr 2fr auto;gap:26px}.row p{margin:0;font-size:16px}.row a{font-size:15px;white-space:nowrap}
footer{padding:30px 0 44px;border-top:1px solid #d5d4ce;font-size:15px}footer p{max-width:57ch}
@media(max-width:670px){.box{flex-wrap:wrap;padding:16px}.row{grid-template-columns:1fr auto;gap:8px}.row p{grid-row:2;grid-column:span 2}label{margin-right:12px;font-size:15px}nav{gap:14px}header{margin-top:22px}button{width:100%}}
</style></head>
<body><main><header><span class="logo"><svg aria-hidden="true" viewBox="0 0 100 100" width="38" height="38"><path fill="none" stroke="#171715" stroke-width="21" d="M78 77 A39 39 0 1 1 78 23"/><circle fill="#f65325" cx="83" cy="50" r="14"/></svg>Cines</span>
<nav><a href="#tools">Herramientas</a><a href="https://github.com/mugar123/cines">GitHub</a></nav></header>
<h1>La cartelera en tu chat.</h1>
<p class="intro">Conecta tu agente a Cines para buscar películas, comparar precios y saber a qué hora volverás a casa.</p>
<fieldset><legend>Cómo conectar tu agente</legend>
${links.map(([name], i) => `<input type="radio" name="client" id="a${i}" ${i === 0 ? "checked" : ""}><label for="a${i}">${name}</label>`).join("")}
${links.map(([name, value], i) => `<div class="box b${i}"><code>${escape(value)}</code><button type="button" aria-live="polite">Copiar</button></div>`).join("")}
</fieldset>
<small>Sin clave y de solo lectura. En Instinct, pega el mensaje en el chat. En Codex o Claude Code, ejecuta la orden en la terminal.</small>
<h2 id="tools">Prueba una consulta</h2>
${catalog.map(({ title, tool, path, query }) => `<div class="row"><strong>${title}</strong><p>${escape(tool.description)}</p><a aria-label="Ver ejemplo de ${title}" href="${escape(path + "?" + query)}">Ver ejemplo</a></div>`).join("")}
<footer><p>Los horarios pueden cambiar. Confirma la sesión y el precio con el cine antes de comprar.</p><nav><a href="${INSTINCT}">Guía para agentes</a><a href="/openapi.json">OpenAPI</a></nav></footer>
</main><script src="/copiar.js" defer></script></body></html>`;
}

export const copyScript = `document.querySelectorAll("button").forEach(button=>{
  button.addEventListener("click", async()=>{
    const field=button.previousElementSibling;
    try{await navigator.clipboard.writeText(field.textContent);button.textContent="Copiado";}
    catch {const r=document.createRange();r.selectNodeContents(field);const s=window.getSelection();s.removeAllRanges();s.addRange(r);button.textContent="Copia el texto seleccionado";}
    setTimeout(()=>{button.textContent="Copiar";},2500);
  });
});`;
