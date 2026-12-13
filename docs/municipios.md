# Municipios y distancias

CINES resuelve los nombres de **8.132 municipios españoles** con un [índice local](../src/cines/datos/municipios.csv) de 439 KiB. La búsqueda geográfica funciona sin conexión. Consultar la programación o pedir una ruta puede requerir conexión.

| Entrada | Resultado |
| --- | --- |
| `Bejar` o `Béjar, Salamanca` | Béjar, INE 37046 |
| `Barco de Ávila, El` o `Barco de Avila` | El Barco de Ávila, INE 05021 |
| `Donostia` o `San Sebastián, Guipúzcoa` | Donostia/San Sebastián, INE 20069 |
| `Aguilar` | Varias opciones, entre ellas Aguilar de Campoo y Aguilar de Campos |
| `Aguilar, Palencia` | Aguilar de Campoo, INE 34004 |
| `Águilas` | Águilas, Murcia, INE 30003 |

El índice admite mayúsculas, nombres sin tildes, artículos iniciales o pospuestos y cada parte de los nombres cooficiales separados por una barra. Incluye también [variantes de uso común](../src/cines/geografia.py), como Bilbao y Bilbo. Los nombres completos tienen prioridad sobre los que omiten el artículo. Se pueden distinguir «Granada» y «La Granada, Barcelona».

Cuando varios municipios comparten nombre, se ofrecen hasta diez opciones con provincia. También se ofrecen opciones para comienzos de nombre de al menos cuatro caracteres que coincidan con varias localidades en palabras enteras. Un parecido ortográfico por sí solo nunca identifica el municipio. El índice no enumera todos los barrios, pedanías o nombres históricos.

## Procedencia y precisión

Datos consultados el 13 de diciembre de 2026. El total coincide con los municipios que el [INE contabiliza a 1 de enero de 2026](https://www.ine.es/dyngs/Prensa/Censo22026.htm). Cada fila conserva el código municipal de cinco dígitos, incluidos los ceros iniciales.

1. Los nombres, provincias, códigos y puntos de referencia municipales proceden del [Nomenclátor Geográfico de Municipios y Entidades de Población del IGN](https://centrodedescargas.cnig.es/CentroDescargas/detalleArchivo?sec=9000004). El generador utiliza la [copia de ENTIDADES.2025.csv de OSM-es](https://github.com/OSM-es/validador-ine/blob/a9ff1cedf3efe8ecb217d5b2bc24836035488770/ENTIDADES.2025.csv). Se fija la revisión y se comprueba su huella SHA-256. Esta tabla procede del nomenclátor y no incorpora geometrías de OpenStreetMap.
2. Para **8.052 municipios**, el código de once dígitos de su capital municipal coincide con un único [núcleo de población de la API del IGN](https://api-features.ign.es/collections/nuc?f=html). Se usa el punto de ese núcleo, redondeado a seis decimales. El campo `origen` indica `IGR-PO`. La cuarta posición de `capital` identifica la capitalidad municipal según las [especificaciones del IGN, anexo I, apartado 3.8](https://www.ign.es/resources/IGR/Poblaciones/IGN_especificaciones_IGR-PO.pdf#page=87).
3. Para **80 municipios** sin ese cruce inequívoco se conserva el punto municipal del nomenclátor, con dos decimales y `origen=NGMEP`. La precisión es menor y puede afectar a búsquedas con radios pequeños.

Las coordenadas son referencias de población. Para conocer la distancia desde un lugar concreto, usa coordenadas explícitas. La función `distance` mide kilómetros en línea recta sobre una esfera de radio medio 6.371,0088 km mediante la fórmula de Haversine. Las rutas por carretera o a pie pueden ser más largas.

Los 25 nombres de la [auditoría de Castilla y León](auditoria-castilla-leon.csv) se resuelven sin provincia. Sus referencias municipales distan entre 0,11 y 3,15 km de los puntos medios de las fichas culturales de la muestra. Esta prueba comprueba la ubicación. La actividad del cine y sus pases requieren verificación independiente.

## Regeneración

Desde la raíz del proyecto y con Python 3.12 o posterior, ejecuta las siguientes órdenes. Solo la primera consulta las dos fuentes públicas. Puedes aportar las copias originales con `--entidades RUTA_CSV --nucleos RUTA_JSON` y comparar el resultado sin conexión.

```sh
python3 scripts/actualizar_municipios.py --salida /tmp/cines-municipios.csv
diff -u src/cines/datos/municipios.csv /tmp/cines-municipios.csv
PYTHONPATH=src python3 -m unittest discover -s tests -p test_geografia.py
```

La copia distribuida tiene SHA-256 `c15e5d087fb41e8d3969c664d0f0cd2cf6a78ceb4333273088bc8f2aa3b16bd1`. La API del IGN puede cambiar. Ante diferencias, revisa las filas afectadas antes de regenerar sin `--salida`. Para otra edición del nomenclátor, contrasta los códigos con el INE, cambia la referencia y la huella en el [generador](../scripts/actualizar_municipios.py) y actualiza las pruebas y esta ficha. El generador valida la cobertura y los identificadores antes de sustituir el CSV mediante una operación atómica.

## Reconocimiento y licencia

Obra derivada de NGMEP CC-BY 4.0 ign.es. Obra derivada de IGR-PO CC-BY 4.0 scne.es. CINES ha seleccionado y combinado columnas de ambos productos, redondeado coordenadas y añadido variantes para la búsqueda.

Fuentes del [Instituto Geográfico Nacional](https://www.ign.es/web/politica-datos) y el [Sistema Cartográfico Nacional](https://www.scne.es/tablaProductos.html). La [API del IGN](https://api-features.ign.es/?f=html) publica los datos con atribución CC BY 4.0 ign.es. Consulta las condiciones de [Creative Commons Reconocimiento 4.0](https://creativecommons.org/licenses/by/4.0/deed.es).
