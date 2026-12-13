# CINES · Plan de implementación

**14 de diciembre de 2026 · Versión 0.5.2 en Python · [Versión de partida 0.4.0 en Go](docs/estado-0.4.0.md)**

La versión 0.5.2 añade un [servicio público de solo lectura](docs/remoto.md) para agentes y [correcciones del directorio](docs/recintos.md). La CLI y el MCP local mantienen las integraciones personales. Las cifras de las fases siguientes corresponden a sus mediciones originales.

## Estado de la implementación

| Etapa | Resultado observado | Comprobación pendiente |
|---|---|---|
| 0 · Python | 29 comparaciones de terminal, 31 llamadas MCP, 11 herramientas y perfiles compatibles en ambos sentidos. Codex y Claude Code detectaron el servidor en perfiles de prueba. | Verificar el consentimiento de Google y la entrega de notificaciones en una cuenta de ensayo. |
| 1 · Municipio y catálogo | [8.132 municipios](docs/municipios.md). Béjar aparece una vez por nombre o coordenadas. CINES conserva las identidades en SQLite. | Revisar cambios de nombre, actividad y dirección. |
| 2 · Cartelera | Béjar recuperó los 17 pases de referencia. Se probó la actualización tras caducar la caché y el rechazo de la copia caducada durante una caída. | Recoger la serie oficial de dos semanas. |
| 3 · Tarifas e instalaciones | [Béjar](docs/cobertura.md) aporta tarifa, suplemento y cuatro salas. Broadway añade tarifas. Se conservan las cinco tarifas y cuatro fichas anteriores. | OCINE Río Shopping se enlaza sin importe confirmado. |
| 4 · Castilla y León | [35 fichas, 25 municipios y nueve provincias](docs/altas.md#resultados-de-las-auditorías). Se excluye un cierre documentado. La revisión semanal de propuestas es opcional. | Confirmar actividades ocasionales y cambios en las fuentes. |
| 5 · Muestra nacional | 21 → 22 sedes y 273 → 279 pases el 15 de diciembre. Se añadieron [enlaces de 29 sedes](docs/cadenas.md) y un [comparador](docs/comparacion.md). | Falta contrastar 14 días de pases oficiales para evaluar el 95 % de cobertura y el 99 % de precisión. El [conector de mk2](docs/mk2.md) permanece sin descarga automática. |
| Windows | [Instalación con uv](docs/windows.md), terminal, MCP, actualización, bloqueo, DPAPI y desinstalación probados en x64 y ARM64 nativos. | Comprobar la entrega interactiva de avisos y el consentimiento OAuth en una cuenta de ensayo. |

La [ejecución de compatibilidad](https://github.com/mugar123/cines/actions/runs/49159013200) verificó macOS, Linux y ambas arquitecturas de Windows. La [guía de desarrollo](docs/compilacion.md) describe la distribución y la reversión. Los apartados siguientes conservan la secuencia, estimaciones iniciales y criterios del plan original.

## Plan de partida

El objetivo es poder preguntar «¿Qué puedo ver este martes en Béjar, cuánto cuesta y a qué hora vuelvo?» desde la terminal, Codex o Claude Code. La respuesta debe identificar el cine correcto, consultar automáticamente los horarios, explicar las condiciones de la tarifa y avisar si falta información.

| Fase | Entrega que se podrá comprobar | Esfuerzo estimado | Acumulado |
|---|---|---:|---:|
| [0 · Go a Python](#fase-0) | La versión Python sustituye a la 0.4.0 con los mismos comandos y 11 herramientas MCP. | 16–25 días | 16–25 días |
| [1 · Ubicación y catálogo](#fase-1) | CINES encuentra Multicines Béjar aunque el proveedor principal no lo devuelva. | 4–6 días | 20–31 días |
| [2 · Cartelera automática](#fase-2) | Las sesiones se actualizan desde la fuente del cine sin introducir horarios a mano. | 3–5 días | 23–36 días |
| [3 · Precios e instalaciones](#fase-3) | CINES muestra tarifas, condiciones y características verificadas de Béjar. | 2–3 días | 25–39 días |
| [4 · Castilla y León](#fase-4) | Se auditan las nueve provincias y se amplía la cobertura con más fuentes. | 4–6 días | 29–45 días |
| [5 · Resto de España](#fase-5) | Se incorporan cadenas e independientes por lotes medidos. | Por lote | Tras la fase 4 |

Son jornadas de trabajo de una persona, en serie. Los rangos son estimaciones iniciales. Excluyen esperas por acceso a fuentes, autorizaciones y periodos de observación. En cada entrega se registrarán esfuerzo real, pruebas y diferencias antes de revisar el siguiente rango.

<a name="fase-0"></a>
## Fase 0 · Migrar de Go a Python

### Qué se mantiene

- **Instalación y uso.** Se mantienen Python 3.12 o posterior, el nombre `cines`, la instalación desde Git, `uv tool upgrade cines`, `uv tool uninstall cines` y el arranque `cines mcp` por entrada y salida estándar. Codex y Claude Code deben seguir usando su configuración actual.
- **Funciones.** Se conservan búsqueda, planificación, agenda, rutas, filtros, pendientes de Letterboxd, avisos, tarifas e instalaciones de las sedes actuales, enlaces y modo de demostración. La referencia es el [código de Go analizado](https://github.com/mugar123/cines/tree/10b1065617160df5ad34329a4fd28fdd58889f20).
- **Plataformas.** macOS y Linux mantienen sus capacidades actuales. La [ampliación de Windows](#windows) se realiza después de la fase 5. El catálogo nuevo y los cambios de comportamiento geográfico esperan a la fase 1.

```sh
uv tool install git+https://github.com/mugar123/cines
cines search Madrid "La última órbita" -d tomorrow --demo --after 20:00 --limit 1
cines mcp
```

### Secuencia de trabajo

| Tarea | Trabajo | Prueba de salida | Días |
|---|---|---|---:|
| 0.1 · Fijar la referencia | Relacionar las 65 funciones de prueba Go con sus equivalentes en Python, separar las que usan red y guardar ejemplos sintéticos de entradas, salidas, esquemas MCP y errores. Fijar reloj, zonas y perfil temporal. | Ejecutar la versión Go y repetir los casos sin datos personales. Registrar también las limitaciones conocidas. | 2–3 |
| 0.2 · Crear el núcleo Python | Crear `src/cines/` y trasladar las reglas de `internal/planes`. Separar modelos, búsqueda, coincidencias, zonas horarias, márgenes y cálculo de vuelta. Inyectar reloj y proveedores de prueba. | Go y Python eligen y ordenan las mismas sesiones. Probar medianoche, Canarias, cambios de hora y compromisos contiguos. | 3–5 |
| 0.3 · Migrar los proveedores actuales | Trasladar `internal/cartelera` e `internal/precios`. Conservar límites de consulta, vigencia de 30 segundos en memoria, fechas, validación de enlaces y manejo de errores. | Reproducir respuestas anonimizadas y sintéticas de éxito, datos incompletos, cupo agotado, tiempo de espera y cambios de esquema. | 2–4 |
| 0.4 · Conservar el perfil y las integraciones | Portar `internal/perfil`, `internal/google` e `internal/avisos`. Adaptar el acceso al llavero y la tarea programada del Mac. | Un perfil de prueba se puede abrir en Go, Python y de nuevo en Go sin perder preferencias ni repetir avisos. Probar también el modo sin servicios de Google. | 4–6 |
| 0.5 · Conectar CLI y MCP | Portar `cmd/cines` e `internal/app` sobre un único servicio de aplicación. Usar el [SDK oficial de MCP para Python](https://github.com/modelcontextprotocol/python-sdk). | Pasan los casos de terminal y las 11 herramientas, incluidos errores y confirmaciones. Verificar el arranque desde ambos clientes. | 3–4 |
| 0.6 · Cambiar la distribución | Sustituir `packaging/cines_build.py`, que hoy compila Go, por un paquete Python con [uv_build](https://docs.astral.sh/uv/concepts/build-backend/) y la [entrada de consola](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) `cines = "cines.cli:main"`. Actualizar dependencias, claves de caché, Makefile, CI, README y guías. | Instalar desde Git fuera del repositorio en macOS y Linux sin descargar ni ejecutar Go. Ensayar instalación limpia, actualización desde 0.4.0, desinstalación y vuelta atrás. | 2–3 |

### Criterios para sustituir la versión Go

- [x] **Terminal.** Comparar `search` con `buscar`, las demás opciones en ambos idiomas, JSON, texto y salida por línea de `watch`. Comprobar `open --no-browser` y que una selección ambigua nunca abre taquilla. Respetar salida de error JSON y códigos 0, 1, 2, 5, 7 y 130.
- [x] **Agentes.** Ejecutar [la prueba MCP](scripts/test_mcp.py) contra ambas instalaciones y ampliar la comparación a parámetros, esquemas, anotaciones, errores y `structuredContent`. Diez herramientas son de lectura. `create_alert` requiere confirmación para instalar y la demo nunca instala. Solo JSON-RPC puede aparecer en la salida estándar del servidor.
- [x] **Datos.** Mantener `CINES_HOME` y los directorios por plataforma, `config.json`, el vínculo CSV o ZIP y los alias de Letterboxd. Comprobar permisos, escritura atómica, bloqueo entre procesos, separación de `alertas.json` y `alertas-demo.json` y compatibilidad exacta de las huellas SHA-256. Un perfil dañado debe quedar intacto.
- [ ] **Servicios.** Comprobar con datos de ensayo el acceso al mismo elemento del llavero de macOS (`cines.local.cines.google-calendar`, cuenta `primary`), renovación y desconexión de Google, intervalos ocupados y trayectos de ida y vuelta. Probar que `launchd` sigue apuntando a un lanzador válido tras actualizar y que no se crea una segunda tarea. Mantener el comportamiento de Linux cuando una función requiere macOS.
- [x] **Distribución.** Ejecutar la CI sin consultas reales de cartelera en Linux y macOS. Separar las pruebas voluntarias en vivo. Verificar el paquete instalado y su dependencia de Python. Para los paquetes autónomos de `make package-macos` y `make package-linux`, probar un empaquetado con intérprete incluido o mantener disponibles los artefactos Go de referencia hasta disponer de reemplazo verificado.

**Cambio y reversión.** Desarrollar en una rama con las dos implementaciones comparables. Mantener Go como versión distribuida hasta cerrar la lista y publicar el cambio con un número de versión nuevo. Ensayar el cambio con una copia privada de un perfil sintético y un historial compartido, sin dos procesos programados a la vez. Ante una incompatibilidad, detener la versión Python, recuperar el ejecutable de referencia y comprobar que el historial actualizado evita avisos duplicados. Restaurar la copia previa solo si los datos se han dañado. Retirar el código Go de la rama principal después de verificar la sustitución y conservar una referencia recuperable en Git.

**Comprobación de partida** · En la versión 0.4.0 instalada, `search` y `buscar` devolvieron en modo demo el mismo JSON con la sesión de las 20:30. También se verificaron `watch --once`, `open --no-browser`, el error de uso con código 2 y las 11 herramientas MCP. Se repitieron estas comprobaciones en Python con el comparador de paridad.

<a name="fase-1"></a>
## Fase 1 · Corregir la ubicación y crear el catálogo local

**Dependencia** · Fase 0 cerrada. La búsqueda y las herramientas MCP ya comparten el núcleo de Python.

1. Resolver municipio, provincia, variantes sin tilde y nombres cooficiales mediante el [nomenclátor del IGN y los códigos del INE](docs/ampliacion-cobertura.md#ubicación-e-identidad). Si hay varios orígenes plausibles, ofrecer opciones. Dar prioridad a las coordenadas explícitas.
2. Incorporar en `src/cines/recintos/` un catálogo inicial versionado con Multicines Béjar. Almacenar en SQLite los recintos, alias, referencias externas, fuentes, estado y última verificación. Incluir la versión del esquema y probar actualización transaccional y recuperación. Mantener el perfil y las credenciales fuera de esta base.
3. Combinar el catálogo y las respuestas del proveedor antes de descartar una búsqueda vacía. Introducir `recinto_id` estable y mantener los valores de `cine_id` ya publicados. Comprobar distancias y nombres antes de fusionar resultados. Si solo se dispone de la ficha, mostrar la [web oficial](https://www.multicinesbejar.com/) y explicar que faltan los horarios.

**Aceptación** · `cines cinemas "Béjar" --radius 10`, «Bejar», las coordenadas y `cines_cerca` encuentran un único Multicines Béjar aunque el proveedor devuelva cero. Los seis casos de la [auditoría regional](docs/auditoria-castilla-leon.csv) dejan de sugerir lugares lejanos. Un cine de un municipio vecino sigue siendo válido si está dentro del radio.

<a name="fase-2"></a>
## Fase 2 · Automatizar la cartelera de Béjar

1. Confirmar las condiciones de acceso y reutilización. Preferir datos estructurados del exhibidor. Si procede leer la [cartelera oficial](https://www.multicinesbejar.com/), extraer únicamente los bloques de pases de Béjar. Separar Guijuelo aunque comparta dominio.
2. Identificar cada pase por recinto, película, fecha y hora locales, sala y versión cuando estén disponibles. Validar el año, el día de la semana y el cambio de diciembre a enero. Conservar origen y fecha de consulta. Si la duración falta, mostrar el horario sin prometer una hora de vuelta.
3. Implementar la actualización automática local descrita abajo. Compartir la caché entre CLI y MCP. Simular una segunda fuente para demostrar que una sesión duplicada solo genera un resultado y un aviso.

**Aceptación** · Una prueba histórica reproduce los 17 pases de seis películas del 13 al 19 de diciembre de 2026, incluidas cuatro películas distintas a las 20:30 del martes 15. Ningún pase procede de Bilbao o Guijuelo. En una segunda prueba, cambia la fuente, vence la caché y ambos clientes muestran el horario nuevo sin intervención manual. Comparar por separado con la programación vigente durante dos semanas. Objetivo de al menos un 95 % de pases oficiales recuperados y un 99 % de pases devueltos correctos.

### Cómo se actualizan los datos

La propuesta inicial utiliza SQLite en el equipo del usuario y no requiere un servidor central. La primera consulta obtiene los datos disponibles. Las siguientes reutilizan la copia local hasta que vence. Entonces se vuelve a consultar la fuente. También pueden actualizarla `watch` mientras esté activo y los avisos que el usuario haya habilitado. Con el equipo apagado no se ejecutan consultas. La siguiente ejecución recupera las actualizaciones pendientes.

| Datos | Cuándo se comprueban | Qué se hace automáticamente |
|---|---|---|
| Sesiones, desde la fase 2 | Al consultar el recinto y la fecha si la copia tiene 30 minutos o más. | Leer, normalizar y reemplazar los pases de la ventana publicada. Retirar cancelaciones confirmadas. |
| Tarifas, desde la fase 3 | Al consultarlas tras 24 horas. | Renovar precios, condiciones y vigencia por sede. |
| Equipamiento y dirección, desde la fase 3 | Al consultar fichas con 30 días de antigüedad. | Contrastar cambios. Mandar a revisión las discrepancias de identidad, traslado o cierre. |
| Candidatos nuevos, desde la fase 4 | Al abrir CINES si han pasado siete días desde la última revisión y hay una fuente configurada. | Descargar cambios permitidos por la fuente y proponer altas. Incorporar solo recintos verificados y evitar recorrer todas las webs desde cada equipo. |

Los intervalos iniciales se ajustarán a cada fuente. Cuando nadie ejecuta CINES y no hay avisos programados, la aplicación permanece inactiva.

- **Caché.** Guardar por fuente, recinto y fecha los datos públicos, su vigencia y el resultado de la verificación. Coordinar procesos para hacer una sola petición simultánea. Excluir ubicación de origen, calendario, pendientes y secretos. No mezclar la demo con datos reales.
- **Fallos.** Respetar límites y `Retry-After`. Si la página cambia o la petición falla, conservar la última copia con aviso de antigüedad. No interpretar un fallo como cierre o cancelación. Excluir horarios vencidos de planes, enlaces de compra y alertas. Si no hay datos fiables, enlazar la fuente oficial.
- **Revisión humana.** Resolver altas dudosas, cambios de operador, condiciones de uso y roturas de conectores. Una cartelera publicada solo como imagen o PDF se enlazará hasta disponer de una extracción fiable. Las sesiones de las fuentes integradas se actualizan automáticamente.

<a name="fase-3"></a>
## Fase 3 · Añadir precios e instalaciones

1. Integrar las [tarifas de Multicines Béjar](https://www.multicinesbejar.com/precios) en `get_prices` con importe, día, festivos, suplementos, fuente y fecha. Separar tarifa orientativa y precio final de compra.
2. Ampliar `get_cinema` con información del edificio y de cada sala. Conservar las cuatro fichas Renoir y las cinco sedes con tarifas de la 0.4.0. Aplicar VOSE, IMAX, 4DX y Dolby solo si están acreditados para la sesión.
3. Mostrar el enlace de la cartelera cuando falte una taquilla verificable. Mantener `get_ticket_link` y `open` vinculados a una sesión inequívoca.

**Aceptación** · Los datos de prueba de Béjar distinguen 8 € de tarifa general, 5 € de martes y 1 € por las gafas 3D. Si un martes puede ser festivo, se explican ambas condiciones. Conocer que el cine tiene cuatro salas y proyección 3D no permite etiquetar todas las sesiones como 3D. Repetir la consulta tras un cambio simulado de tarifa para comprobar que la caché se renueva en ambos clientes.

<a name="fase-4"></a>
## Fase 4 · Extender el piloto a Castilla y León

1. Repetir la [auditoría de 35 fichas en 25 municipios](docs/ampliacion-cobertura.md#cómo-repetir-la-auditoría) de las nueve provincias. Comparar con el punto de partida de 19 municipios con algún resultado local. Mantener Béjar como caso adicional porque queda fuera de esa muestra.
2. Resolver Aguilar de Campoo, Arévalo, Baltanás, Montemayor de Pililla, Villarino de los Aires y Zaratán. Registrar evidencia, fecha y estado de cada caso, incluyendo cierres, proyecciones ocasionales y casos pendientes de confirmación.
3. Probar una fuente independiente en Broadway Valladolid y otra de cadena en OCINE Río Shopping. Incorporar un mecanismo de importación semanal de candidatos y una vía de propuesta con nombre, municipio y web oficial.

**Aceptación** · Publicar un comparativo por municipio, recinto y día. Medir altas activas verificadas, sesiones correctas, cobertura de precios e instalaciones y errores geográficos por separado. Documentar la decisión de cada uno de los seis casos. No dar de alta un cine cerrado para aumentar el recuento.

<a name="fase-5"></a>
## Fase 5 · Ampliar la cobertura en el resto de España

1. Seleccionar antes de consultar al proveedor una [muestra de 40 recintos activos](docs/ampliacion-cobertura.md#cómo-encontrar-más-cines-en-españa). Incluir cadenas metropolitanas, independientes urbanos, municipios pequeños y programación municipal o de temporada. Cubrir islas, nombres cooficiales y `Atlantic/Canary`.
2. Contrastar dos semanas de datos con una fuente alternativa. Medir qué sesiones correctas aporta, cuánto se solapa, qué cuesta y qué usos permite. Priorizar municipios sin resultados. Aprovechar los conectores regionales y probar mk2/CineSur, más sedes OCINE, Kinépolis, Cinesa y Yelmo según la [disponibilidad de cada dato](docs/ampliacion-cobertura.md#ampliar-precios-e-instalaciones).
3. Estimar y activar cada lote según cobertura adicional, errores, latencia, cuotas y esfuerzo de mantenimiento. Si una fuente falla, desactivar solo ese conector. Evaluar un servicio central únicamente si las mediciones justifican su coste o se necesitan actualizaciones con el equipo apagado.

**Aceptación por lote** · Comparar los recintos y pases correctos antes y después en la misma muestra y ventana temporal. Activar el lote si aporta recintos o pases verificados adicionales sin perder los ya validados. Mantener los umbrales de la fase 2, sin duplicados ni recomendaciones fuera de radio en los casos de control. Publicar las limitaciones junto a los [indicadores](docs/ampliacion-cobertura.md#cómo-saber-si-mejora). La muestra no permite afirmar que se cubren todos los cines de España.

<a name="windows"></a>
## Windows · ampliación posterior a la fase 5

La [guía de Windows](docs/windows.md) cubre el uso en PowerShell y la configuración del MCP. La CI comprueba `cines.exe` en x64 y ARM64 con datos de ensayo. La prueba de DPAPI emplea una cadena ficticia y se comprueba la lógica del Programador de tareas con dobles.

---

**Referencias del proyecto** · [Funciones y pendientes de la versión 0.4.0](docs/estado-0.4.0.md) · [Guía del MCP](docs/mcp.md) · [Estudio de cobertura](docs/ampliacion-cobertura.md) · [Auditoría de Castilla y León](docs/auditoria-castilla-leon.csv)
