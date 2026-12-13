# CINES

**0.5.0 · CLI y servidor MCP para encontrar sesiones de cine en España**

Busca por película, zona, horario y formato. Calcula si puedes llegar, ver la película y volver antes de tu siguiente compromiso. La CLI y el agente utilizan el mismo planificador.

[Plan de implementación](PLAN.md) · [Cobertura](docs/cobertura.md) · [Calendario](docs/calendario.md) · [Pendientes](docs/pendientes.md) · [Avisos](docs/avisos.md) · [Windows](docs/windows.md) · [Desarrollo](docs/compilacion.md)

## Instalación

```sh
uv tool install git+https://github.com/mugar123/cines
```

Con [uv](https://docs.astral.sh/uv/concepts/tools/) y Git configurados, la misma orden instala CINES en macOS, Linux y [Windows](docs/windows.md). Si el repositorio es privado, Git necesita acceso por HTTPS. uv puede gestionar Python 3.12 o posterior y descarga las dependencias de la aplicación. La primera instalación requiere conexión. El programa y las 11 herramientas MCP se ejecutan en Python.

Desde cualquier carpeta puedes ejecutar

```sh
cines --help
cines cinemas Sevilla --radius 4
cines search Madrid "La odisea" -d tomorrow --after 20:00 --vose --limit 5
cines search Barcelona --format IMAX --arrive-by 23:30 --text
cines releases Valencia -d tomorrow
```

Si tu terminal no encuentra `cines`, ejecuta `uv tool update-shell` y abre otra terminal. Para actualizar usa `uv tool upgrade cines`. Para desinstalar usa `uv tool uninstall cines`. Si activaste los avisos diarios, páusalos antes de desinstalar. Se conservan las preferencias.

## Consultas para personas y agentes

La sintaxis de [Renfe CLI](https://github.com/luisgonzaleznf/renfe-cli) sirve de referencia. La búsqueda acepta ciudad y título entre comillas, o solo la ciudad para ver toda la cartelera. Con la ubicación ya guardada puedes usar `cines search --movie "La odisea"`.

- Las consultas devuelven JSON por defecto. Añade `--text` o `--texto` para leer el horario en la terminal. Se conserva `--json`.
- `-d` y `--date` admiten `today`, `tomorrow`, `hoy`, `mañana` y fechas `YYYY-MM-DD`. `--after` y `--before` acotan el inicio. `--arrive-by` limita la vuelta, incluidos los minutos de `--return`.
- `open` abre la taquilla si hay una única sesión con enlace válido y la salida es una terminal interactiva. `--no-browser` devuelve el enlace, `--browser` permite abrirlo desde un script. Nunca compra entradas. `--limit 1` no desambigua sesiones.
- `watch` muestra una línea JSON al empezar y otra cuando cambia el resultado. Repite cada diez minutos hasta Ctrl+C. El mínimo es cinco minutos. `--once` termina tras la primera consulta. No consulta la agenda ni las rutas. Puedes añadir `--watchlist` para filtrar por la exportación local.
- Para consultar la lista y sus novedades, usa `watchlist` y `alerts` tras vincular la exportación de Letterboxd.
- Los errores se escriben en JSON en la salida de error. El proceso devuelve 0 si tiene éxito, 1 para fallos generales, 2 para errores de uso, 5 si falla el proveedor o se agota el tiempo, 7 para una respuesta de cartelera incompatible y 130 si se interrumpe.

```sh
cines open Madrid "La odisea" -d tomorrow --cinema Renoir --time 20:30 --no-browser
cines watch Madrid "La odisea" -d tomorrow --vose --interval 10m
cines search Madrid "La última órbita" -d tomorrow --demo --text --vose \
  --busy 17:00-19:00 --outbound 15 --return 20 --arrive-by 23:30
```

El último comando usa datos ficticios de mañana en Madrid y funciona sin red. Hay una sola sesión compatible.

```text
20:30  La última órbita · VOSE · IMAX
      Salas Mirador · Madrid · 2.40 km
      Salir 20:15 (15 min) · Fin previsto 22:33 · Vuelta 22:53 (20 min)
```

## Consultar un cine por localidad

```sh
cines cinemas "Béjar" --radius 10
cines search Bejar -d tomorrow --outbound 10 --return 15 --text
cines prices Béjar -d tomorrow --text
cines cinema Béjar --cinema Multicines --text
```

La primera consulta obtiene la cartelera disponible. Terminal y MCP comparten la caché en tu equipo. En [Béjar](https://www.multicinesbejar.com/) y [Broadway Valladolid](https://cbroadway.net/broadway.html) se vuelve a comprobar la programación al consultar después de 30 minutos. Las tarifas se revisan a las 24 horas y las instalaciones a los 30 días. Si el exhibidor aún no publica ese día, prueba otra fecha. La ficha y el enlace oficial siguen disponibles aunque falten horarios o taquilla.

El [índice local de municipios](docs/municipios.md) admite nombres con y sin tilde, variantes cooficiales y provincia tras una coma. Para medir desde un punto concreto usa `--coords`. Usa `--venue` o `--recinto` con el `recinto_id` de `cinemas` para elegir un cine. El [catálogo de altas](docs/altas.md) permite proponer recintos y activar la revisión semanal de cambios en Castilla y León.

## Comandos en español

Para consultar datos reales hace falta conexión a Internet. La fuente general es [CarteleraCines.es](https://www.carteleracines.es/), complementada por las webs de los exhibidores. La cobertura y los horarios futuros dependen de las salas y del proveedor.

```sh
cines cerca --ciudad Sevilla --radio 4
cines buscar "La odisea" --ciudad Madrid --vose --desde 20:00
cines hoy --ciudad Barcelona --formato IMAX --json
cines estrenos --ciudad Valencia --fecha mañana
cines cartelera --coords 40.4168,-3.7038 --radio 3 --limite 5
cines buscar --help
```

Al buscar por nombre utiliza el título completo en castellano o en el idioma original. CINES rechaza resultados aproximados que no puede confirmar.

Es posible guardar la referencia y el radio localmente. Una ubicación explícita en la búsqueda tiene prioridad. Las coordenadas y la ciudad son alternativas. La distancia a una referencia geográfica no mide el recorrido por la calle.

```sh
cines config set ciudad Madrid
cines config set radio 5
cines config ver
cines hoy --desde 19:30 --hasta 22:00
```

## Vincular los pendientes de Letterboxd

La [política de acceso a la API](https://letterboxd.com/api-beta/) excluye actualmente los proyectos personales y los vinculados a LLM o GPT. CINES utiliza la exportación oficial. **La vinculación es con una carpeta local. No inicia sesión en Letterboxd.**

1. Elige una carpeta dedicada a tus exportaciones. Es posible vincularla vacía. También puedes vincular un ZIP concreto o el archivo `watchlist.csv`.
2. En un navegador de escritorio, abre [Settings → Data de Letterboxd](https://letterboxd.com/settings/data/) y solicita la [exportación de tu cuenta](https://support.letterboxd.com/hc/en-us/articles/15179196880911-Can-I-get-a-copy-of-my-account-data). Guarda el ZIP en la carpeta con un nombre que siga el patrón `letterboxd-*.zip`. Si el navegador lo descomprime, coloca `watchlist.csv` en la raíz de la carpeta.
3. Al volver a exportar, guarda el archivo en la misma carpeta. Cada consulta utilizará el archivo con la fecha de modificación más reciente. Si el archivo nuevo está dañado, se mostrará un error.

```sh
mkdir -p "$HOME/Documents/Cines-Letterboxd"
cines letterboxd vincular "$HOME/Documents/Cines-Letterboxd"
cines letterboxd estado
cines pendientes --ciudad Madrid --fecha mañana --vose
cines alertas --ciudad Madrid --fecha mañana --estrenos
```

La lista se cruza localmente con la cartelera de los municipios. CINES solo lee el contenido de `watchlist.csv` dentro del ZIP, sin descomprimir las reseñas ni enviar la lista al proveedor. La salida del agente incluye las coincidencias que selecciones. El fichero de pendientes se limita a 12 MiB.

La coincidencia automática exige título y año inequívocos. Para traducciones o estrenos en años diferentes, registra una equivalencia. En caso de homónimos puedes confirmar un identificador de cartelera. Consulta los [ejemplos de equivalencias](docs/pendientes.md).

```sh
cines letterboxd alias "The Odyssey" "La odisea"
cines letterboxd desvincular
```

Desvincular borra la ruta y las equivalencias de la configuración. Los originales y el historial de avisos se conservan. `alertas` registra una huella por película y zona para no repetirla. En la primera ejecución muestra las coincidencias actuales. En las siguientes devuelve únicamente las nuevas para el día solicitado. Sin `--estrenos` detecta también reposiciones.

### Avisos diarios en macOS y Windows

La programación viene desactivada. Con la ubicación guardada y una lista vinculada, puedes elegir una hora y un intervalo de silencio. Consulta la [guía de avisos](docs/avisos.md) antes de activarlos.

```sh
cines avisos activar --hora 10:00 --silencio 22:00-08:00 --estrenos
cines avisos estado
cines avisos pausar
```

### Probar pendientes antes de exportar

Desde la raíz de una copia del repositorio, la siguiente demostración utiliza un perfil temporal independiente para evitar cambios en tus preferencias.

```sh
(
  export CINES_HOME="$(mktemp -d)"
  cines letterboxd vincular ejemplos
  cines pendientes --demo --formato VOSE,IMAX
  cines alertas --demo
  cines alertas --demo
)
```

## Conectar un agente

CINES ofrece **11 herramientas MCP**. Puedes elegir un cliente o registrar el servidor en ambos. El ejecutable de uv debe seguir disponible en esa ruta. Si ya lo habías registrado, actualiza con `uv tool upgrade cines` y vuelve a iniciar el cliente.

Para Codex, ejecuta desde cualquier carpeta

```sh
codex mcp add cines -- "$(command -v cines)" mcp
```

Para Claude Code, si quieres usarlo en todos tus proyectos

```sh
claude mcp add --transport stdio --scope user cines -- "$(command -v cines)" mcp
```

En otros clientes MCP por entrada y salida estándar, usa la ruta de `command -v cines` y los argumentos `["mcp"]`. Para probar con datos ficticios usa `["mcp","--demo"]`.

| Objetivo | Herramientas |
|---|---|
| Buscar cines y horarios en España | `cines_cerca`, `buscar_sesiones` |
| Consultar fichas, estrenos y pendientes | `get_movie`, `get_cinema`, `get_releases`, `get_watchlist` |
| Elegir según disponibilidad, formato y trayectos | `plan_movie`, `compare_sessions` |
| Consultar tarifas orientativas y obtener el enlace de una sesión | `get_prices`, `get_ticket_link` |
| Previsualizar o instalar el aviso diario en macOS o Windows | `create_alert` |

Consulta la [guía de herramientas y ejemplos MCP](docs/mcp.md). Diez herramientas son de lectura. Solo `create_alert` instala una tarea cuando se confirma expresamente. Los precios se consultan en las páginas oficiales de las salas compatibles. Nunca se compran entradas desde el agente.

Ejemplo de petición al agente

> ¿Qué tengo en mis pendientes mañana en Madrid? Busca VOSE a menos de cinco kilómetros. Estoy ocupado hasta las siete. Calcula 15 minutos de ida y 20 de vuelta. Quiero estar de vuelta a las 23:30.

Los campos de `buscar_sesiones` para esa petición serían los siguientes.

```json
{
  "ciudad": "Madrid",
  "radio": 5,
  "fecha": "mañana",
  "pendientes": true,
  "formato": "VOSE",
  "desde": "19:00",
  "ocupado": ["00:00-19:00"],
  "ida": 15,
  "vuelta": 20,
  "antes_de": "23:30"
}
```

El servidor no permite al agente elegir rutas de archivos, modificar la vinculación, comprar entradas ni crear eventos.

## Agenda, trayectos y hora de vuelta

- `--ocupado` acepta intervalos locales como `18:00-19:30`. Puedes repetirlo. Para fechas distintas o zonas diferentes usa dos instantes RFC 3339 separados por una barra, por ejemplo `2026-12-13T23:40:00+01:00/2026-12-14T00:15:00+01:00`. El agente puede facilitar estos bloques a partir de su conector de calendario.
- `--desde` y `--hasta` filtran la hora de inicio. `--antes-de` limita la vuelta. Para un límite al día siguiente, indica la fecha local completa, por ejemplo `2026-12-14T00:45`.
- El fin previsto suma a la hora publicada la duración de la película y 15 minutos de anuncios y tráileres. Ajusta `--margen` entre 0 y 180. Si falta duración se omite la sesión cuando haga falta calcular disponibilidad.
- `--ida` y `--vuelta` se expresan en minutos y valen cero por defecto. Un intervalo ocupado que coincida con cualquier parte del plan descarta la sesión. Puedes encadenar dos planes que solo comparten un instante en el límite.
- `--formato VOSE,IMAX` exige ambas etiquetas. También se admiten 4DX, Dolby, 3D y doblada. Los campos vacíos no confirman ningún formato.
- La fecha corresponde al cine. La salida JSON incluye el desfase horario de la península o Canarias y conserva el día real del regreso.

### Conectores opcionales de Google

CINES puede renovar el acceso de solo disponibilidad mediante el llavero de macOS o DPAPI en Windows. Sigue la [guía de conexión](docs/calendario.md) para crear el cliente OAuth de escritorio. Los adaptadores se han probado con respuestas simuladas. No pegues claves en el chat ni en los argumentos de la terminal.

```sh
cines calendario conectar /ruta/privada/cliente.json
cines calendario estado
cines cartelera --ciudad Madrid --fecha mañana --agenda --ida 20 --vuelta 20
```

| Opción | Variable en el entorno del proceso | Alcance |
|---|---|---|
| `--agenda` | `CINES_GOOGLE_TOKEN` | Alternativa al llavero. Token de usuario vigente con acceso a [FreeBusy](https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query), por ejemplo con el permiso `calendar.freebusy`. Solo usa el calendario principal. Los tokens de la variable se renuevan externamente. |
| `--modo pie`, `coche` o `transporte` | `CINES_MAPS_KEY` | Clave con [Google Routes](https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes) habilitado. Requiere coordenadas. Envía el origen y el destino a Google y puede generar costes. |

La búsqueda con rutas consulta hasta cinco sesiones, con una petición de ida y otra de vuelta por sesión. El transporte público utiliza horas de llegada y salida. La conducción excluye el tráfico en tiempo real y el aparcamiento. Las rutas peatonales están en beta y pueden omitir aceras o caminos. Puedes evitar ambas integraciones utilizando únicamente intervalos y minutos.

## Privacidad y cobertura

La [medición de cobertura](docs/altas.md#resultados-de-las-auditorías) documenta 22 de 40 recintos localizados y 279 pases publicados para el 15 de diciembre de 2026. Es una muestra puntual. El [contraste de 14 días](docs/comparacion.md) sigue pendiente. Los [enlaces de 29 sedes](docs/cadenas.md) permiten consultar al exhibidor. Las tarifas numéricas cubren cinco sedes de Renoir y Verdi, más Béjar y Broadway. Los detalles por sala cubren cuatro cines Renoir. Béjar aporta información general del edificio.

- En macOS la configuración se guarda en `~/Library/Application Support/cines`, en Linux en `$XDG_CONFIG_HOME/cines` o `~/.config/cines` y en Windows en `%LOCALAPPDATA%\cines`. `CINES_HOME` permite elegir otra carpeta. La configuración puede incluir ubicación, ruta de exportación y equivalencias. El historial de avisos usa huellas locales. Los ficheros se crean con permisos de usuario.
- La [cartelera](https://www.carteleracines.es/mcp-privacy.html) recibe la ciudad o las coordenadas y el radio para encontrar cines. Después recibe las localidades, la fecha y, cuando se busca por nombre, el título solicitado. Las franjas ocupadas y las listas completas se quedan en el proceso local. Algunos enlaces de entradas pueden ser de afiliación.
- Las consultas a los exhibidores pueden solicitar la cartelera, fichas públicas y tarifas. La caché SQLite guarda datos públicos. La ubicación personal, las credenciales y los pendientes quedan fuera de esa base.
- La fuente general limita los resultados a 50 cines cercanos y la consulta de horarios a seis localidades. Un aviso indica si la cobertura es parcial. Comprueba la hora en la taquilla antes de desplazarte.

## Desarrollo

```sh
uv sync
uv run cines --help
uv run python -m unittest discover -s tests
uv build --wheel
```

La [guía de desarrollo](docs/compilacion.md) explica la paridad con Go 0.4.0, las pruebas aisladas de instalación, la validación del MCP y la reversión. Para colaborar en la cobertura consulta el [registro de altas](docs/altas.md) y el [plan](PLAN.md).
