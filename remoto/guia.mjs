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
    "Antes de responder, comprueba fecha, zona, fuente y avisos. Revisa las páginas restantes si hay_mas es true. Si sin_confirmar es true, indica qué guía propone el pase y enlaza la cartelera del cine. No deduzcas el idioma a partir de 2D ni una hora de fin sin duración.",
    "Si Tu Cine aún no muestra la fecha solicitada, sigue el enlace del aviso y comprueba el día en la web del cine. Si no puedes confirmarlo, indica que la cobertura es parcial. No extrapoles horarios de otros días.",
    "Para subtítulos en español usa SUB ESP en formato (formato=SUB%20ESP en la URL). Incluye VOSE. Para exigir también audio original usa VOSE. SUB ESP por sí solo no confirma el audio original.",
    "Si duraciones_publicadas incluye Cine, indica esos minutos con fuente_duracion_cine y fecha_duracion_cine. Para planificar el regreso usa fin_estimado, que ante discrepancias sin resolver toma la duración más larga.",
    "fuente_sesion identifica la procedencia del horario. Si hay una fuente_version, se refiere a esa sala y a ese pase. Respeta las versiones simultáneas. posible_duplicado es una advertencia, no una confirmación.",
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
    "Conserva la fecha y los filtros al paginar. Si cambia total_encontrado, descarta las páginas anteriores y vuelve a empezar una vez con inicio=0. Si vuelve a cambiar o aparece un aviso de cobertura parcial, explica el límite y acota la consulta al cine que interese.",
    "No se admiten direcciones personales, credenciales, calendarios ni coordenadas en la URL. Si recibes 429, espera el tiempo de Retry-After. Si recibes 503, la fuente no se pudo comprobar.",
    "",
  );
  for (const { tool, path, title, query } of catalog) {
    out.push("### " + title + " · " + tool.name, "", tool.description, "", origin + path + "?" + query, "");
    if (tool.name === "get_cinema")
      out.push("Es necesario indicar cine, cine_id o recinto_id además del municipio.", "");
    if (tool.name === "get_ticket_link")
      out.push(
        "Si hay titulos_sugeridos, aclara qué película quiere el usuario. sin_sesiones indica que no hubo una coincidencia exacta. sin_enlace indica que existe el pase, pero falta un enlace de venta verificado. Solo usa entrada si el estado es disponible.",
        "",
      );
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
:root{--accent:#f65325;--ease-out:cubic-bezier(.23,1,.32,1);--ease-in-out:cubic-bezier(.77,0,.175,1)}
*{box-sizing:border-box} body{margin:0;color:#171715;background:#f9f8f5;font:17px/1.5 -apple-system,BlinkMacSystemFont,"Helvetica Neue",Arial,sans-serif;letter-spacing:-.02em}
main{width:min(980px,90%);margin:0 auto}header,footer,.row{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
header{margin:32px 0 clamp(56px,8vh,92px)}.logo{display:flex;align-items:center;gap:9px;font-weight:720;font-size:30px;letter-spacing:-.07em}
a{color:inherit;text-underline-offset:.2em}nav{display:flex;gap:20px;font-size:15px}h1{font-size:clamp(48px,7vw,86px);letter-spacing:-.075em;line-height:1.02;margin:0;font-weight:600;max-width:16ch;text-wrap:balance}
p{margin:12px 0;max-width:60ch;color:#535350}.intro{font-size:clamp(19px,2.4vw,25px);line-height:1.35;max-width:43ch;margin:22px 0 34px}
fieldset{border:0;margin:0;padding:0;min-width:0}legend,input,[role=status]{position:absolute;clip-path:inset(100%);width:1px;height:1px;overflow:hidden}
.clients{position:relative}
label{cursor:pointer;display:inline-block;margin:4px 16px 8px 0;padding:6px 0;border-bottom:3px solid transparent;font-weight:550}
input:checked+label{border-color:var(--accent)}input:focus-visible+label,button:focus-visible,a:focus-visible{outline:3px solid #1667c6;outline-offset:3px}
.ink{display:none;position:absolute;left:0;top:0;width:1px;height:3px;background:var(--accent);transform-origin:0 0;pointer-events:none}
.tracked .ink{display:block}.tracked input:checked+label{border-color:transparent}
.box{display:grid;grid-template-columns:minmax(0,1fr) auto;background:white;border:1px solid #d5d4ce;border-radius:16px;padding:14px 14px 14px 20px;align-items:center;gap:18px}
.commands{display:grid;align-items:center;min-width:0}
code{grid-area:1/1;visibility:hidden;opacity:0;overflow-wrap:anywhere;font:15px/1.6 ui-monospace,Menlo,monospace;letter-spacing:-.035em;user-select:all}
.enhanced code{visibility:visible}
${links.map((_, i) => "#a" + i + ":checked~.box #cmd" + i).join(",")}{visibility:visible;opacity:1;transform:none}
button{color:white;background:#171715;padding:12px 19px;font:inherit;font-weight:500;cursor:pointer;border:none;border-radius:30px}
button:not([hidden]){display:grid}button span{grid-area:1/1;white-space:nowrap;opacity:0}
button .manual{font-size:12px;line-height:1.05}
button:not([data-state]) .idle,[data-state=done] .done,[data-state=manual] .manual{opacity:1;transform:none}
@media(scripting:enabled){button[hidden]{display:grid;visibility:hidden}}
small{display:block;color:#656561;margin-top:12px;font-size:15px}h2{font-size:clamp(32px,5vw,47px);letter-spacing:-.06em;line-height:1.1;margin:68px 0 24px}
#tools{scroll-margin-top:clamp(20px,5vh,48px)}#tools span{display:inline-block}
.row{border-top:1px solid #d5d4ce;padding:22px 0;display:grid;grid-template-columns:1fr 2fr auto;gap:26px}.row p{margin:0;font-size:16px}.row a{font-size:15px;white-space:nowrap;display:inline-flex;align-items:center;gap:7px;min-height:36px}
.row svg{color:var(--accent);flex:none}
footer{padding:30px 0 44px;border-top:1px solid #d5d4ce;font-size:15px}footer p{max-width:57ch}
@media(max-width:670px){.box{grid-template-columns:minmax(0,1fr);padding:16px}code{font-size:14px;line-height:1.5}.row{grid-template-columns:1fr auto;gap:8px}.row p{grid-row:2;grid-column:span 2}label{margin-right:12px;font-size:15px}nav{gap:14px}header{margin-top:22px}button{width:100%}}
label:last-of-type{margin-right:0}
@media(max-width:365px){
  .clients label{width:calc(50% - 6px);text-align:center;margin:0 12px 6px 0;padding:9px 0}
  .clients label:nth-of-type(even){margin-right:0}
  .row{column-gap:5px}.row strong{line-height:1.25}
}
@media(hover:hover) and (pointer:fine){
  a:hover{text-decoration-color:var(--accent)}button:hover{background:#393936}
  @media(prefers-reduced-motion:no-preference){
    .row svg{transition:transform 150ms ease}.row a:hover svg{transform:translateX(20%)}
  }
}
/* El ancla y las filas permanecen fijas. Solo entran el título y las flechas. */
@keyframes enter{from{opacity:.35;transform:translateY(8px)}}
@keyframes follow{from{opacity:.55;transform:translateY(4px)}}
@keyframes point{from{opacity:.25;transform:translateX(-25%)}}
@media(prefers-reduced-motion:no-preference){
  .enter h1,#tools.arrive span{animation:enter 250ms var(--ease-out) backwards}
  .enter .intro{animation:follow 200ms var(--ease-out) 50ms backwards}
  .enter fieldset{animation:follow 180ms var(--ease-out) 90ms backwards}
  .enter small{animation:follow 160ms var(--ease-out) 120ms backwards}
  #tools.arrive~.row svg{animation:point 130ms var(--ease-out) 120ms backwards}
  #tools.arrive+.row svg{animation-delay:50ms}
  #tools.arrive+.row+.row svg{animation-delay:90ms}
  .pointer .moving .ink{transition:transform 200ms var(--ease-in-out)}
  code,button span{transform:translateY(4px)}
  .pointer code,.pointer button span{transition:opacity 150ms var(--ease-out),transform 150ms var(--ease-out)}
  .pointer :is(button,.row a){transition:transform 100ms var(--ease-out)}
  .pointer :is(button,.row a):active{transform:scale(.97);transition-duration:160ms}
}
@media(prefers-reduced-motion:reduce){
  .fade code,.fade button span{transition:opacity 100ms ease}
}
@media(forced-colors:active){.tracked .ink{display:none}.tracked input:checked+label{border-color:Highlight}}
</style></head>
<body><main class="enter"><header><span class="logo"><svg aria-hidden="true" viewBox="0 0 100 100" width="38" height="38"><path fill="none" stroke="#171715" stroke-width="21" d="M78 77 A39 39 0 1 1 78 23"/><circle fill="#f65325" cx="83" cy="50" r="14"/></svg>Cines</span>
<nav><a href="#tools">Herramientas</a><a href="https://github.com/mugar123/cines">GitHub</a></nav></header>
<h1>La cartelera en tu chat.</h1>
<p class="intro">Conecta tu agente a Cines para buscar películas, comparar precios y saber a qué hora volverás a casa.</p>
<fieldset><legend>Cómo conectar tu agente</legend><div class="clients">
${links.map(([name], i) => `<input type="radio" name="client" id="a${i}" aria-controls="cmd${i}"${i === 0 ? " checked" : ""}><label for="a${i}">${name}</label>`).join("")}
<span class="ink" aria-hidden="true"></span>
<div class="box"><div class="commands">
${links.map(([, value], i) => `<code id="cmd${i}">${escape(value)}</code>`).join("")}
</div><button hidden type="button"><span class="idle">Copiar</span><span aria-hidden="true" class="done">✓ Copiado</span><span aria-hidden="true" class="manual">Copia el texto<br>seleccionado</span></button>
<span role="status"></span></div></div></fieldset>
<small>Sin clave y de solo lectura. En Instinct, pega el mensaje en el chat. En Codex o Claude Code, ejecuta la orden en la terminal.</small>
<h2 id="tools"><span>Prueba una consulta</span></h2>
${catalog.map(({ title, tool, path, query }) => `<div class="row"><strong>${title}</strong><p>${escape(tool.description)}</p><a aria-label="Ver ejemplo de ${title}" href="${escape(path + "?" + query)}">Ver ejemplo<svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M2 8h11m-5-5 5 5-5 5"/></svg></a></div>`).join("")}
<footer><p>Los horarios pueden cambiar. Confirma la sesión y el precio con el cine antes de comprar.</p><nav><a href="${INSTINCT}">Guía para agentes</a><a href="/openapi.json">OpenAPI</a></nav></footer>
</main><script src="/copiar.js" defer></script></body></html>`;
}

export const copyScript = `(() => {
  const main = document.querySelector("main");
  const clients = main.querySelector(".clients");
  const ink = clients.querySelector(".ink");
  const button = clients.querySelector("button");
  const status = clients.querySelector("[role=status]");
  const commands = clients.querySelectorAll("code");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const active = () => clients.querySelector("input:checked");
  const command = () => document.getElementById(active().getAttribute("aria-controls"));
  let timer, revision = 0;

  function reset() {
    revision++;
    clearTimeout(timer);
    delete button.dataset.state;
    status.textContent = "";
  }
  function place() {
    const label = active().labels[0];
    ink.style.transform = "translate(" + label.offsetLeft + "px," +
      (label.offsetTop + label.offsetHeight - ink.offsetHeight) + "px) scaleX(" + label.offsetWidth + ")";
  }
  function select() {
    reset();
    const current = command();
    commands.forEach(field => { field.inert = field !== current; });
    if (clients.classList.contains("tracked")) place();
  }
  function inputMode(event) {
    main.classList.remove("enter");
    const pointer = event.type === "pointerdown";
    main.classList.toggle("pointer", pointer && !reduced.matches);
    clients.classList.toggle("moving", pointer && !reduced.matches);
    main.classList.toggle("fade", pointer && reduced.matches);
  }
  document.addEventListener("pointerdown", inputMode);
  document.addEventListener("keydown", inputMode);
  reduced.addEventListener?.("change", inputMode);
  clients.addEventListener("change", select);
  select();
  if ("inert" in HTMLElement.prototype) clients.classList.add("enhanced");
  if ("ResizeObserver" in window) {
    clients.classList.add("tracked");
    place();
    const observer = new ResizeObserver(() => {
      clients.classList.remove("moving");
      place();
    });
    observer.observe(clients);
    clients.querySelectorAll("label").forEach(label => observer.observe(label));
  }

  // Activar la entrada una sola vez cuando el ancla entre en pantalla.
  // Los títulos y enlaces ya están disponibles antes de cargar este script.
  if (!reduced.matches && "IntersectionObserver" in window) {
    const heading = main.querySelector("#tools");
    const onView = new IntersectionObserver((entries) => {
      if (!entries.some(entry => entry.isIntersecting && entry.intersectionRatio >= 0.6)) return;
      onView.disconnect();
      if (reduced.matches) return;
      heading.classList.add("arrive");
      heading.addEventListener("animationend", () => heading.classList.remove("arrive"), {once: true});
    }, {threshold: 0.6});
    onView.observe(heading);
  }

  button.addEventListener("click", async () => {
    const field = command();
    const id = ++revision;
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(field.textContent);
      if (id !== revision) return;
      button.dataset.state = "done";
      status.textContent = "Copiado";
    } catch {
      if (id !== revision) return;
      const range = document.createRange();
      range.selectNodeContents(field);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.dataset.state = "manual";
      status.textContent = "Copia el texto seleccionado";
    }
    timer = setTimeout(reset, 2500);
  });
  button.hidden = false;
})();`;
