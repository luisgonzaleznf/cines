# CINES · Plan de desarrollo

**Objetivo** · Encontrar una sesión en España que encaje entre dos compromisos y explicar el cálculo. Una misma consulta debe dar el mismo resultado en la terminal y en un agente MCP.

> «¿Qué película de mis pendientes puedo ver mañana en VOSE, a menos de 5 km y con tiempo de volver antes de las 23:30?»

La respuesta útil incluye la película, el cine, la distancia aproximada, la versión, la hora a la que hay que salir, el inicio, el final previsto, la hora de vuelta y el enlace de entradas cuando exista.

## Orden de entrega

Las estimaciones son jornadas de desarrollo de una persona a partir de la primera versión local. Excluyen los plazos de terceros. Cada fase termina con una prueba de aceptación.

| Fase | Entrega y dependencias | Criterio de aceptación | Esfuerzo |
|---|---|---|---|
| 0 · Primera versión local | Go, terminal y MCP por entrada y salida estándar. CarteleraCines.es, filtros, intervalos ocupados, importación local y detección de novedades. Conectores opcionales de Google. | Consultar la misma película desde la terminal y un cliente MCP. Ejecutar una demostración reproducible sin credenciales. | Incluida |
| 1 · Fiabilidad de la cartelera | Medir cobertura y frescura en Madrid, Barcelona, una ciudad mediana, un municipio pequeño y Canarias. Revisar condiciones, cuotas y redistribución con el proveedor. Evaluar una segunda fuente solo si hay huecos. | Contrastar manualmente 50 sesiones con sus taquillas. Registrar diferencias de hora, enlace y versión por cadena. Verificar cambios de día y resultados parciales. | 2–3 días |
| 2 · Agenda y trayectos | Completar el acceso de usuario a Google Calendar por OAuth de escritorio con permisos de disponibilidad, renovación y desconexión. Validar Google Routes con credenciales, cuotas y presupuesto. | Probar con cuenta de prueba un evento antes, otro durante la vuelta, una sesión a medianoche y el último metro. Comparar a pie, en coche y en transporte. Un error de agenda nunca equivale a estar libre. | 3–5 días |
| 3 · Pendientes | Ampliar el emparejamiento local de títulos originales y traducciones con identificadores de película cuando se disponga de ellos. Revisar remakes y años distintos de estreno. | Probar una lista de al menos 30 títulos con traducciones, homónimos y cambios de año. Las coincidencias dudosas requieren confirmación antes de generar alertas. | 2–3 días |
| 4 · Avisos | Añadir programación voluntaria, notificación local y horario de silencio. Depende de las fases 1 y 3. Separar estreno nacional de primera sesión en la zona. | Una película nueva genera un solo aviso por zona. Ningún duplicado al repetir la consulta, cambiar de sesión o reiniciar. El usuario puede pausar y borrar el historial. | 1–2 días |
| 5 · Distribución | Empaquetar para macOS y Linux, CI, firma cuando proceda, licencia elegida por el autor, fórmula de Homebrew y guía de conexión de agentes. | Instalar en una máquina limpia, consultar una película, conectar MCP y desinstalar. Revisar permisos y excluir datos de usuario. | 2–3 días |

**Horizonte para una beta distribuible** · 10–16 jornadas adicionales. Las fases 2 y 3 pueden avanzar por separado. La conexión directa a Letterboxd queda fuera de esta estimación.

## Qué resuelve cada función

| Función | Primera versión | Límite actual |
|---|---|---|
| Agenda | Recibe intervalos desde el agente o la CLI. Consulta opcional a FreeBusy del calendario principal con un token aportado por el usuario. | Falta inicio de sesión propio y verificación con una cuenta real. |
| Desplazamiento | Minutos de ida y vuelta manuales. Conector opcional de Google Routes para pie, coche y transporte. | Falta verificar las rutas en vivo. El destino de regreso es el origen. El coche se calcula sin tráfico en tiempo real. |
| Fin estimado | Inicio + duración + margen configurable de 15 minutos. Suma el regreso antes de comprobar disponibilidad. | La publicidad real varía. Una duración desconocida impide confirmar que se llega a tiempo. |
| Filtros | Cruza VOSE, IMAX, 4DX, Dolby, doblada y 3D con las etiquetas publicadas. | Las cadenas pueden omitir metadatos. Dolby no distingue Atmos de Cinema. |
| Letterboxd | Vincula un ZIP, CSV o carpeta. Al consultar relee la última exportación válida por nombre y fecha del archivo. Permite equivalencias de títulos en español. | Volver a exportar sigue siendo necesario. Un fichero nuevo dañado muestra un error. |
| Alertas | El comando de alertas detecta la primera aparición de cada película pendiente en la zona al ejecutarlo. | No hay un proceso en segundo plano ni envíos a terceros. |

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
