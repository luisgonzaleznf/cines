# Contrastar dos semanas de programación

El [comparador](../scripts/comparar_fuentes.py) mide qué cambia al incorporar un lote de fuentes a CINES. Trabaja sin red con tres CSV autorizados y la [muestra de 40 recintos](muestra-nacional.csv) fijada antes de las consultas. Comprueba su huella mediante el mismo código que la [auditoría nacional](../scripts/auditar_muestra.py). No instala conectores ni modifica el catálogo.

**Estado del estudio**. La herramienta permite comprobar los criterios de la [fase 5](../PLAN.md#fase-5). Las pruebas sintéticas verifican el cálculo. Para evaluar un lote real hay que completar dos semanas de mediciones y conservar la evidencia de los permisos y las fuentes utilizadas.

## Preparar el contraste

1. Fija el primer día local del intervalo de 14 días consecutivos. Acuerda una hora de corte diaria por sede y mantén el mismo criterio en las tres series. Usa la zona de la muestra, incluida `Atlantic/Canary`. El corte puede ser el propio día o la víspera.
2. Prepara la **referencia** con todos los pases oficiales comprobados. Registra la **base** con el resultado antes del cambio y la **candidata** con la salida real después de integrar el lote. Mantén iguales los recintos, fechas, radio y filtros. Si el proveedor nuevo elimina algún pase anterior, debe poder observarse en la candidata.
3. Asigna un identificador común a cada película tras comprobar la correspondencia entre fuentes. Revisa homónimos, versiones y salas. Conserva aparte los permisos de uso, versiones del software, cuota, presupuesto y cualquier incidencia de identificación. Excluye del CSV ubicaciones personales, cuentas, agenda, listas privadas y claves de acceso.

La auditoría de recintos produce recuentos agregados. Por sí solos esos recuentos no permiten comprobar la identidad de los pases. Este contraste requiere el desglose de cada sesión.

## Formato de los tres CSV

Usa UTF-8 y comas como separador. La cabecera es idéntica en los tres archivos.

```csv
id,fecha,estado,corte,pelicula_id,hora,sala,version,coste_eur,latencia_ms,fuera_radio,avisos_duplicados
```

Por cada combinación de recinto y fecha escribe **una fila de observación**. Si su estado es `ok`, añade después una fila por pase. En los dos tipos de fila se repiten `id` y `fecha`. El resto de campos que no correspondan se dejan vacíos.

| Campo | Qué registrar |
|---|---|
| `id` | Identificador de la muestra como texto, conservando el cero inicial. |
| `fecha` | Día local de la sesión en formato `YYYY-MM-DD`. |
| `estado` | En la fila de observación, uno de los valores de la tabla siguiente. En las filas de detalle, `pase`. |
| `corte` | Solo en la observación. Instante de comparación RFC 3339 con segundos y zona. Los tres archivos deben referirse al mismo instante de corte para ese recinto y fecha. |
| `pelicula_id`, `hora` | Solo en el detalle. ID común de la película y hora local `HH:MM`. Las horas ambiguas o inexistentes por cambios de huso requieren revisión. |
| `sala`, `version` | Solo en el detalle. Identificador de sala y versión verificada del pase. Deja vacío lo que la fuente no acredite. |
| `coste_eur` | Una vez por observación, en euros con punto decimal y hasta ocho decimales. Reparte los costes compartidos para contarlos una sola vez. |
| `latencia_ms` | Tiempo total de la observación en milisegundos enteros. |
| `fuera_radio` | Número de recomendaciones fuera del radio de control, comprobado durante la medición. |
| `avisos_duplicados` | Número de avisos repetidos detectados durante el ensayo, sin enviar notificaciones reales. |

Los cuatro últimos campos son necesarios en la base y la candidata para que el lote pase a revisión. Son opcionales en la referencia. Un cero indica que se ha comprobado el valor. Una celda vacía indica que falta la medición.

| Estado de observación | Interpretación |
|---|---|
| `ok` | Sede identificada con uno o más pases. |
| `sin_pases` | Sede identificada y ausencia de pases confirmada para ese día. |
| `sin_recinto` | Búsqueda completada sin encontrar esa sede. Solo se admite en la base y la candidata. |
| `sin_publicar` | La programación aún no estaba disponible. |
| `fallo`, `cuota` | Consulta fallida o límite del proveedor alcanzado. |

## Ejecutar y leer el resultado

Desde la raíz del proyecto con las dependencias instaladas, define `INICIO` con la primera fecha local evaluada. Los tres archivos deben contener exclusivamente las fechas del intervalo.

```sh
PYTHONPATH=src .venv/bin/python scripts/comparar_fuentes.py \
  --desde "$INICIO" \
  --referencia referencia.csv \
  --base base.csv \
  --candidata candidata.csv > comparacion.json
```

El informe JSON incluye totales, resúmenes por día y recinto, las 560 combinaciones esperadas y una sección de operación por fuente. No publica los identificadores de películas ni el detalle de las sesiones. `coste_eur_observado` es una cadena decimal para conservar la precisión. La latencia p95 toma el valor en la posición del 95 % redondeada hacia arriba en la serie ordenada, empezando en uno.

El comparador identifica el pase por recinto, día, película, hora, sala y versión. Para sala y versión normaliza mayúsculas, espacios y composición Unicode. Un campo vacío solo coincide con otro vacío. Una sala desconocida y otra confirmada generan una discrepancia que conviene revisar. Los solapamientos totales cuentan coincidencias únicas entre las dos salidas. Los solapamientos correctos exigen además que el pase figure en la referencia.

**Cobertura** es la proporción de pases oficiales distintos recuperados. **Precisión** es la proporción de pases correctos distintos sobre todas las filas de pases devueltas, incluidas las repetidas. El informe suma los recuentos antes de dividir. Si el denominador es cero, devuelve `null`. Solo se puntúan observaciones comparables. Los fallos, fechas futuras de corte, cortes distintos, observaciones ausentes y jornadas sin programación publicada dejan la serie incompleta.

| Código | Resultado |
|---|---|
| 0 | `revisar`. Las mediciones cumplen los criterios cuantitativos. Hace falta revisar permisos, cuota, coste, latencia y mantenimiento. |
| 1 | `no_apto`. Consulta `motivos` y `recintos_sin_serie_completa`. El JSON sigue disponible para diagnosticar las diferencias. |
| 2 | Entrada inválida. El programa indica el error por la salida de diagnóstico. |

Para pasar a revisión se exigen 14 días consecutivos de cortes comparables por recinto, controles medidos, referencia sin duplicados, cobertura global mínima del 95 % y precisión global mínima del 99 %. La candidata debe aportar al menos un pase o recinto verificado adicional y conservar los ya validados. También se exige que no introduzca pases repetidos, avisos duplicados ni recomendaciones fuera de radio. El programa no puede certificar la autorización de los datos ni la veracidad de los controles declarados. La muestra dirigida no permite extrapolar el resultado a toda España.

Para repetir las pruebas sin red ejecuta `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_comparar_fuentes.py`.
