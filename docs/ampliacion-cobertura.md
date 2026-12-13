# Ampliar la cobertura de CINES en España

> Estudio previo sobre la versión 0.4.0. Consulta la [medición posterior a la migración](altas.md#resultados-de-las-auditorías) y los [conectores actuales](../src/cines/exhibidores/).

**Estudio de cobertura · 13 de diciembre de 2026 · Base analizada 0.4.0**

**Primer objetivo de cobertura tras migrar a Python** · Que `cines cinemas "Béjar" --radius 10` y `cines_cerca` identifiquen Multicines Béjar aunque el proveedor principal no devuelva resultados. Después, incorporar su cartelera, sus tarifas y los datos de sus salas. Cada dato debe poder verificarse por separado.

**Estado** · Diagnóstico y auditoría completados. El [plan de implementación](../PLAN.md) sitúa la migración de Go a Python en la fase 0. Las fases 1 a 5 incorporan los cambios de cobertura estudiados aquí.

[Orden de implementación](#orden-de-implementación) · [Diseño de la CLI y el MCP](#diseño-para-la-cli-y-el-mcp) · [Precios e instalaciones](#ampliar-precios-e-instalaciones) · [Cobertura nacional](#cómo-encontrar-más-cines-en-españa) · [Medición](#cómo-saber-si-mejora)

## Qué falla en Béjar

La [cartelera oficial de Multicines Béjar](https://www.multicinesbejar.com/) mostraba **17 pases de 6 películas del 13 al 19 de diciembre de 2026**, contando los días completos. El martes 15 había cuatro películas diferentes a las 20:30, entre ellas [El mal padre](https://www.multicinesbejar.com/pelicula/el-mal-padre). El proveedor devolvió cero sesiones de Béjar en ese intervalo.

| Comprobación del 13 de diciembre | Resultado observado |
|---|---|
| CLI con perfil aislado, `cines cinemas "Béjar" --radius 10` y `cines search "Béjar" -d 2026-12-15` | Cero cines y cero sesiones, respectivamente. |
| [CarteleraCines.es](https://www.carteleracines.es/), proximidad a 10 km | Cero resultados con «Béjar», «Bejar» y el punto de referencia del [mapa del cine](https://www.multicinesbejar.com/contact) (40.3849157, −5.75652). |
| Mismo punto a 50 km | Tres cines en El Barco de Ávila, Jaraíz de la Vera y Plasencia. Seguía faltando Béjar. |
| Consulta directa de cartelera por localidad, del 13 al 19 | Respuesta correcta del servicio con lista vacía. |
| Prueba directa del proveedor por nombre de cine, «Multicines Béjar» | 57 pases de Multicines 8, identificador 681, en Bilbao. La búsqueda normal de CINES no presentó esos pases. |
| Prueba directa del proveedor por título y localidad, «El mal padre» y «Béjar» | 245 pases en 38 localidades, ninguno de Béjar. |

En [el cliente actual](https://github.com/mugar123/cines/blob/657c80479fdc04a0308bbfdc1eb20f46896c6fb8/internal/cartelera/client.go), `Nearby` consulta una única fuente. [El planificador](https://github.com/mugar123/cines/blob/657c80479fdc04a0308bbfdc1eb20f46896c6fb8/internal/planes/search.go) toma de ahí los municipios y los identificadores de cine. Si no encuentra ninguno, termina antes de pedir la cartelera. **Ampliar el radio o buscar solo por título no resuelve este caso.** No se ha determinado por qué falta el cine en la fuente.

## Qué ocurre en otros municipios

El [registro de infraestructuras culturales de la Junta de Castilla y León](https://datos.gob.es/es/catalogo/a07002862-registro-de-infraestructuras-culturales1) contiene **35 fichas en 25 municipios** bajo «Cines y salas de audiovisuales». Multicines Béjar queda fuera de esta muestra. Por eso también hacen falta las webs de los exhibidores y las propuestas de los usuarios.

| Prueba | Resultado | Interpretación |
|---|---:|---|
| Al menos un cine del propio municipio en la consulta por coordenadas | 19 de 25 | Indica presencia local. Puede faltar otro recinto de ese mismo municipio. |
| Sin coincidencia municipal | 6 de 25 | Cinco consultas vacías y una con seis cines de municipios vecinos, en Zaratán. |
| Al repetir esos seis casos por nombre | 4 destinos erróneos y 2 respuestas vacías | El origen de la búsqueda también puede estar equivocado. |

**Fallo reproducido en la CLI.** `cines cinemas "Aguilar de Campoo" --radius 10` ofreció Multicines El Hornillo, en Águilas (Murcia), a 1,677 km. El proveedor también confundió Baltanás con Boltaña, devolvió localidades de Madrid para Montemayor de Pililla y situó Zaratán en el entorno de Zaragoza y Tarragona. Arévalo y Villarino de los Aires quedaron sin resultados.

Hay que revisar cada ausencia. El [festival de Aguilar](https://aguilarfilmfestival.es/wp-content/uploads/2026/11/PROGRAMA-MANO-38AFF_web.pdf#page=24) documenta proyecciones en el Cine Amor en diciembre. Esto acredita actividad puntual. En cambio, hay [constancia del cierre de Cinesa Zaratán en 2021](https://www.larazon.es/castilla-y-leon/20210111/27in6bve3fhrnanywf3u3yawx4.html?outputType=amp). Importar todas las fichas como cines abiertos generaría errores.

### Cómo repetir la auditoría

1. Descargar el [CSV de la Junta](https://datosabiertos.jcyl.es/web/jcyl/risp/es/cultura-ocio/infraestructuras_culturales/1284305389968.csv). Se usó el corte del 13 de diciembre de 2026 a las 02:51:53. Leer en Latin-1 con delimitador `;`. Seguir la jerarquía desde la categoría indicada a las provincias y sus fichas. Normalizar «Barco de Ávila (El)» a «El Barco de Ávila».
2. Agrupar por municipio, calcular la media de las coordenadas de sus fichas y redondear a seis decimales. Verificar que todas las fichas del grupo quedan a menos de 10 km del punto de prueba. Enviar una consulta espaciada de `find_nearby_cines` por punto, con radio de 10 km y límite de 50. Las 25 consultas concluyeron sin alcanzar el límite.
3. Contar resultados con `localidad_nombre` igual al municipio normalizado. Repetir por nombre solo donde el recuento sea cero. Los resultados del [CSV de la auditoría](auditoria-castilla-leon.csv) permiten repetir las consultas sin recalcular el punto. La barra vertical separa varios valores y «no ensayado» indica que no se hizo la segunda consulta.

Datos de partida de la Junta de Castilla y León, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es_ES). CINES agrupó fichas, calculó puntos de consulta y añadió los recuentos del proveedor. Los puntos representan lugares públicos. La muestra no permite estimar el porcentaje de cines activos cubiertos en España.

## Orden de implementación

El [plan de implementación](../PLAN.md) reúne las dependencias, estimaciones, reglas de actualización automática y pruebas de aceptación. Esta guía conserva las fuentes y decisiones técnicas para cada fase.

| Fase | Aplicación del estudio |
|---|---|
| [0 · Go a Python](../PLAN.md#fase-0) | Mantener el comportamiento de referencia de la CLI y el MCP y comprobar la reversión. |
| [1 · Ubicación y catálogo](../PLAN.md#fase-1) | Resolver los errores de localización y añadir la ficha de Multicines Béjar. |
| [2 · Cartelera automática](../PLAN.md#fase-2) | Actualizar las sesiones de Béjar a demanda y comprobar los pases contra la web oficial. |
| [3 · Precios e instalaciones](../PLAN.md#fase-3) | Separar tarifas, excepciones, equipamiento y formatos de cada pase. |
| [4 · Castilla y León](../PLAN.md#fase-4) | Revisar las seis ausencias y probar con Broadway Valladolid y OCINE Río Shopping. |
| [5 · Resto de España](../PLAN.md#fase-5) | Comparar proveedores e integrar nuevas fuentes por lotes. |

## Diseño para la CLI y el MCP

### Ubicación e identidad

- Crear un índice local de nombres, variantes y coordenadas a partir del [nomenclátor del IGN](https://www.ign.es/web/rcc-nomenclator-nacional) y los [códigos municipales del INE](https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736177031&idp=1254734710990). Revisar atribución, tamaño y actualización antes de empaquetarlo. Aceptar formas sin tilde y nombres cooficiales. Si hay dos municipios plausibles, devolver opciones con provincia. Respetar coordenadas explícitas.
- Resolver el origen una vez y consultar por coordenadas. Recalcular distancias cuando haya un punto de destino fiable. Contrastar las demás con municipio, código postal y radio. Los pueblos colindantes siguen siendo válidos. Si la ubicación es dudosa, excluirla de recomendaciones y explicar el motivo. El punto central de un mapa sirve para probar una zona. La navegación a pie requiere comprobar la dirección de entrada.
- Añadir `src/cines/recintos/` en la versión Python con identificador estable `recinto_id`, nombres anteriores, municipio, provincia, dirección, coordenadas, precisión, zona horaria, operador, estado, fechas y referencias externas por proveedor. Conservar los valores numéricos de `cine_id` ya publicados. Permitir seleccionar por `recinto_id` y omitir el identificador externo cuando no exista. Migrar los mapas de enteros del planificador a claves internas. Evitar agrupar por nombre parecido o por coordenadas únicamente.
- En la capa compartida de Python, equivalente a [la aplicación actual en Go](https://github.com/mugar123/cines/blob/657c80479fdc04a0308bbfdc1eb20f46896c6fb8/internal/app/app.go), combinar el catálogo local y las fuentes remotas antes de aplicar el radio y los límites. Conservar avisos de truncamiento y los límites actuales de 50 resultados del proveedor y seis localidades para sesiones. Reutilizar `cines_cerca`, `get_cinema`, `buscar_sesiones` y `get_prices`. El usuario seguirá usando los mismos comandos y el mismo servidor MCP.

### Piloto de Multicines Béjar

| Dato | Fuente y regla |
|---|---|
| Ficha | [Calle Obispo Zarranz 5, Béjar, Salamanca](https://www.multicinesbejar.com/contact). Verificar el acceso antes de publicar rutas. Registrar por separado las cuatro salas y el equipamiento digital y 3D del complejo. |
| Programación | En la [portada](https://www.multicinesbejar.com/) se agrupan título, fecha y hora en HTML. Leer solo los bloques con pases, asociarlos a la ficha de película y validar el día de la semana. Resolver el año en la ventana de publicación y comprobar diciembre y enero en `Europe/Madrid`. La [programación de Guijuelo](https://www.multicinesbejar.com/cartelera-cine-guijuelo) tiene su propia página. |
| Coste | [Tarifas publicadas](https://www.multicinesbejar.com/precios) en el momento del estudio. General 8 €, martes del espectador 5 € y gafas 3D 1 € adicional. Si el martes puede ser festivo, mostrar las condiciones y pedir verificación. No sumar suplementos sin información sobre la sesión. |
| Formatos e instalaciones | Una sala equipada para 3D no garantiza un pase en 3D. Exigir evidencia por sesión para VOSE, IMAX, 4DX y Dolby. Registrar aforo, sonido y movilidad reducida por sala cuando se publiquen. La [declaración de accesibilidad de la web](https://www.multicinesbejar.com/accesibilidad) no acredita el acceso físico al cine. |
| Entradas | Un texto «Pase» sin enlace comprobable solo permite enviar a la web del cine. Separar `url_cartelera` de `url_entrada`. Mantener la validación de `get_ticket_link` y `open`. Nunca construir enlaces de compra a partir del título. |

Antes de activar consultas periódicas, revisar las [condiciones del cine](https://www.multicinesbejar.com/condiciones-uso) y las de cada fuente. Preferir un suministro autorizado de datos. Registrar qué se puede consultar, almacenar y redistribuir. Si las condiciones no están claras, mantener la referencia pública al cine y solicitar autorización antes de automatizar la extracción.

### Sesiones, discrepancias y fallos

1. **Elegir la fuente por dato.** Consultar solo las fuentes que cubran los cines seleccionados. Priorizar información vigente del exhibidor para ese recinto y fecha. Guardar origen, URL, hora de consulta y vigencia de cada dato. Si dos fuentes discrepan y no se puede resolver, devolver el campo como desconocido y enlazar la fuente.
2. **Evitar duplicados.** Unificar por recinto, película identificada, fecha y hora locales, sala y versión compatibles. Conservar dos películas distintas a la misma hora y dos salas distintas para el mismo título. Si falta un dato decisivo, pedir revisión antes de unir. Vincular películas por identificadores comprobados o título y año inequívocos. Mantener estables los avisos de pendientes aunque cambie la fuente.
3. **Comunicar qué falta.** Distinguir «sin cines verificados», «cartelera aún sin publicar», «sin pases confirmados para la fecha», «ningún pase cumple los filtros» y «fuente no disponible». Una ficha seguirá visible si falla la cartelera. Un pase sin duración podrá mostrarse como informativo, sin calcular la vuelta, recomendarlo entre compromisos ni disparar un aviso que dependa de la duración.
4. **Controlar peticiones.** Compartir la [caché local entre CLI y MCP](../PLAN.md#cómo-se-actualizan-los-datos), usar validación HTTP si existe y limitar peticiones por dominio. Respetar `Retry-After`, aplicar espera progresiva y suspender el conector si deja de interpretar la página. Un error de lectura nunca prueba que el cine haya cerrado. Excluir sesiones caducadas de avisos y recomendaciones.
5. **Proteger la privacidad.** Consultar las webs independientes por recinto, sin enviarles origen del usuario, calendario ni pendientes. Procesar la coincidencia localmente y guardar únicamente recuentos agregados para auditoría. Toda URL propuesta pasa por revisión antes de habilitar un conector.

## Ampliar precios e instalaciones

La base actual cubre tarifas en cuatro Renoir y Verdi Madrid, e instalaciones detalladas en los cuatro Renoir. Mantener separados los datos de precios e instalaciones al migrar a Python. Las implementaciones de referencia en Go son [precios](https://github.com/mugar123/cines/blob/657c80479fdc04a0308bbfdc1eb20f46896c6fb8/internal/precios/precios.go) y [salas](https://github.com/mugar123/cines/blob/657c80479fdc04a0308bbfdc1eb20f46896c6fb8/internal/cartelera/rooms.go). Un cine con equipamiento general conocido no cuenta como inventario completo de salas.

| Grupo de fuentes | Fuente de prueba | Primera integración y condición de avance |
|---|---|---|
| Independientes | Béjar y [Broadway Valladolid](https://cbroadway.net/broadway.html) | Probar tarifas por día, festivos y [promociones](https://cbroadway.net/promos.html). Comparar dos semanas y diferenciar bonos de tarifas individuales. |
| mk2 y CineSur | [Nervión Plaza](https://www.mk2cines.es/es/nervion-plaza-sevilla/), [Cine Paz](https://www.cinepazmadrid.es/es/cartelera) y [operador](https://www.mk2cines.es/es/aviso-privacidad) | Probar una familia de conectores con variantes por sede. Validar VOSE, horarios y enlaces por pase. Confirmar tarifas y accesibilidad recinto a recinto antes de generalizar. |
| OCINE | [Río Shopping](https://ocinerioshopping.es/precios-y-promociones) y [taquilla](https://tickets.ocinerioshopping.es/?mode=landing&nocap=1) | Verificar tarifas y excepciones de la sede. Separar la integración de la taquilla dinámica. Probar un segundo dominio de la cadena. |
| Kinépolis | [Ciudad de la Imagen](https://empresas.kinepolis.es/cines/kinepolis-ciudad-de-la-imagen/) | Empezar por las 24 salas del complejo. La ficha técnica de 2024 devolvió HTTP 404 al consultarla. Verificar los aforos y el equipamiento con una ficha vigente. Dejar el importe pendiente si solo se ofrece al elegir entrada. |
| Cinesa y Yelmo | [Precios de Cinesa](https://ayuda.cinesa.es/hc/es/articles/7535845749533--Cu%C3%A1l-es-el-precio-de-las-entradas), [tipos de sala](https://ayuda.cinesa.es/hc/es/articles/7535729761437--Qu%C3%A9-tipos-de-cine-tenemos-Qu%C3%A9-tipos-de-sala-y-butacas-hay), [Yelmo Ideal](https://professional.yelmocines.es/wp-content/uploads/2023/03/Dossier_CineYelmo_Ideal.pdf) y [condiciones de Yelmo](https://eu-static.yelmocines.es/content/pdf/extended-synopsis/Aviso_Legal_Cine_Yelmo.pdf) | Empezar por fichas verificadas y formatos. Evaluar acceso autorizado a datos variables por sesión. Incluir una sede canaria para probar `Atlantic/Canary`. |

Se puede adelantar una cadena si ofrece un suministro estructurado con cobertura adicional comprobada. No hacer compras, simular carritos ni usar interfaces privadas para averiguar un precio.

## Cómo encontrar más cines en España

El [ICAA, tablas 16.6 y 16.7](https://www.cultura.gob.es/dam/jcr%3A4060b6e9-4fa9-4f18-923f-f15066dcc03c/estadistica-de-cinematografia-produccion-exhibicion-distribucion-y-fomento.pdf#page=5), contabilizó 734 establecimientos de exhibición y 3.532 pantallas en 2025, con 52 establecimientos y 180 pantallas en Castilla y León. El [censo de AIMC](https://www.aimc.es/a1mc-c0nt3nt/uploads/2026/06/2026_06_25_NP_Censo_Cine_AIMC_2026.pdf) reunió 752 locales, 3.516 pantallas y 492 municipios a 1 de mayo de 2026. Son referencias de distinto periodo y metodología. El [directorio detallado de AIMC](https://www.aimc.es/otros-estudios-trabajos/censo-cine/) requiere acceso de asociado. Ninguno de estos totales permite calcular por sí solo cuántos cines ofrece CINES hoy.

1. **Descubrir candidatos.** Cruzar registros autonómicos, [programas públicos como Cine Sénior](https://www.cultura.gob.es/actualidad/2026/07/260707-arranca-cuarta-edicion-cine-senior.html), directorios de cadenas, ayuntamientos y exhibidores independientes. Admitir propuestas con nombre, municipio y web oficial mediante una plantilla del repositorio. Priorizar municipios con actividad acreditada y cero resultados, como Béjar.
2. **Verificar actividad.** Registrar evidencia fechada y distinguir cine regular, estacional, recinto de programación ocasional, sin confirmar y cerrado. Revisar cambios de operador y reaperturas sin duplicar la sede. Revalidar mensualmente las altas dudosas y antes del inicio de cada temporada las salas de verano. Las propuestas pendientes no alimentan recomendaciones.
3. **Comparar proveedores.** Mantener [CarteleraCines.es](https://www.carteleracines.es/mcp-privacy.html) y preparar para su revisión las ausencias documentadas. Evaluar [amodb para España](https://amodb.dev/cinema-api/spain/) como segunda fuente, especialmente para independientes de ReservaEntradas, OCINE y mk2. Su oferta declarada no demuestra cobertura de Béjar. Antes de contratar, cotejar durante dos semanas sesiones nuevas correctas, solapamiento, errores, coste, licencia de redistribución, cuotas y necesidad de claves. Si los resultados coinciden casi por completo, priorizar las webs de los recintos ausentes.
4. **Escalar por lotes.** Tras la fase regional, seleccionar 40 recintos activos de distintas comunidades, con 10 de cadenas metropolitanas, 10 independientes urbanos, 10 de municipios pequeños y 10 de programación estacional o municipal en periodo activo. Incluir islas y topónimos cooficiales. Elegir la muestra antes de consultar al proveedor y conservarla para comparar versiones. Es una prueba dirigida, sin representatividad nacional.

## Cómo saber si mejora

| Indicador | Cálculo y prueba de salida |
|---|---|
| Localización | Recintos verificados encontrados una sola vez entre los activos auditados. Informar por separado de municipios con al menos un cine y errores de radio. Cero resultados geográficamente imposibles en los casos conocidos. |
| Cartelera | En los mismos cines, días y hora de corte, medir pases oficiales recuperados sobre pases publicados y pases correctos sobre pases devueltos. Contar aparte fechas sin programación disponible. Objetivo del piloto en vivo durante dos semanas, al menos 95 % recuperados y 99 % correctos. |
| Precios | Recintos con tarifa general vigente entre los auditados. Contar aparte sesiones con precio final verificado. Cero promociones presentadas como tarifa universal. |
| Instalaciones y formatos | Separar recintos con datos generales, cines con ficha de todas las salas y sesiones con formato confirmado. Cero formatos inferidos por equipamiento. |
| Fiabilidad | Comparar latencia, consultas, errores de cuota, datos caducados y avisos duplicados con la versión anterior. Desactivar solo la fuente afectada ante resultados de otra ciudad o asignaciones erróneas. |

**Pruebas antes de publicar**

- [ ] Fijar fecha y datos de prueba sintéticos equivalentes al caso de Béjar. Los recuentos diarios del 13 al 19 deben ser 5, 0, 4, 0, 4, 2 y 2. Cotejar por separado la web vigente sin exigir que conserve la programación histórica.
- [ ] Verificar en CLI y MCP que dos fuentes del mismo cine producen un solo resultado, cuatro películas simultáneas siguen siendo cuatro y la misma sesión jamás genera dos avisos.
- [ ] Simular un sitio caído, una página sin horarios, un cambio de HTML, HTTP 429, un martes festivo, una película sin duración y el cambio de año y de hora en península y Canarias.
- [ ] Repetir el [contraste de cinco localidades y dos Renoir](cobertura.md) con datos contemporáneos. Comprobar que los cambios no rompen clientes que usan identificadores existentes, la instalación con `uv` ni las once herramientas del [MCP](mcp.md).
- [ ] Publicar resultados fechados por fuente y zona, con los fallos pendientes. No anunciar cobertura nacional completa a partir de este piloto.
