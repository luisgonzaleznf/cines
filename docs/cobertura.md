# Fiabilidad de la cartelera · 13 de diciembre de 2026

El [estudio de ampliación de cobertura](ampliacion-cobertura.md) analiza el caso de Multicines Béjar y contrasta 25 municipios de Castilla y León con un registro independiente.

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
go test ./internal/cartelera
```

Para repetir el cruce del día actual, habilita expresamente la consulta pública. El comando usa las cinco localidades fijas, sin agenda, coordenadas personales ni lista de pendientes. Muestra los recuentos por localidad y desactiva la caché de pruebas.

```sh
CINES_AUDIT=1 go test -count=1 -v -run '^TestCobertura$' ./internal/cartelera
```

La prueba externa avisa de errores de consulta y falla si recibe cines y filas pero ninguna coincide. Las cifras dependen de la fecha. Para el contraste independiente, revisa la programación oficial en la misma fecha local y anota por cadena las horas discordantes, los pases ausentes, las versiones y los enlaces. La CLI oculta los pases ya comenzados, así que al usarla limita ambas muestras a la misma franja futura.
