# CINES

[![CI](https://github.com/mugar123/cines/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mugar123/cines/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)
[![MCP público en Cloudflare](https://img.shields.io/badge/MCP_p%C3%BAblico-9_herramientas-F48120.svg)](docs/remoto.md)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-24292f.svg)](LICENSE)
[![MCP local](https://img.shields.io/badge/MCP_local-11_herramientas-2f6b55.svg)](docs/mcp.md#servidor-local-opcional)

**Consulta la cartelera de España desde tu agente.** Compara cines, horarios y precios, y descubre qué sesión te permite volver a casa a tiempo.

> Vivo por Malasaña, cerca de la plaza del Dos de Mayo. ¿Qué puedo ver mañana en VOSE a menos de dos kilómetros? Quiero estar de vuelta antes de las 23:30. Compara los horarios y dime qué precios puedes confirmar.

[**Conectar mi agente**](https://cines-mcp.papertok-mugar123.workers.dev/developers/mcp/cines) · [Probar una consulta en el navegador](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/buscar_sesiones?ciudad=Madrid&fecha=manana&desde=19:00&limite=5) · [Instalar la CLI](#instalación)

## Conectar CINES

Añade un servidor llamado `cines` con transporte **MCP Streamable HTTP** y pega esta URL.

```text
https://cines-mcp.papertok-mugar123.workers.dev/mcp
```

El servidor público de Cloudflare es de solo lectura y funciona con tu ordenador apagado. No necesitas instalar nada, registrarte ni usar una clave de API.

[Codex y Claude Code](#codex-y-claude-code) · [Instinct y otros agentes web](#instinct-y-otros-agentes-web) · [Servidor local](docs/mcp.md#servidor-local-opcional) · [Cobertura y privacidad](#cobertura-y-privacidad)

## Qué puedes preguntarle

| Pregunta | Herramientas del MCP público |
| --- | --- |
| ¿Qué cines hay cerca de mí y qué instalaciones tienen? | `cines_cerca`, `get_cinema` |
| ¿Qué estrenos hay esta semana y cuánto dura cada película? | `get_releases`, `get_movie` |
| ¿Dónde la ponen esta tarde en VOSE y cuánto cuesta? | `buscar_sesiones`, `get_prices` |
| Si salgo a las 19:00, ¿qué sesión me viene mejor? | `plan_movie`, `compare_sessions` |
| ¿Me pasas el enlace para comprar la entrada de las 20:30? | `get_ticket_link` |

Los precios son orientativos y dependen de la tarifa publicada por cada cine. Para pedir una entrada, usa el título completo de la cartelera. Si solo recuerdas parte del nombre, CINES puede sugerirte hasta tres títulos. El enlace de taquilla aparece cuando se identifica un único pase con una URL válida. La compra se completa en la web del vendedor.

Para ajustar el plan, indica minutos de ida y vuelta y franjas ocupadas. Con tu permiso, el agente también puede aportarlos desde sus propias herramientas. El [MCP local](docs/mcp.md#servidor-local-opcional) permite usar tu lista de Letterboxd, programar avisos y conectar Google Calendar y Google Routes en tu equipo.

**Si el agente solo te enseña diez pases**, pídele que empiece con `inicio=0`, compruebe `total_encontrado` y lea las páginas restantes mientras `hay_mas` sea verdadero. Para buscar una sesión concreta, indica el cine y la fecha desde el principio. [Cómo recorrer la cartelera](docs/remoto.md#filtros).

## Codex y Claude Code

Usa el bloque de tu agente en macOS, Linux o Windows. Si ya hay un servidor llamado `cines`, comprueba el transporte con `mcp get` y sigue la [guía de cambio a Cloudflare](docs/mcp.md#cambiar-una-conexión-existente).

**Codex**

```sh
codex mcp add cines --url https://cines-mcp.papertok-mugar123.workers.dev/mcp
codex mcp get cines
```

**Claude Code** para todos los proyectos de tu usuario

```sh
claude mcp add --transport http --scope user cines https://cines-mcp.papertok-mugar123.workers.dev/mcp
claude mcp get cines
```

Abre una sesión nueva y prueba esta petición.

> Busca una película para mañana en Madrid, en VOSE y a menos de cinco kilómetros del centro. Puedo salir a las 19:00 y tengo que volver antes de las 23:30. Cuenta 15 minutos de ida y 20 de vuelta. Dime si falta algún dato.

Si ya usas la CLI, `cines mcp --url` imprime la dirección del servicio. Para leer tus pendientes, conectar directamente Google Calendar o programar avisos, configura [`cines-local`](docs/mcp.md#servidor-local-opcional). Sus 11 herramientas usan el perfil del equipo. Las consultas a Cloudflare no acceden a él.

## Instinct y otros agentes web

Si el agente puede abrir enlaces pero no permite instalar conectores MCP, pega este mensaje en el chat. La guía le indica cómo consultar CINES por HTTP.

```text
Cuando te pregunte por cine en España, consulta las URL de https://cines-mcp.papertok-mugar123.workers.dev/developers/instinct.md y comprueba la fecha, la fuente y los avisos antes de responder.
```

Puedes probar [una consulta de Madrid para mañana desde las 19:00](https://cines-mcp.papertok-mugar123.workers.dev/mcp/cines/buscar_sesiones?ciudad=Madrid&fecha=manana&desde=19:00) o abrir la [ficha de CINES](https://cines-mcp.papertok-mugar123.workers.dev/developers/mcp/cines). En un cliente con conectores MCP, añade la URL de Cloudflare por HTTP sin autenticación.

| Conexión | Qué puedes hacer |
|---|---|
| [Cloudflare](docs/remoto.md) | Nueve herramientas para buscar cines, sesiones y estrenos, ver fichas, comparar precios y pases, planificar y localizar la taquilla. |
| [Servidor local](docs/mcp.md) | Las nueve consultas y dos herramientas ligadas a Letterboxd para consultar pendientes y crear avisos. |

En Cloudflare, el agente puede aportar minutos de viaje y franjas ocupadas con tu permiso. Las integraciones directas de CINES con Google Calendar y Google Routes usan tu configuración local. No compartas credenciales, tu dirección ni el contenido de tu calendario. Los pases publicados no garantizan que queden butacas.

## Instalación

La terminal devuelve JSON por defecto. Añade `--text` para leer los resultados en pantalla.

Necesitas [uv](https://docs.astral.sh/uv/) y Git. Puedes instalar CINES en macOS, Linux y [Windows](docs/windows.md) con la misma orden, sin cuenta de GitHub. uv puede gestionar Python 3.12 o posterior.

```sh
uv tool install git+https://github.com/mugar123/cines
cines --help
```

En PowerShell también se escribe `cines`. El instalador crea el lanzador `cines.exe`. Si la terminal no encuentra el comando, ejecuta `uv tool update-shell` y abre una terminal nueva.

Para actualizar, usa `uv tool upgrade cines` y reinicia los clientes MCP que tengas abiertos. Para desinstalar, pausa primero los avisos diarios si los activaste y ejecuta `uv tool uninstall cines`. Se conservan las preferencias.

## Inicio rápido

```sh
cines cinemas Sevilla --radius 4                             # Cines a 4 km o menos
cines search Málaga -d tomorrow --text                       # Cartelera de mañana
cines search Madrid "La odisea" --after 18:00 --vose          # Título, hora y versión
cines search Barcelona --format IMAX --arrive-by 23:30       # De vuelta antes de las 23:30
cines prices Valladolid --cinema Broadway -d tomorrow        # Tarifas orientativas
cines releases Valencia --limit 5                            # Estrenos de la zona
cines watch Sevilla -d tomorrow --once                       # Una lectura en JSON
```

**Pruébalo sin conexión.** En esta demostración ficticia tienes la tarde ocupada hasta las 19:00, tardas 15 minutos en llegar, 20 en volver y quieres estar en casa a las 23:30.

```sh
cines search Madrid "La última órbita" -d tomorrow --demo --vose --busy 17:00-19:00 --outbound 15 --return 20 --arrive-by 23:30 --text
```

Solo encaja una sesión. Este es el detalle que muestra la terminal.

```text
20:30  La última órbita · VOSE · IMAX
      Salas Mirador · Madrid · 2.40 km
      Salir 20:15 (15 min) · Fin previsto 22:33 · Vuelta 22:53 (20 min)
```

## Comandos

| Comando | Resultado |
| --- | --- |
| `cines cinemas CIUDAD` | Cines cercanos, con distancia e identificadores. |
| `cines cinema CIUDAD --cinema NOMBRE` | Ficha del recinto e instalaciones conocidas. |
| `cines prices CIUDAD` | Tarifas publicadas y condiciones conocidas para la fecha. |
| `cines search CIUDAD [PELÍCULA]` | Sesiones compatibles, salida del domicilio, fin y regreso estimados. |
| `cines releases CIUDAD` | Estrenos publicados para la zona. |
| `cines open CIUDAD PELÍCULA` | Enlace de taquilla de una sesión concreta. |
| `cines watch CIUDAD [PELÍCULA]` | Una línea JSON al iniciar y otra cuando cambia el resultado. |
| `cines watchlist CIUDAD` | Películas de tu lista que tienen pases en la zona. |
| `cines alerts CIUDAD` | Coincidencias nuevas desde la última consulta de avisos. |
| `cines letterboxd` · `cines config` | Vinculación de la exportación y preferencias locales. |
| `cines calendario` · `cines avisos` | Conexión con el calendario y gestión de avisos diarios. |
| `cines catalogo listar` | Propuestas de recintos de Castilla y León para revisar. |
| `cines mcp --url` | Imprime la URL de Cloudflare para conectar un agente. |
| `cines mcp` | Servidor MCP por entrada y salida estándar. |

Usa `cines help COMANDO` para abrir la guía de un comando. Por ejemplo, `cines help search` y `cines search --help` muestran las mismas opciones. También puedes usar los alias de las consultas.

```sh
cines cerca --ciudad Sevilla --radio 4
cines buscar "La odisea" --ciudad Madrid --desde 18:00 --vose
cines hoy --ciudad Barcelona --formato IMAX --texto
cines estrenos --ciudad Valencia --fecha mañana
```

## Buscar sesiones

### Lugar y película

El [índice de municipios](docs/municipios.md) reconoce `Málaga` y `Malaga`, nombres cooficiales y localidades con provincia. Por defecto, la distancia se mide en línea recta desde la referencia del municipio. Para elegir otro punto, sustituye la ciudad por `--coords LATITUD,LONGITUD`.

```sh
cines cinemas Madrid --radius 10
cines cinema Madrid --cinema "Renoir Retiro" --text
cines search --coords 40.4168,-3.7038 --radius 3 --limit 5
```

`--cinema` admite parte del nombre. Para elegir un recinto sin ambigüedad, pasa su `recinto_id` de `cinemas` a `--venue`. Puedes buscar por una parte del título. Para abrir la taquilla con `cines open`, escribe el título completo en castellano o en el idioma original. Si omites el título en `cines search`, verás la cartelera disponible.

Puedes guardar una ubicación para las siguientes consultas. Una ciudad o unas coordenadas explícitas tienen prioridad.

```sh
cines config set ciudad Madrid
cines config set radio 5
cines config ver
cines search --movie "La odisea" -d tomorrow
```

### Fechas, formatos y hora de vuelta

**¿Por qué salen tan pocas películas esta noche?** Al buscar para hoy, CINES solo muestra los pases a los que aún puedes llegar. Usa `cines cinemas Salamanca` para ver las fichas cercanas y `cines search Salamanca -d tomorrow --limit 100` para consultar hasta 100 sesiones de mañana. El límite habitual es 10. En JSON, `total_encontrado` indica cuántas sesiones cumplen los filtros antes de aplicar ese límite.

Para recorrer una cartelera grande, usa `--offset` o `--inicio`. Si la primera página indica `hay_mas: true`, aumenta el desplazamiento con el número de sesiones que ya has leído.

```sh
cines search Madrid -d tomorrow --limit 100 --offset 0
cines search Madrid -d tomorrow --limit 100 --offset 100
```

| Opción | Cómo se interpreta |
| --- | --- |
| `-d`, `--date` | `today`, `tomorrow`, `hoy`, `mañana` o `YYYY-MM-DD`, según la hora local del cine. |
| `--after 18:00 --before 21:00` | Franja de inicio de la sesión. |
| `--format VOSE,IMAX` | Exige las dos etiquetas. Se admiten también `4DX`, `Dolby`, `3D` y `doblada`. |
| `--format "SUB ESP"` | Busca subtítulos en español. Incluye VOSE y pases en los que solo se conoce el idioma de los subtítulos. Usa `--vose` si quieres exigir audio original. |
| `--busy 17:00-19:00` | Evita solapamientos con el plan completo. Admite varios intervalos y pares de instantes RFC 3339 separados por `/`. |
| `--outbound 15 --return 20` | Minutos de viaje en cada sentido. El valor inicial es cero. |
| `--arrive-early 10` | Llegar al cine diez minutos antes del pase. Admite de 0 a 180 minutos, con 0 por defecto. |
| `--buffer 10` | Minutos para anuncios y tráileres. El valor inicial es 15. |
| `--arrive-by 23:30` | Hora máxima de regreso. Si vuelves al día siguiente, usa `YYYY-MM-DDTHH:MM`. |

CINES suma la duración y el margen a la hora anunciada para estimar el final. Si falta la duración y el filtro necesita conocer el final, se descarta la sesión. La salida conserva el día y el desfase horario de la península o Canarias.

### Calendario y rutas opcionales

Para consultar tu calendario principal, sigue la [guía de Google Calendar](docs/calendario.md) y añade `--calendar`. Solo se piden intervalos ocupados. Si prefieres indicar tus horarios a mano, usa `--busy`.

```sh
cines calendario estado
cines search Madrid -d tomorrow --calendar --outbound 15 --return 20
```

Para estimar los trayectos con [Google Maps](docs/rutas.md), configura `CINES_MAPS_KEY`, indica el origen con `--coords` y elige `--mode walk`, `--mode drive` o `--mode transit`. Por ejemplo, para llegar andando diez minutos antes de la película y volver al punto de partida como tarde a las 23:30, usa

```sh
cines search --coords 40.4168,-3.7038 -d tomorrow --after 19:00 --mode walk --arrive-early 10 --arrive-by 23:30 --text
```

Google recibe el origen y el destino. Se calculan hasta cinco opciones, con una petición por trayecto y posibles costes. En coche se excluyen el aparcamiento y el tráfico en tiempo real. También puedes combinar `--arrive-early` con tiempos de ida y vuelta manuales.

## Entradas

```sh
cines open Madrid "La odisea" -d tomorrow --cinema Renoir --time 20:30 --no-browser
```

`open` necesita una única sesión con enlace válido. `--limit 1` no resuelve una selección ambigua. En una terminal interactiva abre el navegador. Usa `--no-browser` para obtener el enlace o `--browser` para abrirlo desde un script. Algunos enlaces son de afiliación. CINES nunca compra entradas.

## Pendientes y avisos

### Vincular los pendientes de Letterboxd

Descarga tu exportación en [Settings → Data de Letterboxd](https://letterboxd.com/settings/data/) y guarda el ZIP `letterboxd-*.zip` o `watchlist.csv` en una carpeta dedicada. Sustituye la ruta del ejemplo por la tuya.

```sh
cines letterboxd vincular "./mis-pendientes"
cines letterboxd estado
cines watchlist Madrid -d tomorrow --vose
cines alerts Madrid -d tomorrow --releases
```

CINES lee la exportación local más reciente en cada consulta. Para actualizar la lista, guarda una exportación nueva en la misma carpeta. También puedes vincular un ZIP o CSV concreto. La aplicación no inicia sesión en Letterboxd. Solo lee `watchlist.csv` y cruza el título y el año en tu equipo. Consulta cómo [resolver traducciones y homónimos](docs/pendientes.md). `cines letterboxd desvincular` quita la vinculación y las equivalencias sin borrar tus archivos.

### Seguir novedades

- **`alerts`** muestra las coincidencias la primera vez y recuerda cada película por zona. `--releases` limita la búsqueda a estrenos. Los [avisos diarios](docs/avisos.md) son opcionales en macOS y Windows.
- **`watch`** observa los cambios en la terminal hasta pulsar Ctrl+C. Consulta cada diez minutos de forma predeterminada, con un mínimo de cinco. Admite `--watchlist` y `--once`. No consulta calendarios ni rutas.

```sh
cines watch Madrid "La odisea" -d tomorrow --vose --interval 10m
```

## Salida y errores

Las consultas escriben JSON en la salida estándar. `watch` emite un objeto por línea. Para ver solo la primera sesión de la demostración, puedes usar [jq](https://jqlang.org/).

```sh
cines search Madrid "La última órbita" --demo --vose -d 2027-01-15 --after 19:00 --return 20 | jq '.sesiones[0] | {cine, inicio, fin_estimado, regreso_estimado}'
```

```json
{
  "cine": "Salas Mirador",
  "inicio": "2027-01-15T20:30:00+01:00",
  "fin_estimado": "2027-01-15T22:33:00+01:00",
  "regreso_estimado": "2027-01-15T22:53:00+01:00"
}
```

Una consulta sin coincidencias puede terminar correctamente. Revisa `avisos` para distinguir un resultado vacío de una cobertura parcial. Los errores se escriben en JSON en la salida de error.

| Código | Significado |
| --- | --- |
| `0` | Consulta correcta. |
| `1` | Fallo general. |
| `2` | Argumentos o uso incorrectos. |
| `5` | Proveedor no disponible o tiempo agotado. |
| `7` | Formato de respuesta incompatible. |
| `130` | Interrupción del proceso. |

## Cobertura y privacidad

CINES es un proyecto independiente. Consulta [CarteleraCines.es](https://www.carteleracines.es/), las webs de los cines y [Tu Cine](https://tucine.app/). Comprueba el pase y la tarifa con el exhibidor antes de salir.

**¿Falta una sesión?** Prueba con la fecha y el nombre del cine. Si buscas para hoy, verás los pases a los que aún puedes llegar. Una lista vacía puede significar que ya han empezado, que el cine aún no ha publicado esa fecha o que ha fallado una fuente.

```sh
cines cinemas Salamanca
cines search Salamanca --cinema "Van Dyck" -d tomorrow
cines search "Santa Marta de Tormes" --cinema "OCINE Tormes" -d tomorrow
```

- **Horarios.** CINES consulta directamente las [webs de varios exhibidores](docs/cobertura.md) y puede contrastar la fuente general con Tu Cine en 213 recintos identificados. En una búsqueda amplia revisa hasta cinco de esas fichas, empezando por los cines sin pases. El campo `sin_confirmar` señala sesiones que conviene verificar con el cine.
- **Canarias.** Las horas se expresan en la zona del cine. En [Multicines Tenerife](https://multicinestenerife.com/cartelera-tenerife) se distingue el inicio de una charla del horario de un pase ordinario. La duración de la película puede dejar fuera el coloquio.
- **Fechas sin pases.** El cine puede anunciar sesiones antes de que aparezcan en la guía. Si pides una fecha posterior al último día con pases en Tu Cine, encontrarás ese día y un enlace de consulta en `avisos`. Un resultado vacío por sí solo no confirma que el cine cierre.
- **Consultas desde una red compartida.** El servicio público admite 15 consultas de datos por minuto y dirección IP. Si recibes `429`, espera el tiempo indicado en `Retry-After` antes de volver a intentarlo. [Límites y caché del servicio](docs/remoto.md#cobertura-y-privacidad).
- **Versiones y salas.** Dos sesiones a la misma hora pueden tener distinto idioma, sala o taquilla. Si falta la versión, no presupongas que está doblada. Selecciona un pase concreto para pedir el enlace de compra.
- **Duración.** Si la ficha actual del cine confirma el metraje de la sesión, CINES usa ese dato. Si quedan cifras distintas, las muestra en `duraciones_publicadas` y estima la vuelta con la mayor. Sin duración, no calcula la hora de fin.
- **Cobertura.** La fuente general devuelve hasta 50 cines cercanos y se consultan hasta seis localidades. Algunas salas solo tienen ficha y enlace oficial. Los [criterios del directorio](docs/recintos.md) explican cómo se identifican cambios de nombre y posibles duplicados como los de Van Dyck en Salamanca.

Hay tarifas de adulto para **15 cines**. CINES consulta las de cuatro Renoir, Verdi Madrid, Béjar, Broadway, Golem Yamaguchi, NUMAX, Cristal y 7 Infantes. Las de Myrtea, Axion Córdoba, Multicines Tenerife y OCINE Premium 7 Palmas son [referencias fechadas](docs/cobertura.md#cuándo-se-actualizan-los-datos) que caducan a los 30 días. Comprueba los suplementos y las condiciones del pase antes de comprar.

Hay detalles por sala para cuatro cines Renoir e información del edificio en Béjar y [otras seis sedes](docs/cobertura.md#salas-y-aforo). Los [enlaces de las cadenas](docs/cadenas.md) permiten comprobar la programación en la web del exhibidor. Los [plazos de actualización](docs/cobertura.md#cuándo-se-actualizan-los-datos) dependen de la fuente y del tipo de consulta.

[CarteleraCines.es](https://www.carteleracines.es/mcp-privacy.html) recibe la ubicación de búsqueda, el radio, las localidades, la fecha y, cuando corresponda, el título solicitado. La lista de pendientes se procesa en el equipo. Si usas franjas ocupadas con Cloudflare, el Worker las utiliza para filtrar los pases de esa petición sin enviarlas al proveedor. El agente recibe los resultados de las herramientas que utiliza.

La configuración puede incluir la ubicación, la ruta de exportación y las equivalencias de títulos. Se guarda en `~/Library/Application Support/cines` en macOS, `$XDG_CONFIG_HOME/cines` o `~/.config/cines` en Linux y `%LOCALAPPDATA%\cines` en Windows. `CINES_HOME` permite elegir otra carpeta.

## Desarrollo y contribuciones

```sh
uv sync
uv run cines --help
uv run python -m unittest discover -s tests
uv run python scripts/test_mcp.py
uv build --wheel
```

Consulta la [guía de desarrollo](docs/compilacion.md), el [plan del proyecto](PLAN.md) y el [proceso para proponer un cine](docs/altas.md). Si detectas un horario erróneo, indica el recinto, la localidad, la fecha y la fuente pública. Omite direcciones personales, credenciales y exportaciones privadas.

La sintaxis de los comandos y la organización de esta guía se inspiran en [Renfe CLI](https://github.com/luisgonzaleznf/renfe-cli).

## Licencia

El código original de CINES se distribuye bajo la [licencia MIT](LICENSE).

Los [datos municipales](docs/municipios.md#reconocimiento-y-licencia), el [registro de Castilla y León](docs/altas.md) y las [fuentes locales](docs/recintos.md#fuentes-locales-y-atribución) mantienen sus licencias y atribuciones. Las carteleras, tarifas y demás contenidos de [los exhibidores y proveedores](docs/recintos.md) conservan sus propias condiciones.
