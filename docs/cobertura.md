# Fiabilidad de la cartelera · 13 de diciembre de 2026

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
