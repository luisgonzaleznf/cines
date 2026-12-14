# CINES para agentes web

El [servidor público](https://cines-mcp.papertok-mugar123.workers.dev/) responde sin clave y sin conectar el ordenador en el que tengas instalada la CLI. Está alojado en Cloudflare Workers. Consulta la cartelera de España y permite indicar cuánto tardas en ir y volver.

| Transporte | Acceso |
|---|---|
| MCP Streamable HTTP | `POST https://cines-mcp.papertok-mugar123.workers.dev/mcp` |
| Descubrimiento | [Información del servicio](https://cines-mcp.papertok-mugar123.workers.dev/) y [OpenAPI](https://cines-mcp.papertok-mugar123.workers.dev/openapi.json) |
| HTTPS con JSON | [Cines](https://cines-mcp.papertok-mugar123.workers.dev/v1/cines?ciudad=Madrid), [sesiones](https://cines-mcp.papertok-mugar123.workers.dev/v1/sesiones?ciudad=Salamanca&desde=19:00) y [plan](https://cines-mcp.papertok-mugar123.workers.dev/v1/plan?ciudad=Sevilla&ida=15&vuelta=20&antelacion=10) |

## Probar con Instinct

Puedes pegar este mensaje en la conversación con el agente.

> Consulta el servidor MCP público de CINES en https://cines-mcp.papertok-mugar123.workers.dev/mcp. Usa `buscar_sesiones` con `ciudad` igual a Salamanca, `cine` igual a OCINE Tormes y `fecha` igual a hoy. Indica el total, agrupa las horas por película e incluye los avisos. Comprueba que `servidor` sea `cines`. Si solo puedes leer páginas web, consulta https://cines-mcp.papertok-mugar123.workers.dev/v1/sesiones?ciudad=Salamanca&cine=OCINE%20Tormes&fecha=hoy&limite=50

Cada consulta funciona por separado. Que un agente pueda consultar el servicio no implica que lo guarde de forma permanente ni que vaya a enviar avisos.

## Herramientas

| Herramienta | Ruta GET | Parámetros |
|---|---|---|
| `cines_cerca` | `/v1/cines` | `ciudad` y, opcionalmente, `radio` y `cine`. |
| `buscar_sesiones` | `/v1/sesiones` | Los anteriores más fecha, título, formatos, horas, trayectos y paginación. |
| `plan_movie` | `/v1/plan` | Los mismos que la búsqueda. Recomienda el primer pase compatible de la página. |

- **Lugar.** Indica un municipio español. Si es ambiguo, añade la provincia tras una coma. El radio va de 0,1 a 25 km y vale 10 km por defecto. Las distancias parten de la referencia municipal.
- **Fecha y horario.** `fecha` admite `hoy`, `mañana` o una fecha ISO dentro de los 14 días que empiezan hoy. `desde` y `hasta` acotan la hora de inicio en formato `HH:MM`. Se omiten los pases ya comenzados y aquellos para los que ya es tarde para salir. Se usa la hora local de la Península o de Canarias.
- **Selección.** `pelicula` y `cine` aceptan texto. `formato` admite `VOSE`, `IMAX`, `4DX`, `Dolby`, `3D` y `doblada`. Las etiquetas separadas por comas se exigen juntas.
- **Planificación.** `ida` y `vuelta` indican minutos de viaje, entre 0 y 600 por trayecto. `antelacion` y `margen` van de 0 a 180 minutos. El margen para publicidad y tráileres vale 15 por defecto. `antes_de` fija la hora máxima de regreso en formato `HH:MM` o `YYYY-MM-DDTHH:MM`. Si falta la duración, CINES omite la hora de fin y excluye el pase cuando se exige una hora de regreso.
- **Páginas.** `limite` vale 10 por defecto, con un máximo de 50. `inicio` indica cuántos resultados saltar. Consulta `total_encontrado`, `hay_mas` y `avisos` antes de resumir la respuesta.

## Ejemplos reproducibles

Los clientes MCP pueden llamar a `initialize`, enviar `notifications/initialized` y consultar `tools/list`. El servidor también acepta una petición de lectura directa sin identificador de sesión. La ruta `/mcp` requiere POST y devuelve HTTP 405 si se abre con GET.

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

La aplicación pública consulta CarteleraCines.es con la referencia del municipio, el radio, el nombre de la localidad y la fecha. Usa también las fichas públicas de Multicines Béjar, Van Dyck Salamanca y Tu Cine para las dos sedes de OCINE indicadas en la [guía del catálogo](recintos.md). Puede consultar fichas de películas para completar la duración. La primera consulta de Salamanca puede tardar varios segundos mientras se comprueban las dos fichas del centro.

Se conservan temporalmente datos públicos de las fuentes. El directorio caduca en una hora, los horarios en 15 o 30 minutos y las duraciones en 24 horas. La aplicación no guarda conversaciones ni crea perfiles. Cloudflare procesa la conexión y aplica límites de peticiones por IP. Si recibes HTTP 429, espera un minuto. Para evitar exponer información privada, no envíes credenciales ni datos personales, tampoco en los parámetros de una URL.

Para Letterboxd, agendas, avisos, coordenadas, rutas automáticas, precios, instalaciones y enlaces de compra utiliza el [servidor local](mcp.md). El servicio público no reserva ni confirma butacas.

## Desarrollo

El adaptador HTTP se ejecuta en el entorno JavaScript de Workers. El paquete Python genera sus datos de municipios, enlaces y correcciones sin leer el perfil del usuario. La instalación de la CLI solo requiere las dependencias de Python.

El despliegue usa la caché HTTP y dos límites de frecuencia por IP. No necesita una base de datos en la nube, claves privadas ni acceso al ordenador del usuario. Los límites por IP son independientes de las [cuotas de Cloudflare Workers](https://developers.cloudflare.com/workers/platform/limits/). Si alojas tu propia instancia, comprueba el plan y el consumo de tu cuenta antes de compartir la URL.

Con las dependencias de desarrollo y Node.js 22.12 o posterior, ejecuta `make check-remoto`. Para probar con Wrangler en tu equipo, después de generar los datos, usa `cd remoto` y `wrangler dev --local`. La prueba local de consultas reales usa Internet. El despliegue no se ejecuta al instalar CINES ni al pasar las pruebas.

Los municipios son una obra derivada de NGMEP (ign.es) e IGR-PO (scne.es) bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Consulta la [procedencia y transformaciones](municipios.md).
