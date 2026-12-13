# Confirmar una película pendiente

CINES lee la exportación local de Letterboxd y compara cada película con el título en cartelera y el original. Ignora mayúsculas, tildes y diferencias de puntuación entre palabras. Exige el título completo y el mismo año. Un año de diferencia puede corresponder tanto a un estreno tardío como a una película distinta.

## Cuando cambia el título o el año

Si el año coincide, basta con registrar la traducción.

```sh
cines letterboxd alias "The Odyssey" "La odisea"
```

Si el estreno local figura con otro año, indica el de la exportación a la izquierda y el de cartelera a la derecha.

```sh
cines letterboxd alias "Cold Harbour (2025)" "Puerto frío (2026)"
```

La equivalencia conserva las dos parejas de título y año. Si omites el año de destino, se usa el de la exportación. Solo se interpreta como año la cifra de cuatro dígitos entre paréntesis al final, precedida de un espacio. El número en «Blade Runner 2049» forma parte del título.

Una equivalencia con año tiene prioridad. Cuando el mismo nombre aparece varias veces en la exportación, CINES ignora las equivalencias sin año de origen. Conviene indicar siempre el año para que la regla siga vinculada a la misma versión en futuras exportaciones.

## Cuando hay homónimos o faltan datos

Antes de filtrar por cine, formato u horario, CINES comprueba las sesiones recibidas de las localidades consultadas. Si una entrada coincide con dos identificadores de película distintos, omite ambas en pendientes y alertas. También omite las coincidencias que apuntan a varias filas del CSV y las que carecen de año, salvo que hayas confirmado la película por identificador o añadido el año que falta mediante una equivalencia.

Consulta la cartelera sin el filtro de pendientes y revisa la ficha. Busca el campo `pelicula_id` en la salida JSON.

```sh
cines cartelera --ciudad Madrid --fecha mañana --json
cines letterboxd alias "Cold Harbour (2025)" "cartelera:1234"
cines pendientes --ciudad Madrid --fecha mañana
```

Sustituye `1234` por el identificador de CarteleraCines de la película que has comprobado. La regla sustituye la equivalencia anterior para ese origen y acepta únicamente ese identificador, incluso si cambia el título o falta el año. La URL de Letterboxd y el identificador del cine pertenecen a otros sistemas.

Para corregir una regla, repite el comando con el mismo origen y el destino correcto. Las equivalencias se guardan en la configuración local. `cines letterboxd desvincular` elimina todas las equivalencias y la referencia a la exportación, y conserva los archivos originales.

El cruce solo puede detectar ambigüedades presentes en los datos recibidos. Si hay una sola película con ese nombre y año en cada fuente, ambas podrían ser obras distintas. Usa el identificador si conoces un caso así. CINES no consulta Letterboxd ni envía la lista al proveedor de horarios.
