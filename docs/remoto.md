# CINES para agentes web

El [servidor de CINES en Cloudflare Workers](https://cines-mcp.papertok-mugar123.workers.dev/) es la conexión por defecto para agentes. Es de solo lectura, funciona sin clave y puede usarse con el ordenador apagado. Configura [Codex o Claude Code](mcp.md#conectar-un-agente-a-cloudflare) o pega la URL MCP en un cliente que admita Streamable HTTP. Si tienes la CLI, obtén la URL con `cines mcp --url`.

| Transporte | Acceso |
|---|---|
| MCP Streamable HTTP | `POST https://cines-mcp.papertok-mugar123.workers.dev/mcp` |
| Conexión y ejemplos | [Ficha web](https://cines-mcp.papertok-mugar123.workers.dev/developers/mcp/cines) y [Markdown para agentes](https://cines-mcp.papertok-mugar123.workers.dev/developers/mcp/cines.md) |
| Lectura por URL | [Catálogo para Instinct](https://cines-mcp.papertok-mugar123.workers.dev/developers/instinct.md) y [OpenAPI](https://cines-mcp.papertok-mugar123.workers.dev/openapi.json) |

## Probar con Instinct

Pega este mensaje en el chat de un agente que sepa abrir enlaces públicos.

> Cuando te pregunte por cine en España, consulta las URL de https://cines-mcp.papertok-mugar123.workers.dev/developers/instinct.md y comprueba la fecha, la fuente y los avisos antes de responder.

Si tu agente necesita una URL directa, usa [la cartelera de Madrid](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/buscar_sesiones?ciudad=Madrid&fecha=manana&desde=19:00). Poder leer una URL no implica que la conexión se guarde entre conversaciones.

## Herramientas

El mismo contrato genera el catálogo, la documentación y los parámetros de OpenAPI. Las tres vías usan una sola validación y el mismo cálculo. La estructura de las rutas sigue el patrón de [Reforma Digital](https://reforma-digital.es/developers/mcp/renfe).

- Un cliente MCP usa `POST /mcp` o `POST /mcp/cines`. Se admiten las revisiones `2025-03-26`, `2025-06-18` y `2025-11-25` sin cookies ni sesiones persistentes.
- Un lector web usa `GET /mcp/cines/{herramienta}` y recibe como texto el JSON de la herramienta. Cada nombre de la tabla abre una consulta real.
- Una aplicación puede usar la ruta GET de la segunda columna para obtener `application/json`. Si solicita JSON en `/` obtiene la descripción del servicio. En el navegador verá la ficha de conexión.

| Herramienta | Ruta GET | Qué devuelve |
|---|---|---|
| [`cines_cerca`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/cines_cerca?ciudad=Sevilla&radio=4) | `/v1/cines` | Cines, identificadores, enlaces y distancia. |
| [`buscar_sesiones`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/buscar_sesiones?ciudad=Madrid&fecha=manana) | `/v1/sesiones` | Pases, versiones y total antes de paginar. |
| [`get_movie`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/get_movie?pelicula=La%20bola%20negra) | `/v1/pelicula` | Ficha general por título, con año o identificador opcional. |
| [`get_cinema`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/get_cinema?ciudad=Madrid&cine=Renoir%20Retiro) | `/v1/cine` | Una sede por nombre o identificador, con instalaciones si están publicadas. |
| [`get_prices`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/get_prices?ciudad=Madrid&cine=Renoir&fecha=manana) | `/v1/precios` | Tarifas orientativas de adulto, condiciones y fuentes. La ausencia de importe significa que no se pudo confirmar. |
| [`get_releases`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/get_releases?ciudad=Valencia&dias=3) | `/v1/estrenos` | Estrenos con pases en el intervalo solicitado. |
| [`plan_movie`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/plan_movie?ciudad=Bilbao&fecha=manana&ida=15&vuelta=15&antes_de=23:30) | `/v1/plan` | Recomendación y alternativas según horarios, preferencias y trayecto. |
| [`compare_sessions`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/compare_sessions?ciudad=Madrid&fecha=manana&criterio=inicio) | `/v1/comparar` | Diferencias frente a la primera sesión de la página. |
| [`get_ticket_link`](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/get_ticket_link?ciudad=Madrid&pelicula=La%20bola%20negra&fecha=manana) | `/v1/entrada` | Enlace del proveedor solo si el pase es único y tiene venta identificada. |

## Filtros

- **Lugar.** Indica un municipio español. Si es ambiguo, añade la provincia tras una coma. El radio debe ser positivo y de hasta 200 km. El valor inicial es 10 km. Se consultan hasta seis localidades. La distancia parte de la referencia municipal. La ficha de película no requiere ubicación.
- **Fecha y horario.** `fecha` admite `hoy`, `mañana` o una fecha ISO dentro de los 14 días que empiezan hoy. `desde` y `hasta` acotan la hora de inicio en formato `HH:MM`. Se omiten los pases ya comenzados y aquellos para los que ya es tarde para salir. Se usa la hora local de la Península o de Canarias.
- **Títulos y entradas.** `buscar_sesiones` permite buscar por una parte del título. `get_ticket_link` requiere el título completo. Si devuelve `sin_sesiones` con `titulos_sugeridos`, ofrece esas opciones y comprueba la elección antes de volver a pedir el enlace. Con `sin_enlace` sí hay sesión, aunque falte una URL de venta verificada.
- **Selección.** `pelicula` y `cine` aceptan texto. `formato` admite `VOSE`, `SUB ESP`, `IMAX`, `4DX`, `Dolby`, `3D` y `doblada`. Las etiquetas separadas por comas se exigen juntas. `SUB ESP` incluye VOSE y otras sesiones con subtítulos en español. Usa `VOSE` si también quieres exigir audio original. En la URL escribe `formato=SUB%20ESP` y en JSON usa `"formato": "SUB ESP"`.
- **Planificación.** `ida` y `vuelta` indican minutos de viaje, entre 0 y 600 por trayecto. `antelacion` y `margen` van de 0 a 180 minutos. El margen para publicidad y tráileres vale 15 por defecto. `antes_de` fija la hora máxima de regreso en formato `HH:MM` o `YYYY-MM-DDTHH:MM`. Si falta la duración, CINES omite la hora de fin y excluye el pase cuando se exige una hora de regreso.
- **Páginas.** `limite` admite hasta 100 resultados. La búsqueda y comparación devuelven 10 por defecto, el plan devuelve 3 y los estrenos 20. `inicio` indica cuántos resultados saltar. Para recorrer una cartelera completa, empieza con `limite=100` y aumenta `inicio` según los resultados recibidos mientras `hay_mas` sea verdadero. Así puedes leer 600 pases en seis consultas. Comprueba `total_encontrado` y `avisos` antes de resumir la respuesta. Si el total cambia entre páginas, vuelve a pedir la primera con `inicio=0` y repite el recorrido una vez. Si sigue variando, indica que el recuento es parcial.

## Ejemplos reproducibles

Los clientes MCP pueden llamar a `initialize`, enviar `notifications/initialized` y consultar `tools/list`. El servidor también acepta una petición de lectura directa sin identificador de sesión. Un navegador que pida HTML en `/mcp` recibe una redirección a la ficha. Un GET de transporte MCP devuelve 405 con `Allow: POST`.

```sh
curl -sS 'https://cines-mcp.papertok-mugar123.workers.dev/mcp' \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"buscar_sesiones","arguments":{"ciudad":"Salamanca","cine":"OCINE Tormes","fecha":"hoy","limite":50}}}'
```

El resultado está en `result.structuredContent` y en `result.content[0].text`. Si `result.isError` es verdadero, lee el mensaje de error. Con un cliente HTTP que solo admita GET, usa la consulta equivalente.

```sh
curl -sS 'https://cines-mcp.papertok-mugar123.workers.dev/v1/sesiones?ciudad=Salamanca&cine=OCINE%20Tormes&fecha=hoy&limite=50'
```

Si un cliente de Python recibe HTTP 403 con el [error 1010 de Cloudflare](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1010/), comprueba que identifica la aplicación con su propio `User-Agent`. En `urllib.request.Request` puedes indicar `headers={"User-Agent": "MiAplicacion/1.0"}`. Usa el nombre y la versión de tu cliente. Si el mensaje es `Origen no admitido`, revisa el origen de la petición del navegador.

## Cobertura y privacidad

CINES combina la [cartelera general](https://www.carteleracines.es/), fichas directas de [exhibidores y agendas locales](recintos.md) y una segunda guía en [recintos verificados](cobertura.md). Si aparece un aviso de cobertura parcial, concreta el cine y la fecha. Una sala sin sesiones publicadas puede abrir ese día.

Conserva la zona de la respuesta al interpretar la hora, incluidos [los pases de Canarias](cobertura.md#horarios-en-canarias). Si tu cliente permite ajustar el tiempo de espera, 30 segundos es un punto de partida para la primera consulta de una cartelera con varias fichas. Si vence el plazo, indica que no se pudo completar la consulta. Respeta `Retry-After` cuando el servidor lo envíe.

Lee `fuente_sesion`, `fuente_version`, `fuente_duracion` y `avisos` cuando estén presentes. Un pase marcado `sin_confirmar` requiere verificación. Si hay `duraciones_publicadas` distintas, CINES usa la mayor para calcular la vuelta. Si el desglose incluye `Cine`, indica los minutos publicados por la sala junto a `fecha_duracion_cine` y `fuente_duracion_cine`. Cuando falta el metraje total de un programa doble, no se puede prometer una hora de llegada.

Con autorización, el agente puede enviar mediante MCP una referencia pública en `coords` en lugar de `ciudad`. La búsqueda de cines transmite ese punto al proveedor. Las franjas ocupadas y las duraciones de viaje se usan en el Worker sin incluirlas en las peticiones a los cines. Estos cinco campos solo se aceptan por POST.

- `agenda: true` requiere `ocupado`, por ejemplo `["18:00-19:00"]` o `[]` si el agente ha comprobado que estás libre. Omite títulos, asistentes y detalles.
- `modo` admite `pie`, `coche` y `transporte`. Requiere `trayectos` calculados por el agente, por ejemplo `[{"cine_id":16988769,"ida":15,"vuelta":20}]`. Puedes añadir `hora` por pase. Para tiempos manuales envía solo `ida` y `vuelta`.

La aplicación guarda temporalmente datos públicos. La caché del directorio y las tarifas dura una hora, la de horarios entre 15 y 30 minutos y la de instalaciones 24 horas. Las [referencias fechadas](cobertura.md#cuándo-se-actualizan-los-datos) llevan su propia fecha de revisión. Las peticiones y conversaciones no se guardan en la caché. Cloudflare procesa la conexión. Los límites por IP son 120 lecturas de control y 15 consultas de datos por minuto. Una red compartida puede alcanzar ese límite. Si recibes 429, espera el tiempo de `Retry-After`.

En el [servidor local](mcp.md) puedes usar `get_watchlist`, `create_alert` y el filtro `pendientes` con tu exportación de Letterboxd. Para consultar directamente tus cuentas de Google desde CINES también necesitas el servidor local. El servicio público no reserva ni confirma butacas.

## Desarrollo

El adaptador HTTP se ejecuta en el entorno JavaScript de Workers. El paquete Python genera sus datos de municipios, enlaces y correcciones sin leer el perfil del usuario. La instalación de la CLI solo requiere las dependencias de Python.

Para leer una cartelera grande, el Worker reutiliza un bloque de 64 KiB por fuente mediante un [lector de bytes](https://developers.cloudflare.com/workers/runtime-apis/streams/readablestreambyobreader/). Si el flujo no lo admite, usa el lector habitual. El límite se aplica a los bytes recibidos, aunque falte la cabecera de tamaño. Si se supera el límite o el texto contiene una secuencia UTF-8 inválida, se cancela la lectura y se descarta la respuesta.

El despliegue usa la caché HTTP y dos límites de frecuencia por IP. No necesita una base de datos en la nube, claves privadas ni acceso al ordenador del usuario. Los límites por IP son independientes de las [cuotas de Cloudflare Workers](https://developers.cloudflare.com/workers/platform/limits/). Si alojas tu propia instancia, comprueba el plan y el consumo de tu cuenta antes de compartir la URL.

Con las dependencias de desarrollo y Node.js 22.12 o posterior, ejecuta `make check-remoto`. Para probar con Wrangler en tu equipo, después de generar los datos, usa `cd remoto` y `wrangler dev --local`. La prueba local de consultas reales usa Internet. El despliegue no se ejecuta al instalar CINES ni al pasar las pruebas.

Los municipios son una obra derivada de NGMEP (ign.es) e IGR-PO (scne.es) bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Consulta la [procedencia y transformaciones](municipios.md).
