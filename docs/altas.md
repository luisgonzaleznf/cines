# Proponer y revisar recintos

Las propuestas quedan en `candidatos.sqlite3`, dentro del perfil local. Una propuesta nunca aparece en búsquedas ni dispara consultas a su web. Para incorporar un recinto al catálogo distribuido hace falta revisar su identidad, su actividad y las condiciones de la fuente.

## Añadir una propuesta

```sh
cines catalogo proponer "Cine de ejemplo" "Béjar" "https://cine.example/"
cines catalogo listar
```

Usa el nombre, el municipio y la dirección HTTPS pública del exhibidor o del ayuntamiento. Omite credenciales, parámetros y fragmentos. Repetir los mismos datos conserva la revisión anterior. El comando devuelve JSON con el identificador de cada propuesta.

Para compartir una propuesta en el repositorio, copia esta ficha en una incidencia. El comando local no la publica.

```text
Nombre del recinto
Municipio y provincia
Web oficial
Actividad observada y fecha del pase
Enlace a la evidencia
Nombre anterior o posible duplicado
```

La revisión manual acepta `regular`, `estacional`, `ocasional`, `sin_confirmar` o `cerrado`. Guarda la fecha y el enlace consultado. El campo `requiere_revision` señala fichas nuevas, ausentes y revisiones de actividad ocasional, estacional o dudosa con 30 días de antigüedad. Comprueba también las salas estacionales antes de cada temporada. Un cambio de operador o dirección exige revisar la identidad y conservar el identificador estable si sigue siendo el mismo recinto.

```sh
cines catalogo revisar jcyl-1284236227577 ocasional https://arevalo.es/evento/lectura-manifiesto-y-proyeccion-pelicula-dia-de-la-discapacidad/
```

## Actualizar Castilla y León

