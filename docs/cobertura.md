# Cobertura y fiabilidad de la cartelera

La CLI y los dos servidores MCP parten del mismo directorio y aplican las mismas reglas de contraste. Las fuentes pueden cambiar entre consultas. Si buscas una película concreta, indica el cine y la fecha para que CINES pueda dedicar más consultas a esa sala.

## Qué se comprueba

| Pregunta | Cómo se resuelve |
| --- | --- |
| ¿Qué cines hay cerca? | [CarteleraCines.es](https://www.carteleracines.es/) localiza hasta 50 cines. El [directorio complementario](recintos.md) identifica otras sedes y corrige nombres y municipios. |
| ¿Qué ponen ese día? | CINES cruza la fecha y el identificador de cada cine. Consulta hasta seis localidades y, cuando existe un lector para el recinto, busca pases en la programación del propio cine. |
| ¿Faltan horarios? | El [mapa de correspondencias](../src/cines/datos/contrastes.json) identifica 213 recintos de ambas guías mediante el nombre y la ubicación. Si cambia la identidad, se descarta ese cruce. Una consulta contrasta hasta cinco sedes con [Tu Cine](https://tucine.app/), empezando por las que no tienen pases. |
| ¿Se puede comprar? | Cuando hay una única sesión y un enlace de venta válido, CINES puede mostrarlo. Los pases añadidos desde una segunda guía se marcan `sin_confirmar` y no reciben una entrada de otra sesión. La disponibilidad la confirma la taquilla. |

## Programación publicada por los cines

CINES consulta la programación de estos recintos según el lugar, la fecha y el tipo de búsqueda.

- [Multicines Béjar](https://www.multicinesbejar.com/), [Broadway Valladolid](https://cbroadway.net/broadway.html), [Van Dyck Salamanca](https://salamanca.cinesvandyck.com/cartelera), [Cine Juventud](https://cinejuventud.com/) y [Palacio de Congresos de Jaca](https://congresosjaca.es/programas/cine-en-jaca/).
- [Renoir](https://www.cinesrenoir.com/) en Princesa, Retiro, Plaza de España y Floridablanca, [Verdi Madrid](https://madrid.cines-verdi.com/cartelera), [7 Infantes](https://www.cines7infantes.com/), [Golem Yamaguchi](https://www.golem.es/golem/golem-yamaguchi/) y [Cine Albéniz](https://cinealbeniz.com/cartelera/).
- [Multicines Tenerife](https://multicinestenerife.com/cartelera-tenerife) en La Laguna. Se lee el horario semanal de la web del cine. Una actividad de «Charlas de Cine» conserva su hora de inicio y su idioma. El metraje de la película excluye el tiempo que pueda durar el coloquio.
- [Cines Babel](https://cinesbabel.com/cartelera/), [NUMAX](https://www.numax.org/cinema?locale=es), [Cristal](https://www.cristalcines.com/peliculas/cartelera) y [Multicines Norte](https://multicinesnorte.eu/).
- [Cineteca Madrid](https://www.cinetecamadrid.com/programacion?to=today), [Filmoteca de Zaragoza](https://filmotecazaragoza.com/programacion/) y el [Teatro Principal de Donostia](https://www.donostiakultura.eus/es/visitanos/teatros-salas/teatro-principal) a través de [Kulturklik](https://opendata.euskadi.eus/catalogo/-/kulturklik-agenda-cultural/). Consulta las [fuentes locales y su atribución](recintos.md#fuentes-locales-y-atribución).

Una consulta por ciudad puede agotar el límite de fuentes antes de revisar todas las películas. Si aparece un aviso de cobertura parcial, repite la búsqueda con el cine y el título. Cuando una película se anuncia como parte de un ciclo o de un programa doble, se conserva ese contexto. Los datos de duración de una sola obra no bastan para calcular el final de todo el programa.

## Si los datos discrepan

- **Hora y sala.** Se compara el día local, el cine, la película y la hora. Se distinguen las versiones simultáneas. Una diferencia de idioma nunca autoriza a reutilizar un enlace de venta de otra versión.
- **Origen.** Lee `fuente_sesion` y los avisos. Cuando una de las guías corrige un horario según una regla específica del recinto, el aviso incluye también la hora discrepante. Si no es posible decidir, comprueba los pases en la web del cine.
- **Versión.** Una sala puede publicar el formato de imagen y omitir el idioma. Una etiqueta 2D no implica doblaje. Si CINES ha podido verificar el idioma por separado, muestra `fuente_version` y `version_comprobada_en`.
- **Regreso.** Ante dos duraciones distintas sin una respuesta concluyente del cine, consulta `duraciones_publicadas`. Se calcula la vuelta con la mayor. Un pase sin duración puede aparecer en la cartelera pero queda fuera de una búsqueda con hora máxima de regreso.
- **Lista vacía.** Para hoy se excluyen los pases comenzados y aquellos a los que ya no se llega. Para fechas futuras, comprueba si el cine ya ha publicado ese día. La falta de datos no demuestra un cierre.

### Horarios en Canarias

Las sesiones de las islas se expresan en `Atlantic/Canary`. En invierno una hora terminada en `Z` equivale a la hora local de Canarias. En verano el desfase es `+01:00`. El agente debe conservar la zona que devuelve CINES.

En [Meridiano](https://cineyelmo.com/es?cinema=meridiano-santa-cruz-tenerife), [Las Arenas](https://cineyelmo.com/es?cinema=cinepolis-las-arenas), [Alisios](https://cineyelmo.com/es?cinema=premium-alisios-las-palmas), [Las Terrazas](https://terrazas.artesiete.es/Cine/1/Artesiete-terrazas) y [7 Palmas](https://ocinepremium7palmas.es/cartellera), la guía puede mostrar la hora correcta con el desfase peninsular en los datos de la página. Para usar esas horas se exige que todas las etiquetas sigan el mismo criterio y que coincidan al menos dos películas y dos horas distintas en la misma sede y fecha. Debe coincidir más de la mitad de la lista más corta y haber más coincidencias que al desplazar la guía una hora en cualquier sentido.

Si falla la comprobación, CINES conserva los datos de la fuente principal y avisa. Nunca mueve la sesión una hora para hacerla coincidir. Las horas ambiguas o inexistentes al cambiar de horario se descartan.

## Salas y aforo

La ficha de cuatro cines Renoir ofrece información por sala cuando la publica el exhibidor. Multicines Béjar indica el número de salas y el equipamiento del edificio.

También se ha comprobado el número total de salas de [Gorbeia](https://www.cinesgorbeia.com/informacion-y-contacto/), [Myrtea](https://www.neocine.es/cine/5/premium-myrtea), [Aragonia](https://aragonia.es/ocio/cines-aragonia/), [Imaginalia](https://www.imaginalia-albacete.com/local/cine-yelmo-albacete/), [Kinépolis Alicante](https://empresas.kinepolis.es/cines/kinepolis-alicante/) y [Plaza Loranca 2](https://www.plazaloranca2.com/tienda/cines-loranca). Las seis referencias incluyen el enlace y la fecha de comprobación. Se descartan si cambia la identidad de la sede o si han pasado más de 90 días sin revisión.

En `get_cinema`, `instalaciones.numero_salas` y `aforo_total` describen el edificio. Para identificar la sala de un pase concreto usa el campo `sala` de esa sesión. La ficha del edificio por sí sola no acredita que el pase sea accesible o se proyecte en un formato específico.

## Cuándo se actualizan los datos

La programación se actualiza al consultar. Los horarios de los exhibidores y de la segunda guía se reutilizan durante 15 o 30 minutos según la fuente. El proveedor general puede adelantar o retrasar sus propias actualizaciones. Si el proveedor limita el acceso, CINES respeta la pausa y muestra un aviso cuando el contraste queda incompleto.

| Datos | CLI y MCP local | MCP público |
| --- | --- | --- |
| Tarifas actualizadas por consulta | Hasta 24 horas | Hasta 1 hora |
| Instalaciones consultadas en directo | Hasta 30 días | Hasta 24 horas |

Las tarifas de [Myrtea](https://www.neocine.es/cine/5/premium-myrtea) y [Axion Córdoba](https://cordoba.cinesaxion.com/index?pag=promociones) caducan a los 30 días. Hasta la siguiente revisión se conserva el enlace y se indica que el precio está sin confirmar. Por las condiciones de [Neocine](https://www.neocine.es/w/35/aviso-legal) y [Axion](https://cordoba.cinesaxion.com/index?pag=aviso-legal), CINES evita descargar sus páginas automáticamente. Para las sesiones de esos recintos contrasta las guías y enlaza la cartelera oficial.

[Multicines Tenerife](https://multicinestenerife.com/precios-cine-en-tenerife) y [OCINE Premium 7 Palmas](https://ocinepremium7palmas.es/precios-y-promociones) también usan referencias de 30 días. En La Laguna se indica por separado la tarifa reducida de ciertos horarios. En 7 Palmas los suplementos por Dolby Atmos, 3D y Screen X no se suman automáticamente. Los estrenos del miércoles pueden quedar fuera del descuento.

Los cambios de operador, las equivalencias de recintos y las verificaciones puntuales de duración o idioma se revisan aparte. CINES vuelve a comprobar la identidad de la película o del pase antes de usarlos. Las comprobaciones puntuales no crean sesiones.

Los [metrajes contrastados](../src/cines/datos/metrajes.json) se aplican durante un máximo de 30 días solo si siguen coincidiendo el identificador, nombre y localidad del cine y el identificador y título de la película. Se excluyen ciclos y encuentros posteriores. Una ficha actual del cine para esa sesión tiene prioridad. Si una sala publicó 120 minutos y dos guías indican 140 y 150, el agente debe explicar que CINES calcula la vuelta con 150. Se suma el margen de anuncios que hayas indicado.

## Antecedentes del 13 de diciembre de 2026

Los siguientes datos corresponden a versiones anteriores a la ampliación de fuentes. Las cifras se refieren a los días, lugares y consultas que se indican en cada apartado.

El [estudio de ampliación de cobertura](ampliacion-cobertura.md) analiza el caso de Multicines Béjar y contrasta 25 municipios de Castilla y León con un registro independiente.

## Resultados de CINES 0.5.0

La [medición regional y nacional](altas.md#resultados-de-las-auditorías) informa de presencia, sesiones y casos pendientes por separado. La versión 0.5.0 combina el [índice de 8.132 municipios](municipios.md) con [recintos verificados](../src/cines/datos/recintos.json), horarios de [Béjar](https://www.multicinesbejar.com/) y [Broadway](https://cbroadway.net/broadway.html), y enlaces de [29 sedes de cadenas](cadenas.md).

En Béjar se reprodujeron los 17 pases de seis películas del 13 al 19 de diciembre de 2026. El martes 15 hay cuatro pases a las 20:30. Los 119 minutos de *El mal padre* y un margen de 15 minutos dan una salida estimada a las 22:44. Con 20 minutos de vuelta, la llegada sería a las 23:04. La [tarifa publicada](https://www.multicinesbejar.com/precios) en el momento de la prueba era de 5 € el martes no festivo y 8 € en festivo, con 1 € adicional por las gafas 3D cuando proceda.

Los siguientes recuentos se refieren exclusivamente al proveedor general antes de integrar las nuevas fuentes.

## Cruce de datos de CarteleraCines.es

El recuento de las 18:06:43 UTC reprodujo el total de la primera consulta. De 796 filas con fecha e identificador de cine coincidentes, 796 tenían duración válida, 312 (39,2 %) incluían una etiqueta de versión y 348 (43,7 %) tenían un enlace de entradas aceptado por el adaptador.

| Localidad | Cines cercanos | Con sesiones | Filas | Con duración | Con versión | Con enlace |
|---|---:|---:|---:|---:|---:|---:|
| Madrid | 40 | 17 | 310 | 310 | 148 | 172 |
| Barcelona | 18 | 15 | 331 | 331 | 157 | 33 |
| Valladolid | 5 | 4 | 62 | 62 | 7 | 62 |
| Medina del Campo | 1 | 1 | 12 | 12 | 0 | 0 |
| Las Palmas de Gran Canaria | 3 | 3 | 81 | 81 | 0 | 81 |
| **Total** | **67** | **40** | **796** | **796** | **312** | **348** |

Al repetir la prueba a las 18:11:54 UTC, el total bajó a 790 filas. Madrid pasó de 310 a 304, con 143 etiquetas de versión y 166 enlaces. Los recuentos de las otras cuatro localidades se mantuvieron. Estos datos describen el momento de la consulta. Sin un historial de cada sala no se puede atribuir la diferencia a cancelaciones.

La prueba toma un radio de 5 km desde la referencia de cada localidad, con un máximo de 50 cines por consulta. Cruza los identificadores de proximidad con la cartelera del municipio consultado para el día local en Europe/Madrid o Atlantic/Canary. Incluye pases anteriores a la consulta y cuenta filas antes de eliminar duplicados. Solo cuenta duraciones de 1 a 1440 minutos, etiquetas con texto y enlaces HTTPS del dominio www.carteleracines.es bajo /tickets/.

Ambas consultas proceden del mismo proveedor. Los cines cercanos pueden pertenecer a otro municipio o carecer de programación ese día. La diferencia de 27 cines no basta para atribuir omisiones. Una etiqueta vacía tampoco indica doblaje. En Las Palmas y Medina del Campo, por ejemplo, el filtro VOSE excluiría toda la muestra.

## Contraste con la cartelera oficial de Renoir

Se cotejaron los pases del día completo del 13 de diciembre en dos cines de Madrid, incluidos los ya comenzados. Se compararon cine, fecha local, película y hora, admitiendo diferencias de puntuación y subtítulo comercial. En la web de la cadena se contó una vez cada pase repetido por la presentación de la página.

| Cine y fuente oficial | Horas coincidentes | VOSE coincidentes | Versión ausente en el proveedor | Enlace presente en ambas fuentes |
|---|---:|---:|---:|---:|
| [Cines Princesa](https://www.cinesrenoir.com/cine/cines-princesa/cartelera/) | 39/39 | 30 | 9 | 39 |
| [Renoir Retiro](https://www.cinesrenoir.com/cine/renoir-retiro/cartelera/) | 16/16 | 12 | 4 | 16 |
| **Total** | **55/55** | **42** | **13** | **55** |

La cadena especificaba castellano original en los 13 pases sin etiqueta. No se observaron versiones contradictorias. La presencia de un enlace en ambas fuentes no garantiza que las redirecciones lleven al mismo pase. No se siguieron los enlaces de afiliación ni se reservaron butacas. Las páginas oficiales cambian cada día. Solo se conservaron recuentos.

La muestra corresponde a una cadena y una ciudad. Queda por comprobar el destino de las entradas, ampliar la comparación a otras cadenas y medir cuánto tarda el proveedor en reflejar un cambio de hora o una cancelación. La hora de consulta no identifica la última actualización de los datos.

## Repetir las pruebas

Desde la raíz del proyecto, las pruebas con respuestas sintéticas no requieren conexión una vez instaladas las dependencias.

```sh
uv run python -m unittest discover -s tests -p "test_cartelera*.py"
```

Para repetir el cruce del día actual, habilita expresamente la consulta pública. El comando usa las cinco localidades fijas, sin agenda, coordenadas personales ni lista de pendientes. Muestra los recuentos por localidad con un cliente nuevo.

```sh
CINES_AUDIT=1 uv run python -m unittest discover -s tests -p "test_cartelera_live.py" -v
```

La prueba externa avisa de errores de consulta y falla si recibe cines y filas pero ninguna coincide. Las cifras dependen de la fecha. Para el contraste independiente, revisa la programación oficial en la misma fecha local y anota por cadena las horas discordantes, los pases ausentes, las versiones y los enlaces. La CLI oculta los pases ya comenzados, así que al usarla limita ambas muestras a la misma franja futura.
