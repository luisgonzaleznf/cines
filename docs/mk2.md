# mk2 · prueba local de la fase 5

**Estado a 13 de diciembre de 2026.** El adaptador de mk2 está desactivado. No descarga la cartelera, las tarifas ni las instalaciones y no interviene en las consultas de la CLI o del servidor MCP. Los pases de estas sedes pueden proceder de CarteleraCines.es. El enlace del exhibidor apunta a la [portada de mk2](https://www.mk2cines.es/).

## Condiciones revisadas

En el pie de la portada, «Aviso Legal», apartado 3, mk2 condiciona la descarga parcial a fines no comerciales y a citar la fuente. También limita la modificación, la transformación y la distribución de los contenidos. El apartado sobre enlaces indica que deben dirigirse a la página principal. El archivo de exclusiones para robots no otorga por sí mismo permisos de reutilización. Antes de activar la integración hace falta confirmar con el operador qué suministro permite normalizar y guardar datos de sesiones, tarifas e instalaciones.

## Alcance de la prueba

La opción seleccionada en la página identifica la sede. El analizador comprueba que coincida con una de las ocho que figuran en el selector de cines.

| Sede | Municipio |
|---|---|
| Nervión Plaza | Sevilla |
| El Ingenio | Vélez-Málaga |
| Bahía de Cádiz Premium | Cádiz |
| Los Alcores | Alcalá de Guadaíra |
| Miramar | Fuengirola |
| Luz del Tajo | Toledo |
| El Tablero | Córdoba |
| Málaga Nostrum Premium | Málaga |

Se revisó la estructura de una captura local de Nervión Plaza y se probaron las ocho opciones con datos sintéticos. Esto no acredita cobertura de las ocho sedes. Los ejemplos de prueba no contienen páginas reales ni enlaces de compra.

- Los rótulos «hoy» y «mañana» necesitan la fecha local de la captura. El resto de los días se resuelve por fecha y día de la semana, incluso al cambiar de año. La programación puede tener días intermedios sin pases anunciados.
- Solo se asocia una versión a un horario que la indique. Las instalaciones generales no acreditan el formato del pase.
- Las pruebas de tarifas distinguen entrada ordinaria, miércoles no festivo y descuentos con tarjeta. Una tabla con condiciones distintas requiere revisión.

## Repetir la prueba

Desde la raíz del proyecto con sus dependencias instaladas, ejecuta el siguiente comando.

```sh
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_mk2.py
```

El módulo `cines.exhibidores.mk2` acepta únicamente HTML suministrado en memoria. Si no se aporta material mediante el argumento `html`, las tres funciones `schedule`, `price` y `facility` indican que la fuente no está disponible. Antes de dar de alta una sede deben verificarse la autorización, el formato de su fuente y los resultados de dos semanas de contraste según el [plan de cobertura](../PLAN.md#fase-5).