El [Registro de infraestructuras culturales de la Junta de Castilla y León](https://datos.gob.es/es/catalogo/a07002862-registro-de-infraestructuras-culturales1) se publica con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es_ES). CINES descarga el [CSV de la Junta](https://datosabiertos.jcyl.es/web/jcyl/risp/es/cultura-ocio/infraestructuras_culturales/1284305389968.csv), comprueba la jerarquía de provincias y extrae las fichas de «Cines y salas de audiovisuales». Normaliza El Barco de Ávila y conserva el identificador, nombre, municipio, provincia, coordenadas y enlace público al directorio. Descarta los campos de contacto y el resto de categorías.

```sh
# Una descarga puntual
cines catalogo actualizar

# Alternativa sin conexión, a partir de un CSV ya descargado
cines catalogo actualizar --csv /ruta/al/registro.csv

# Habilitar o detener la revisión semanal
cines catalogo activar
cines catalogo desactivar
```

La revisión semanal empieza desactivada. Al activarla, la siguiente búsqueda real que consulte cines revisará la fuente si nunca se ha importado o han pasado siete días desde la última actualización correcta. El modo demo y `catalogo listar` no descargan nada. No se instala una tarea en segundo plano.

La descarga se limita a 4 MiB y ocho segundos. Se reutilizan los validadores HTTP si están disponibles. SQLite coordina las actualizaciones y evita que dos procesos renueven simultáneamente la misma copia. Los fallos conservan el último corte válido y aplican espera progresiva y `Retry-After`. En el listado, `consulta` y `reintento` están en UTC. `corte_jcyl` reproduce la fecha publicada sin añadir un huso horario. Una ficha ausente queda marcada con `en_corte: false`. Si cambia el nombre, municipio, provincia o posición de una ficha, su revisión vuelve a `sin_confirmar`.

## Auditoría regional del 13 de diciembre de 2026

El corte de las 02:51:53 reproduce las 35 fichas, 25 municipios y nueve provincias de la [auditoría inicial](auditoria-castilla-leon.csv). La [revisión por recinto](revision-cyl.csv) añade las decisiones y las fuentes de evidencia. Las referencias numéricas del proveedor sirven para comprobar si sigue devolviendo la misma ficha en el mismo municipio. Las celdas vacías indican que falta confirmar esa correspondencia.

| Municipio | Recinto | Decisión y evidencia |
|---|---|---|
| Aguilar de Campoo | Cine Amor | Programación ocasional en el [festival de diciembre de 2026](https://aguilarfilmfestival.es/wp-content/uploads/2026/11/PROGRAMA-MANO-38AFF_web.pdf#page=4). |
| Arévalo | Teatro Castilla | [Proyección municipal del 8 de diciembre de 2026](https://arevalo.es/evento/lectura-manifiesto-y-proyeccion-pelicula-dia-de-la-discapacidad/). Actividad ocasional. |
| Baltanás | Cine Cooperativa | Pendiente. El [programa de Navidad](https://baltanas.es/programacion-navidad-2026-27/) sitúa el cine en el salón del Ayuntamiento. |
| Montemayor de Pililla | Cine Arenas | [Sesión doble en noviembre de 2025](https://montemayordepililla.bandomovil.com/comunicado.php?id=1458170). Revalidar antes de anunciar nuevos pases. |
| Villarino de los Aires | Cine Municipal | La [Universidad de Salamanca](https://comunicacion.usal.es/convocatoria/usal-los-ceas-lumbrales-vitigudino-acercan-figura-unamuno-al-mundo-rural) anunció una proyección el 19 de mayo de 2026. Actividad ocasional. |
| Zaratán | Cinesa Equinoccio | [Cierre en enero de 2021](https://www.larazon.es/castilla-y-leon/bolera-que-sostiene-tres-anos-megacentro-comercial-fantasma_202605116a0067f5b5b06629960ae879.html?outputType=amp). Excluir de las altas activas. |

También hay que revisar las coincidencias positivas. Santa María del Páramo aparecía en la consulta original aunque el [Cine Paramés había anunciado su cierre en diciembre de 2025](https://www.santamariadelparamo.com/cierra-el-cine-parames/2025/12/).

Desde la raíz del proyecto, con el entorno sincronizado, las dos primeras órdenes comprueban la referencia sin red. La tercera consulta los puntos públicos del estudio mediante la CLI en un perfil temporal. Si una consulta falla, se puede reanudar el mismo día reutilizando los resultados completos del primer archivo.

```sh
uv run python scripts/auditar_recintos.py
uv run python scripts/auditar_recintos.py --jcyl /ruta/al/registro.csv
uv run python scripts/auditar_recintos.py --en-vivo .venv/bin/cines > regional.json
uv run python scripts/auditar_recintos.py --en-vivo .venv/bin/cines --reanudar regional.json > regional-completo.json
```

Son 25 búsquedas por coordenadas, seis repeticiones por nombre y dos controles adicionales para Béjar. Se separan las peticiones al menos 4,5 segundos. Cada punto usa un radio de 10 km. Un recinto vecino puede ser válido sin contar como presencia municipal. `errores_geograficos` detecta distancias declaradas fuera del radio y destinos erróneos de la primera auditoría. `centros_distantes` señala para revisión localidades con centros separados por más de 30 km. Esa separación no mide la distancia al edificio.

## Muestra nacional

Los [40 recintos](muestra-nacional.csv) se fijaron antes de ejecutar la comparación del lote. La selección dirigida incluye diez sedes de cadenas metropolitanas, diez independientes urbanos, diez de municipios pequeños y diez de programación municipal o puntual. Incluye Palma y dos recintos de Las Palmas de Gran Canaria, además de topónimos como València, A Estrada y Donostia / San Sebastián. La fuente de cada fila permite revisar la selección. Hay 21 referencias de cartelera, diez fuentes secundarias, ocho anuncios de actividad ocasional y una ficha de exhibidor. Una ficha o una proyección anterior no certifica que haya sesiones en la fecha auditada.

La huella SHA-256 de la muestra es `16ba50d14d6b5ece54c5da8a8528dd88c650e37b7ecf0fdefe03084b64deeedf`. Se normalizan los saltos de línea a LF antes de comprobarla.

```sh
uv run python scripts/auditar_muestra.py
uv run python scripts/auditar_muestra.py --en-vivo --solo-recintos --desde 1 --limite 10
uv run python scripts/auditar_muestra.py --en-vivo --fecha 2026-12-15 > dia-15.json
uv run python scripts/auditar_muestra.py --resumir dia-15.json dia-16.json
```

La primera orden valida la muestra sin red. Con `--en-vivo`, el programa usa un perfil temporal y compara CarteleraCines.es con el catálogo combinado de CINES. Hace una captura por consulta distinta al proveedor, separada al menos 4,5 segundos de la anterior, y reutiliza los datos en ambos lados. Los conectores de exhibidores solo se consultan para recintos identificados por CINES. Las URLs del CSV son referencias para revisión humana. El programa no las visita.

El contraste exige el mismo municipio según el código INE, nombre o alias normalizado y distancia de hasta 10 km desde el centro. Los casos con varias coincidencias se separan. Los pases se comparan por cine, fecha, hora local, título, versión y sala disponible. Un valor nulo indica que falta una identificación única o una cartelera utilizable. Un resultado sin coincidencia puede deberse al nombre, al radio, al límite de 50 resultados o a la ausencia de cobertura. Los precios contabilizados son orientativos y las instalaciones pueden ser datos generales del complejo.

Para repetir la medición durante dos semanas, ejecutar una vez al día a la misma hora y guardar un archivo distinto por fecha. Sin `--fecha` se usa mañana en cada zona. `--resumir` rechaza duplicados por sede y día. El solapamiento mide coincidencias con el proveedor. Para calcular precisión y cobertura hacen falta los pases oficiales comprobados a la misma hora de corte. El [comparador de fuentes](../scripts/comparar_fuentes.py) permite comprobarlos con CSV autorizados. Estas observaciones no permiten extrapolar la cobertura a toda España.
