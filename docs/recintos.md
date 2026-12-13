# Cambios de nombre, operador y recinto

La CLI, el MCP local y el [servicio público](remoto.md) comparten las correcciones del directorio. Los horarios se consultan por fecha y no forman parte del catálogo de nombres.

## Buscar un cine

```sh
cines cinemas Salamanca
cines cinema "Santa Marta de Tormes" --cinema "OCINE Tormes"
cines search Salamanca --cinema "Van Dyck Tormes" -d tomorrow
cines search Vigo --cinema "OCINE Premium Gran Vía" -d tomorrow
```

El [centro comercial El Tormes](https://ocinetormes.es/cartellera) pasó a estar gestionado por OCINE [el 1 de octubre de 2026](https://www.tribunasalamanca.com/noticias/460999/ocine-toma-desde-hoy-el-relevo-de-van-dyck-en-los-cines-de-el-tormes). `Van Dyck Tormes` sigue funcionando como nombre anterior completo. `Van Dyck` busca los cines del centro de Salamanca. `O Cine Tormes` es otra forma de buscar OCINE Tormes.

La ficha de cada cine enlaza con el exhibidor. Los horarios de [OCINE Tormes](https://tucine.app/cine/1893-ocine-tormes/) y [OCINE Premium Gran Vía](https://tucine.app/cine/754-ocine-premium-gran-via/) proceden de Tu Cine. Se comprueban la URL canónica, el nombre, el municipio, el centro comercial, la fecha y la hora visible. Se leen hasta seis fichas de películas por consulta y recinto para completar duraciones. La ausencia de horarios puede significar que todavía no se ha publicado la programación.

En [Vigo](https://ocinepremiumgranvia.es/) y Santa Marta se usa la referencia geográfica del centro comercial que publica la guía. En [Sevilla](https://sevilla.cinesaxion.com/index?pag=contacto), Axión Aleste tiene su propia dirección y su propio identificador de cartelera. Su [posición aproximada](https://mapcarta.com/es/N13650354859) procede de [OpenStreetMap y sus colaboradores](https://www.openstreetmap.org/copyright). Es un recinto diferente al antiguo [cine de Zona Este](https://www.diariodesevilla.es/sevilla/sevilla-pierde-cine-barato-cierre_0_2005066806.html).

## Criterios de corrección

1. **Mismo recinto y nueva marca.** La [tabla de correcciones](../src/cines/datos/identidades.json) comprueba el identificador de origen, el nombre, la localidad y la huella de la dirección y el código postal. Conserva el identificador y permite buscar el nombre anterior completo. Una identidad que ha cambiado exige revisión.
2. **El proveedor tiene dos fichas de operadores sucesivos.** Se usa el identificador del cine actual. Cada sesión y cada entrada pertenecen a la ficha que las publica. El cine anterior no aporta entradas, horarios ni distancias al nuevo.
3. **Cierre documentado.** Se omite la ficha antigua si coincide su identidad. Una cartelera vacía o la ausencia del cine en una lista de participantes no justifican una baja.
4. **Cines próximos y homónimos.** Se contrastan las sesiones con los identificadores seleccionados en cada localidad. Las coincidencias de nombre o calle son indicios para revisar, no una prueba de que dos salas sean la misma.

El catálogo de [recintos verificados](../src/cines/datos/recintos.json) permite localizar sedes que faltan en la búsqueda de proximidad. Para comprobar un cambio de operador, consulta la fuente enlazada por cada regla y confirma la dirección en la web del exhibidor. Las carteleras se actualizan con las consultas. Los cambios de identidad requieren actualizar los datos verificados y publicar una versión.

## Comprobar si una ficha necesita revisión

```sh
uv run python scripts/auditar_identidades.py --ciudad Barcelona --fecha mañana
```

El comando consulta el directorio en un radio de 10 km y la programación del municipio indicado. Señala fichas que han cambiado, posibles duplicados y bajas que vuelven a publicar pases. Solo escribe en la salida estándar. No modifica el catálogo.

El contraste incluye dos precauciones. Una dirección puede corresponder a salas diferentes, como explica [Mooby](https://www.moobycinemas.com/quienes-somos). También puede haber reaperturas, como la del [Cine Cervantes de Sevilla](https://www.diariodesevilla.es/sevilla/cine-cervantes-balance-reapertura-no_0_2004425896.html). Antes de modificar el catálogo hay que comprobar cuál es la situación actual.
