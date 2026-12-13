# Desarrollar y comprobar CINES

La aplicación 0.5.0 está en `src/cines/`. Usa Python 3.12 o posterior, `uv_build` y el [SDK oficial MCP de Python](https://github.com/modelcontextprotocol/python-sdk). El punto de entrada es `cines.cli:main`. La instalación usa la misma distribución en los tres sistemas. En macOS uv selecciona PyObjC para el llavero y en Windows se usa DPAPI mediante el sistema operativo.

## Entorno de trabajo

Ejecuta desde la raíz del proyecto.

```sh
uv sync
uv run cines --version
uv run ruff check src tests scripts
uv run ruff format --check src tests scripts
uv run python -m unittest discover -s tests
uv run python scripts/test_mcp.py
uv build --wheel
```

La rueda universal incluye la definición de las herramientas, los conectores, el catálogo y el índice de municipios. Para probarla, usa `uv tool install` con la ruta al archivo `.whl` en un directorio de herramientas temporal. Las dependencias se resuelven al instalar. No se distribuye un ejecutable autónomo que incluya el intérprete.

En macOS o Linux, `make check-python` ejecuta la batería de Python y el cliente de prueba de las 11 herramientas. En Windows, el [ensayo desde PowerShell](../scripts/probar_windows.ps1) instala desde un espejo local del commit de Git en un directorio temporal con espacios, prueba un perfil con tilde, comprueba el intérprete, el MCP, una actualización y la desinstalación. La CI tiene trabajos para Ubuntu, macOS y Windows x64 y ARM64.

Las pruebas usan perfiles y respuestas simulados. Las de retorno OAuth abren un puerto local. La prueba nativa de DPAPI cifra y descifra texto ficticio en memoria. El acceso a Google, las notificaciones reales y el alta de tareas en la cuenta de una persona quedan fuera del ensayo. Los dos casos de cartelera pública se activan por separado con `CINES_LIVE=1` y `CINES_AUDIT=1`. Las [auditorías de cobertura](altas.md) separan los recuentos públicos de los ejemplos sintéticos.

## Compatibilidad y reversión

La referencia de [Go 0.4.0](https://github.com/mugar123/cines/tree/657c80479fdc04a0308bbfdc1eb20f46896c6fb8) sigue disponible para reproducir los ensayos y generar los paquetes históricos. `make reference` extrae esa revisión del historial de Git en `dist/reference-<commit>`. Los archivos Go y el instalador anterior se conservan únicamente en la revisión histórica. Los destinos `make package-macos` y `make package-linux` siguen generando la versión histórica.

Para ejecutar también las pruebas de referencia en macOS o Linux necesitas GNU Make y Go 1.26 o posterior.

```sh
make reference
(cd dist/reference-* && go mod download)
make check-reference
make parity
```

El [comparador](../scripts/parity.py) contrasta 29 casos CLI y 31 llamadas MCP sobre perfiles aislados. Revisa códigos y mensajes, salidas, esquemas, anotaciones y entrega de alertas en ambos sentidos. Los nuevos campos opcionales, las descripciones de herramientas ampliadas y los identificadores de versión pueden cambiar. El ensayo conserva todos los límites y campos obligatorios previos.

Si necesitas volver a la versión anterior en macOS o Linux, pausa la programación de avisos si existe, detén los clientes MCP y conserva una copia privada del perfil. Esta orden instala la referencia fijada, que requiere Go o su descarga durante la compilación.

```sh
uv tool install --force git+https://github.com/mugar123/cines@657c80479fdc04a0308bbfdc1eb20f46896c6fb8
```

Para volver al canal actual usa `uv tool install --force git+https://github.com/mugar123/cines`. Comprueba el historial y la configuración antes de reactivar los avisos. La referencia en Go carece de soporte para Windows.
