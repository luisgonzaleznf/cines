# CINES MCP

## Conectar un agente a Cloudflare

Usa `cines` como nombre del servidor y `https://cines-mcp.papertok-mugar123.workers.dev/mcp` como URL de **Streamable HTTP**. Es la opción por defecto para los agentes. El [servicio de lectura](remoto.md) funciona sin instalar CINES y sin mantener el equipo encendido. Ofrece [nueve herramientas públicas](remoto.md#herramientas). Las dos exclusivas del equipo son `get_watchlist` y `create_alert` porque dependen de la lista local de Letterboxd. Para horarios de agenda y trayectos, el agente aporta [solo la disponibilidad y los minutos de viaje](remoto.md#cobertura-y-privacidad), con permiso. Evita enviar direcciones particulares, credenciales o detalles de eventos.

Para [Codex](https://learn.chatgpt.com/docs/extend/mcp?surface=cli), usa lo siguiente en macOS, Linux o PowerShell.

```sh
codex mcp add cines --url https://cines-mcp.papertok-mugar123.workers.dev/mcp
codex mcp get cines
```

En [Claude Code](https://code.claude.com/docs/en/mcp), este registro sirve para todos tus proyectos. Omite `--scope user` para limitarlo al proyecto local.

```sh
claude mcp add --transport http --scope user cines https://cines-mcp.papertok-mugar123.workers.dev/mcp
claude mcp get cines
```

Abre una sesión nueva y pide «Consulta CINES y dime qué sesiones hay mañana en Sevilla después de las 19:00. Incluye los avisos». Comprueba que el cliente muestra `http` o `streamable_http` y la URL anterior. Si el agente solo puede abrir enlaces web, usa [las consultas HTTPS](remoto.md#probar-con-instinct).

## Cambiar una conexión existente

Comprueba la conexión con `codex mcp get cines` o `claude mcp get cines`. Si apunta a la URL de arriba, ya está lista. Si ejecuta `cines mcp`, guarda la configuración local que quieras conservar.

- En Codex, la orden `codex mcp add cines --url …` actualiza la entrada llamada `cines`.
- En Claude Code, si `cines` ya existe en tu ámbito de usuario y quieres sustituirlo, ejecuta `claude mcp remove cines --scope user` antes de añadir la URL. Si pertenece a otro ámbito, revisa su configuración en ese ámbito. Una entrada con el mismo nombre en el proyecto puede tener prioridad.

Para desvincular el registro de usuario, usa `codex mcp remove cines` o `claude mcp remove cines --scope user`. Quitar el registro no borra el perfil ni pausa los avisos del equipo.

## Servidor local opcional

Para usar Letterboxd, calendarios, rutas y avisos, instala la CLI con `uv tool install git+https://github.com/mugar123/cines`. Si ya está instalada, actualízala con `uv tool upgrade cines`. `cines mcp --url` imprime la dirección pública sin conectarse a la red. `cines mcp` conserva el transporte local por entrada y salida estándar.

Registra el servidor local con el nombre `cines-local`. Si mantienes ambos, pide al agente que use `cines` para consultas públicas y `cines-local` cuando necesite tu perfil. En macOS o Linux, elige la orden de tu cliente.

```sh
codex mcp add cines-local -- "$(command -v cines)" mcp
claude mcp add --transport stdio --scope user cines-local -- "$(command -v cines)" mcp
```

En [Windows](windows.md#consultar-el-cine-y-enlazar-un-agente) usa la ruta de `cines.exe`. El cliente inicia el proceso local cuando lo necesita. No hace falta abrir un puerto.

### Prueba sin servicios externos

En tu cliente usa el ejecutable que indica `command -v cines` con los argumentos `["mcp", "--demo"]`. El perfil sigue siendo local. La demo simula los cines, las películas y los precios, y bloquea la instalación de avisos. Prueba esta petición.

> Busca «La última órbita» mañana en Madrid. Estoy ocupado de 17:00 a 19:00. Quiero VOSE y prefiero IMAX. Tengo 15 minutos de ida y 20 de vuelta. Quiero volver antes de las 23:30.

El agente puede llamar a `plan_movie` con estos argumentos.

```json
{
  "ciudad": "Madrid",
  "pelicula": "La última órbita",
  "fecha": "mañana",
  "ocupado": ["17:00-19:00"],
  "formato": "VOSE",
  "formato_preferido": "IMAX",
  "ida": 15,
  "vuelta": 20,
  "antes_de": "23:30",
  "criterio": "regreso",
  "limite": 3
}
```

Con los datos ficticios solo encaja el pase de Salas Mirador de las **20:30**. Saldrías a las 20:15, la película terminaría sobre las 22:33 y volverías a las 22:53. El cálculo incluye 15 minutos de anuncios y tráileres.

Para buscar subtítulos en español, pide `"formato": "SUB ESP"`. El filtro incluye las sesiones VOSE. Si quieres que la película se proyecte en versión original con subtítulos en español, usa `"formato": "VOSE"`.

## Las 11 herramientas locales

Las entradas y las respuestas están en español. Las diez primeras herramientas son de lectura. Solo `create_alert` puede cambiar la programación de avisos del equipo.

| Herramienta | Cuándo usarla | Argumentos de ejemplo |
|---|---|---|
| `cines_cerca` | Obtener salas y distancias. El filtro opcional `cine` admite parte del nombre o un nombre anterior completo. | `{"ciudad":"Salamanca","cine":"OCINE Tormes"}` |
| `buscar_sesiones` | Consultar pases, filtrar por horarios, formatos y agenda. | `{"ciudad":"Madrid","fecha":"mañana","desde":"20:00","formato":"VOSE"}` |
| `get_movie` | Consultar sinopsis, dirección, reparto, géneros, país, año, duración y clasificación. Si no coincide el título, año o ID, pide una aclaración. | `{"pelicula":"La odisea","anio":2026}` |
| `get_cinema` | Identificar un cine. Si hay varias coincidencias, elegir `cine_id`. Devuelve dirección y, si están disponibles, versiones de la fecha e instalaciones por sala. | `{"ciudad":"Madrid","cine":"Renoir Retiro","fecha":"mañana"}` |
| `get_releases` | Agrupar estrenos por película y distinguir fecha oficial y primera sesión publicada. Admite de 1 a 14 días. | `{"ciudad":"Madrid","dias":7,"solo_proximos":true}` |
| `get_watchlist` | Leer una página de la exportación local vinculada. Filtra por parte del título. El índice empieza en cero, con 20 resultados por defecto y 100 como máximo. | `{"titulo":"Orbit","inicio":0,"limite":10}` |
| `plan_movie` | Recomendar y explicar la primera opción. Devuelve tres por defecto. | `{"ciudad":"Madrid","fecha":"mañana","pendientes":true,"formato_preferido":"VOSE","criterio":"cercania"}` |
| `compare_sessions` | Comparar opciones de una fecha con la primera de la página. Devuelve diez por defecto. | `{"ciudad":"Madrid","fecha":"mañana","vuelta":20,"criterio":"regreso","limite":4}` |
| `get_prices` | Comparar tarifas orientativas de adulto no socio publicadas por las salas. | `{"ciudad":"Madrid","fecha":"mañana","radio":5}` |
| `get_ticket_link` | Localizar el enlace de una sesión inequívoca. Nunca abre el navegador ni compra entradas. | `{"ciudad":"Madrid","pelicula":"La odisea","cine":"Yelmo Ideal","fecha":"mañana","hora":"20:10"}` |
| `create_alert` | Previsualizar o instalar el aviso diario de novedades de la lista en macOS o Windows. | `{"hora":"10:00","silencio":"22:00-08:00","estrenos":true}` |

### Cómo comparar sin perder información

- `formato` exige todas las etiquetas. `formato_preferido` sitúa primero las sesiones que cumplen la preferencia. Con `criterio` elige `cercania`, `inicio`, `regreso` o `trayecto`. El último suma ida y vuelta. Los empates se resuelven por hora de inicio y distancia.
- `cines` y `peliculas` admiten listas de identificadores numéricos devueltos en `cine_id` y `pelicula_id`. Los filtros se aplican antes de pedir rutas. `max_ida_min` y `max_vuelta_min` requieren conocer el trayecto correspondiente. Sin tiempo de regreso solo se puede comprobar el fin de la película.
- En `compare_sessions`, una diferencia de inicio de +20 representa un pase veinte minutos más tarde. Una diferencia de −1,2 km indica que el cine está 1,2 km más cerca. Los tiempos desconocidos se omiten. Una duración manual de cero minutos se conserva.
- Para un fin de semana llama una vez por fecha y compara los resultados. Los horarios pertenecen a la zona del cine. Para exigir una vuelta pasada la medianoche utiliza una fecha y hora locales completas.
- Pasa la disponibilidad como intervalos en `ocupado` sin títulos ni asistentes. Usa `agenda` solo con autorización y Google Calendar configurado. `modo` requiere coordenadas y Google Routes, puede generar costes y tiene un máximo de cinco sesiones con ruta por búsqueda.
- Para [planificar el viaje con Google Maps](rutas.md), pide a `plan_movie`, `compare_sessions` o `buscar_sesiones` que use `antelacion` en minutos. Por ejemplo, con `{"coords":"40.4168,-3.7038","fecha":"mañana","desde":"19:00","modo":"transporte","antelacion":10,"antes_de":"23:30"}` comprueba `salir`, `llegar_antes_de`, `inicio`, `fin_estimado` y `regreso_estimado`. La antelación adelanta la salida. El margen de anuncios se suma al final.

### Fichas y tarifas locales

En `buscar_sesiones`, `plan_movie` y `compare_sessions`, indica `inicio: 0` para recibir `inicio` y `hay_mas` también en el servidor local. Usa hasta 100 sesiones por página. Conserva los filtros, el orden y la fecha. Suma el número de sesiones leídas a `inicio` mientras queden páginas. Si cambia `total_encontrado`, vuelve a empezar una vez. Si sigue cambiando, indica que el resultado es parcial.

Para Béjar, empieza por `cines_cerca` con `{"ciudad":"Béjar","radio":10}`. Usa el identificador de la respuesta en `get_cinema`, `get_prices` o `buscar_sesiones` con `{"ciudad":"Béjar","recinto_id":"es-bejar-multicines","fecha":"mañana"}`. Las herramientas de planificación, comparación y enlaces también admiten `recinto_id`.

La [cartelera de Béjar](https://www.multicinesbejar.com/) y [Broadway](https://cbroadway.net/broadway.html) aportan horarios y tarifas. Cuando están disponibles, `fuente_sesion` y `comprobado_en` identifican la verificación. Si no hay `entrada` puedes compartir `url_cartelera` como referencia. Las instalaciones generales de Béjar describen el edificio. Las gafas 3D se desglosan aparte de la tarifa. Consulta [las condiciones](https://www.multicinesbejar.com/precios) de los martes y festivos.

### Fuentes y límites

Cuando la consulta incluye las dos fichas de Van Dyck en Salamanca, CINES contrasta las sesiones con la [cartelera del cine](https://salamanca.cinesvandyck.com/cartelera). Para autorizar ese contraste en un agente con acceso a red restringido, permite GET por HTTPS a `salamanca.cinesvandyck.com`. La primera consulta puede tardar varios segundos. Se reutilizan las comprobaciones durante 30 minutos.

- Si hay un único pase compatible, `fichas_origen` identifica las dos fichas que lo anunciaban. Ya está contado una sola vez en `total_encontrado`. No vuelvas a sumar las fichas.
- CINES conserva los pases exclusivos y puede completar horarios de películas identificadas ese día. `fuente_sesion` enlaza la página consultada. Un nuevo horario nunca hereda el enlace de venta de otro pase.
- Si no se confirma la coincidencia, se conservan los resultados del proveedor. `sin_confirmar` y `posible_duplicado` indican qué debe comprobarse antes de recomendar el pase. Con un filtro que selecciona una sola ficha, se respeta esa selección. Van Dyck Tormes se trata por separado.

### Cómo interpretar una respuesta incompleta

- La [guía de cobertura](cobertura.md) distingue entre la programación de un cine y un horario añadido por otra guía. Comunica los avisos que afecten al plan y comprueba `sin_confirmar`. La ausencia de una sesión no demuestra que el cine esté cerrado.
- Si hay una fuente específica de idioma, `fuente_version` y `version_comprobada_en` permiten comprobarla. Una etiqueta 2D o 3D por sí sola no indica el idioma.
- Cuando aparezca `duraciones_publicadas`, indica el desacuerdo. El valor de `Cine` corresponde a la sala, con su enlace en `fuente_duracion_cine` y su fecha en `fecha_duracion_cine`. La estimación usa el metraje más largo. Si falta el metraje completo, omite la hora de vuelta y excluye la sesión de las consultas con hora límite.
- Al paginar, conserva la consulta y cambia solo `inicio`. Si cambia `total_encontrado`, vuelve a empezar una vez desde cero. Si se repite el cambio, avisa de que la lista es parcial.

### Otros proveedores y condiciones

- [CarteleraCines.es](https://www.carteleracines.es/mcp-privacy.html) aporta la cartelera. `get_releases` solo puede descubrir estrenos etiquetados con pases anunciados dentro del radio y las fechas. `solo_proximos` requiere una fecha de estreno posterior al día local de la consulta. Una preventa puede figurar antes del estreno.
- `get_cinema` consulta aforo, sonido e información de movilidad reducida por sala en [Princesa](https://www.cinesrenoir.com/cine/cines-princesa/salas/), [Renoir Retiro](https://www.cinesrenoir.com/cine/renoir-retiro/salas/), [Renoir Plaza de España](https://www.cinesrenoir.com/cine/renoir-plaza-de-espana/salas/) y [Renoir Floridablanca](https://www.cinesrenoir.com/cine/renoir-floridablanca/salas/). Es necesario confirmar qué sala corresponde a cada pase.
- `get_prices` admite [quince sedes](../README.md#cobertura-y-privacidad), incluidas [Renoir Madrid](https://www.cinesrenoir.com/precios/madrid/), [Renoir Barcelona](https://www.cinesrenoir.com/precios/barcelona/) y [Verdi Madrid](https://madrid.cines-verdi.com/precios). Ordena por tarifa no festiva. Los suplementos de formato se devuelven aparte. Antes de calcular un total comprueba las condiciones de la sesión, en especial las matinales y los estrenos. Muestra las condiciones y la tarifa de festivos cuando se publica. Si no se conoce el precio o cambia el formato de la web, omite el importe. El precio final lo determina la taquilla.
- `get_ticket_link` exige el título completo en español o en su idioma original. `sin_sesiones` indica que ninguna opción coincidió exactamente con los filtros. Si recibes `titulos_sugeridos`, confirma la película con el usuario antes de repetir la consulta. En `varias_sesiones`, concreta el cine, la hora y la versión. En `sin_enlace` hay un pase, pero falta un enlace verificado. Solo `disponible` incluye `entrada`. Los enlaces pueden ser de afiliación.
- Los conectores de exhibidores comparten con la CLI una caché SQLite con caducidad de 15 o 30 minutos para pases, 24 horas para tarifas y 30 días para instalaciones. El cliente de CarteleraCines.es conserva en memoria hasta doce respuestas de consultas públicas durante 30 segundos, sin escribirlas en disco. No almacena respuestas de Google ni la lista privada en esa caché. Si la fuente limita las solicitudes, deja pasar un tiempo antes de reintentar.

### Pendientes y avisos

Para consultar coincidencias sin transferir toda tu lista al agente, usa `pendientes: true` en la planificación o la búsqueda. `get_watchlist` entrega al agente los títulos y años de la página solicitada. Requiere la [exportación vinculada](pendientes.md), y no inicia sesión en Letterboxd.

`create_alert` usa la ubicación guardada y la exportación actual. Solo tras confirmar el horario con la persona, repite la llamada con los mismos valores y `"confirmar": true`. En macOS o Windows instala un único aviso diario. `estrenos: true` restringe los resultados a estrenos de tus pendientes. Si ya hay otro aviso activo lo conserva. Puedes consultar `cines avisos estado` y detenerlo con `cines avisos pausar`. Consulta la [guía de avisos](avisos.md) para conocer el historial y el horario de silencio.
