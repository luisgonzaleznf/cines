# CINES · Estado de la versión 0.4.0 en Go

Este documento conserva las funciones, las reglas y las pruebas pendientes de la versión de referencia. El [plan de implementación](../PLAN.md) establece el orden de las fases a partir de esta versión.

**Objetivo** · Encontrar una sesión en España que encaje entre dos compromisos y explicar el cálculo. Una misma consulta debe dar el mismo resultado en la terminal y en un agente MCP.

> «¿Qué película de mis pendientes puedo ver mañana en VOSE, a menos de 5 km y con tiempo de volver antes de las 23:30?»

La respuesta útil incluye la película, el cine, la distancia aproximada, la versión, la hora a la que hay que salir, el inicio, el final previsto, la hora de vuelta y el enlace de entradas cuando exista.

## Funciones entregadas a 13 de diciembre de 2026

| Área | Entregado y comprobado | Siguiente prueba para la beta |
|---|---|---|
| Terminal y agentes | Instalación con `uv tool install git+https://github.com/mugar123/cines`. CLI con `search`, `cinemas`, `open` y `watch`, consultas en español, JSON por defecto, MCP local y demo. | Repetir la instalación en otro Mac. |
| Fiabilidad | [796 sesiones en cinco localidades](cobertura.md). Coinciden los 55 horarios cotejados con las carteleras oficiales de dos cines Renoir. | Contrastar otra cadena, confirmar el destino de las entradas y medir cambios de última hora. |
| Agenda y trayectos | [OAuth de escritorio en macOS](calendario.md), disponibilidad, renovación y desconexión. Rutas de ida y vuelta por tres modos. Pruebas simuladas. | Verificar con una cuenta de ensayo, llavero, permisos de Google Routes y límite de gasto acordado. Comprobar un último metro y un regreso tras medianoche. |
| Pendientes | [Cruce local por título, año o ID](pendientes.md). Prueba de 35 filas y 42 consultas. | Validar con una exportación real y medir los casos que requieren equivalencia. |
| Avisos | [Programación voluntaria para Mac](avisos.md), horario de silencio, pausa y deduplicación entre procesos. Configuración validada sin instalar servicios. | Probar en una cuenta de ensayo la entrega tras reposo y las restricciones del Centro de Notificaciones. |
| Distribución | [Compilación y paquetes](compilacion.md) para macOS arm64 y Linux amd64. CI en Ubuntu. | Validar en máquinas limpias, elegir licencia antes de publicar y evaluar firma, notarización y Homebrew. |

## Contrato de referencia del MCP

El objetivo es poder pasar de «¿qué puedo ver?» a una sesión concreta, con motivo de la elección, coste orientativo y enlace de taquilla. Cada paso debe funcionar también de forma independiente. La [guía del MCP](mcp.md) incluye los parámetros y un ejemplo reproducible.

| Paso | Implementación en 0.4.0 | Criterio de aceptación |
|---|---|---|
| Mantener la compatibilidad | Conservar `cines_cerca` y `buscar_sesiones` y añadir `cine_id` a cada pase. | Una búsqueda equivalente en la CLI y en MCP devuelve el mismo pase. |
| Consultar el catálogo | `get_movie`, `get_cinema` y `get_releases`. Confirmar títulos, separar cines homónimos y agrupar por película. | No confundir la primera sesión local con la fecha de estreno. Omitir los servicios de sala sin fuente. |
| Usar los pendientes | `get_watchlist` consulta títulos y años por páginas. Para buscar coincidencias se sigue cruzando la lista localmente. | No aceptar una ruta desde el agente ni mostrar reseñas, archivos o credenciales. |
| Elegir una sesión | `plan_movie` y `compare_sessions` filtran por disponibilidad y ordenan las opciones antes de limitar la respuesta. | Priorizar un formato sin imponerlo, explicar el orden y comparar la vuelta incluso tras medianoche. |
| Comprobar el coste y la entrada | `get_prices` consulta tarifas públicas. `get_ticket_link` valida la URL de una sesión única. | Si hay varias sesiones, pedir una elección. Sin una tarifa verificada, no publicar importes. No comprar ni abrir el navegador. |
| 6 · Configurar avisos | `create_alert` reutiliza el programador de macOS. | Vista previa por defecto, instalación solo con confirmación, sin reemplazar otra tarea. En demo nunca instala. |
| 7 · Validar y distribuir | Pruebas de Go, cliente MCP por entrada y salida estándar, instalación por uv y comprobaciones en macOS y Linux. | Enumerar 11 herramientas, 10 de lectura. Demostrar una recomendación completa sin conexión y contrastar las fuentes externas por separado. |

### Límites de la versión de referencia

- La primera integración de instalaciones cubre cuatro cines Renoir. Las tarifas cubren esos cines y Verdi Madrid. El [plan de ampliación](ampliacion-cobertura.md) detalla cómo verificar la ubicación, incorporar Multicines Béjar y ampliar la oferta de independientes y cadenas.
- Los estrenos requieren sesiones publicadas. Una agenda de estrenos sin preventa necesitaría otra fuente. Los planes se calculan por día local.
- El servidor mantiene una conexión por proceso y reutiliza durante 30 segundos consultas idénticas a la cartelera. Ante un fallo, no debe presentar como completa una búsqueda parcial.
- Los avisos se limitan a una programación de pendientes en el Mac. Para una versión posterior, evaluar varias reglas por título y gestión de pausa desde el agente.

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
