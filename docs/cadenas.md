# Enlaces a las carteleras de las cadenas

Este documento describe los enlaces iniciales. La [guía del catálogo](recintos.md) explica las correcciones posteriores y cómo conservar los nombres anteriores para búsquedas.

El 13 de diciembre de 2026 se contrastaron las identidades de un lote de **29 sedes** entre 231 identificadores distintos de CarteleraCines.es recogidos en 19 consultas geográficas. Hay 21 destinos de sede y una portada compartida por ocho cines. Esta cifra mide la incorporación de enlaces. Los horarios de estas fichas siguen dependiendo del proveedor de la cartelera.

El campo `url_cartelera` permite consultar al exhibidor. No acredita que se vendan entradas para un pase, ni tarifas, equipamiento, formatos o apertura en una fecha. CINES solo descarga una cartelera cuando existe un [lector específico](cobertura.md#programación-publicada-por-los-cines). Los enlaces de venta de una sesión conservan su propia validación.

## Qué se comprobó

| Cadena | Sedes | Comprobación |
| --- | ---: | --- |
| mk2 y CineSur | 9 | Se cotejaron las [ocho sedes de CineSur](mk2.md) con el selector de [mk2](https://www.mk2cines.es/). Todas enlazan su portada. [Cine Paz](https://www.cinepazmadrid.es/) cuenta con portada propia. El adaptador de mk2 sigue desactivado. |
| OCINE | 7 | El [selector oficial](https://www.ocine.es/) remite a la web de cada cine. Se comprobó el título de la página de cartelera de [7 Palmas](https://ocinepremium7palmas.es/cartellera), [Màgic Badalona](https://ocinemagic.es/cartellera), [Los Fresnos](https://ocinepremiumlosfresnos.es/cartellera), [Porto Pi](https://ocinepremiumportopi.es/cartellera), [Aqua](https://ocinepremiumaqua.es/cartellera), [X-Madrid](https://ocineurbanxmadrid.es/cartellera) y [Caleido](https://ocineurbancaleido.es/cartellera). |
| Cine Yelmo | 7 | Las direcciones oficiales identifican [Ideal](https://www.yelmocines.es/cartelera/madrid/yelmo-cines-ideal), [Las Arenas](https://www.yelmocines.es/cartelera/las-palmas/yelmo-cines-las-arenas), [Meridiano](https://www.yelmocines.es/cartelera/santa-cruz-tenerife/meridiano), [Plaza Mayor](https://www.yelmocines.es/cartelera/malaga/yelmo-cines-plaza-mayor), [Alisios](https://www.yelmocines.es/cartelera/las-palmas/yelmo-cines-premium-alisios), [Ocimax Gijón](https://www.yelmocines.es/cartelera/asturias/ocimax-gijon) y [Lagoh](https://www.yelmocines.es/cartelera/sevilla/-premium-lagoh). En algunos casos Yelmo redirigió a su nueva interfaz con el identificador de cine en la dirección. |
| Cinesa | 3 | El [centro de ayuda de Cinesa](https://ayuda.cinesa.es/hc/es/articles/7536316831389--Qu%C3%A9-promociones-activas-hay-actualmente) distingue Diagonal, SOM Multiespai y Zubiarte. Los enlaces de la cadena se contrastaron con [FilmAffinity](https://www.filmaffinity.com/es/theater-showtimes.php?id=217), [Bicing Barcelona](https://www.bicing.barcelona/es/avantatges/cultura/cinesa) y el [centro comercial Zubiarte](https://zubiarte.com/cartelera/) respectivamente. |
| Kinépolis | 3 | Se verificó la identidad en las fichas del exhibidor de [Ciudad de la Imagen](https://empresas.kinepolis.es/cines/kinepolis-ciudad-de-la-imagen/), [Valencia](https://empresas.kinepolis.es/cines/kinepolis-valencia/) y [Barcelona Splau](https://empresas.kinepolis.es/cines/kinepolis-barcelona/). Las direcciones públicas de Kinépolis se contrastaron con las referencias de [Madrid](https://www.filmaffinity.com/es/theater-showtimes.php?id=274), [Valencia](https://www.filmaffinity.com/es/theater-showtimes.php?id=295) y [Barcelona](https://www.filmaffinity.com/es/theater-showtimes.php?id=235). |

**Límite de verificación.** Las tres direcciones de Cinesa remitieron a la cola de acceso de la cadena. Las tres de Kinépolis devolvieron HTTP 403 al lector automático. Para estas seis fichas se pudo verificar la identidad y contrastar el destino publicado, pero queda pendiente comprobar el contenido de la página final en el navegador. El nombre de la localidad en CarteleraCines puede ser comercial, como Madrid para Ciudad de la Imagen. El enlace no corrige ni redefine la ubicación.

## Enlaces de Canarias

El 15 de diciembre de 2026 se verificaron los selectores de [Meridiano](https://cineyelmo.com/es?cinema=meridiano-santa-cruz-tenerife), [Las Arenas](https://cineyelmo.com/es?cinema=cinepolis-las-arenas) y [Premium Alisios](https://cineyelmo.com/es?cinema=premium-alisios-las-palmas) en la nueva web de Yelmo. Comprueba el cine seleccionado, porque la web puede recordar el último que visitaste. También se incorporaron [Las Terrazas](https://terrazas.artesiete.es/Cine/1/Artesiete-terrazas) en Telde y [Multicines Tenerife](https://multicinestenerife.com/cartelera-tenerife) en La Laguna.

## Cuándo se retira un enlace

El [módulo de cadenas](../src/cines/cadenas.py) comprueba el identificador numérico, `recinto_id`, nombre, localidad, código postal y dirección. Si falta algún dato o cambia la identidad, se omite el enlace. Las tildes, la puntuación y la distancia al origen pueden variar. Los recintos con identificador propio del catálogo conservan sus fuentes independientes.

La tabla guarda los primeros 16 caracteres hexadecimales de la huella SHA-256 del código postal, una barra vertical y la dirección normalizada con `key`. La huella solo ayuda a detectar cambios. Para incorporar otra sede hay que comprobar el destino del exhibidor, revisar la identidad y actualizar la tabla y las pruebas. Las direcciones se seleccionan de una lista fija. Ninguna procede de interpolar textos enviados por el proveedor.

Para repetir las comprobaciones sin red, ejecuta desde la raíz del proyecto lo siguiente.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -p test_cadenas.py
```
