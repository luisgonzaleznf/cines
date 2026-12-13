# CINES · Plan de desarrollo

**Objetivo** · Encontrar una sesión en España que encaje entre dos compromisos y explicar el cálculo. Una misma consulta debe dar el mismo resultado en la terminal y en un agente MCP.

> «¿Qué película de mis pendientes puedo ver mañana en VOSE, a menos de 5 km y con tiempo de volver antes de las 23:30?»

La respuesta útil incluye la película, el cine, la distancia aproximada, la versión, la hora a la que hay que salir, el inicio, el final previsto, la hora de vuelta y el enlace de entradas cuando exista.

## Estado de la versión 0.3.0 · 13 de diciembre de 2026

| Fase | Entregado y comprobado | Siguiente prueba para la beta |
|---|---|---|
| 0 · Terminal y agentes | Instalación con `uv tool install git+https://github.com/mugar123/cines`. CLI con `search`, `cinemas`, `open` y `watch`, consultas en español, JSON por defecto, MCP local y demo. | Repetir la instalación en otro Mac. |
| 1 · Fiabilidad | [796 sesiones en cinco localidades](docs/cobertura.md). Coinciden los 55 horarios cotejados con las carteleras oficiales de dos cines Renoir. | Contrastar otra cadena, confirmar el destino de las entradas y medir cambios de última hora. |
| 2 · Agenda y trayectos | [OAuth de escritorio en macOS](docs/calendario.md), disponibilidad, renovación y desconexión. Rutas de ida y vuelta por tres modos. Pruebas simuladas. | Verificar con una cuenta de ensayo, llavero, permisos de Google Routes y límite de gasto acordado. Comprobar un último metro y un regreso tras medianoche. |
| 3 · Pendientes | [Cruce local por título, año o ID](docs/pendientes.md). Prueba de 35 filas y 42 consultas. | Validar con una exportación real y medir los casos que requieren equivalencia. |
| 4 · Avisos | [Programación voluntaria para Mac](docs/avisos.md), horario de silencio, pausa y deduplicación entre procesos. Configuración validada sin instalar servicios. | Probar en una cuenta de ensayo la entrega tras reposo y las restricciones del Centro de Notificaciones. |
| 5 · Distribución | [Compilación y paquetes](docs/compilacion.md) para macOS arm64 y Linux amd64. CI en Ubuntu. | Validar en máquinas limpias, elegir licencia antes de publicar y evaluar firma, notarización y Homebrew. |

## Próxima iteración

1. **Primero, comprobar las integraciones reales.** Una sesión que coincida con un evento durante el regreso debe descartarse. Los errores de permisos deben aparecer como tales. Verificar los horarios de transporte y comprobar que el aviso llega una sola vez. La cuenta y la facturación de Google requieren configuración explícita.
2. **Después, ampliar la muestra de salas.** Repetir el contraste en dos cadenas diferentes, incluyendo una de Canarias. Registrar discrepancias sin conservar historiales de ubicación ni datos del calendario.
3. **Antes de distribuir**, comprobar instalación y desinstalación sin preferencias previas y acordar las condiciones de uso del proveedor. El acceso a la API de Letterboxd depende de su política y queda fuera de las fechas de entrega.

## Extra opcional · Windows

El desarrollo principal se centra en macOS y Linux. Windows se planifica como una ampliación independiente.

1. Probar en PowerShell la instalación desde Git con uv, el ejecutable `cines.exe` para x64 y ARM64, la búsqueda y el servidor MCP por entrada y salida estándar.
2. Adaptar las rutas del perfil, los permisos, el bloqueo de archivos entre procesos y la apertura de enlaces. Añadir una prueba automática en Windows.
3. Evaluar el almacenamiento de credenciales con DPAPI y los avisos locales mediante el Programador de tareas. Verificar actualización, pausa y desinstalación.

## Decisión sobre Letterboxd

La [API de Letterboxd](https://api-docs.letterboxd.com/) incluye OAuth 2.0 y consulta de pendientes. Sin embargo, la [política de acceso](https://letterboxd.com/api-beta/) excluye los proyectos personales y los vinculados a LLM o GPT. Sus [condiciones de uso](https://letterboxd.com/legal/terms-of-use/) también restringen la extracción automatizada de perfiles. El RSS del perfil no garantiza una copia de la lista de pendientes.

La vía disponible es la [exportación oficial desde el navegador de escritorio](https://support.letterboxd.com/hc/en-us/articles/15179196880911-Can-I-get-a-copy-of-my-account-data). Se vincula una carpeta dedicada una sola vez. Cada vez que el usuario guarda allí una exportación, CINES utiliza su watchlist.csv en la siguiente consulta. No extrae el ZIP al disco. El proveedor de cartelera recibe consultas por localidad, sin la lista personal.

Si Letterboxd autorizase este uso, el siguiente paso sería un adaptador de cuenta con autorización en el navegador, lectura de pendientes paginada, credenciales en el llavero y revocación al desconectar. Conservaríamos la importación local para quien prefiera usarla. No se piden contraseñas ni cookies.

## Arquitectura y reglas de producto

- El núcleo recibe una ubicación de referencia, un día local, restricciones y proveedores. El servidor MCP y la CLI comparten ese núcleo. El agente puede pasar intervalos de su calendario sin detalles personales.
- Se cruzan los identificadores de los cines cercanos con las sesiones de cada municipio. Una localidad representa su centro. Se ofrecen coordenadas voluntarias para mejorar la precisión. Limitar a 50 cines y seis localidades evita multiplicar llamadas sin control.
- Los horarios se interpretan en Europe/Madrid o Atlantic/Canary. El código postal ayuda a elegir zona. La salida JSON incluye el desfase horario. Si una hora de cambio estacional es ambigua, se omite con aviso.
- El intervalo reservado va desde el inicio menos la ida hasta el fin estimado más la vuelta. Los extremos que solo se tocan no cuentan como solapamiento. Las rutas de transporte se comprueban según el horario de ida y de vuelta.
- Los servicios de Google son opcionales. Se accede a [FreeBusy](https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query) y [Routes](https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes) únicamente al solicitarlos. Se limitan a cinco sesiones con ruta por búsqueda. El límite controla el número de peticiones, no garantiza un coste determinado.
- Los resultados pueden enlazar a la taquilla. La compra, la disponibilidad de butacas y cualquier escritura en el calendario quedan fuera de la primera versión.

## Validación antes de publicar

1. Ejecutar las pruebas unitarias, del protocolo y de aislamiento de datos. Probar sin red y con fallos simulados del proveedor.
2. Medir cobertura por zona, proporción de formatos conocidos, duración ausente, latencia y errores de cupo. Evitar almacenar coordenadas, agendas, títulos de la lista o claves en telemetría.
3. Probar la experiencia completa con una cuenta de ensayo de Google y una exportación propia de Letterboxd. Confirmar que no se filtran rutas locales al agente.
4. Acordar con el proveedor las condiciones de uso para el volumen esperado antes de anunciar cobertura nacional o distribuir un servicio alojado. Consultar su [política del MCP](https://www.carteleracines.es/mcp-privacy.html).
