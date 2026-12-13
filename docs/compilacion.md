# Compilar y comprobar CINES

Esta guía describe la versión 0.4.0 en Go. La [migración a Python](../PLAN.md#fase-0) está planificada y se mantendrá el comando de instalación con `uv`.

Ejecuta los comandos desde la raíz de CINES. Necesitas GNU Make y Go (el módulo declara Go 1.26.0 y la CI usa Go 1.27.5). Para empaquetar hace falta Python 3 con su biblioteca estándar. En macOS usa una terminal nativa de Apple Silicon con las herramientas de línea de comandos de Xcode.

## Probar la instalación con uv

```sh
uv tool install .
cines --version
cines search Madrid "La última órbita" -d tomorrow --demo --text
```

El [instalador PEP 517](../packaging/cines_build.py) compila el ejecutable nativo y lo empaqueta en una rueda de la plataforma. Los archivos de Python intervienen solo en la instalación. Si Go no está disponible o es anterior a 1.26, se usa una copia temporal de Go 1.27.5 para macOS o Linux en arm64 o amd64. Los hashes proceden de [la lista de descargas de Go](https://go.dev/dl/?mode=json). El instalador comprueba el SHA-256 antes de extraer el archivo y respeta las versiones de `go.mod` y `go.sum`. Para trabajar sin instalar globalmente, ejecuta `uv run cines --help` en la raíz.

## Comprobar el proyecto

```sh
go mod download
GOTOOLCHAIN=local GOPROXY=off make check
```

La primera orden descarga las dependencias. La segunda revisa el formato sin modificar archivos, ejecuta `go vet` y los tests, compila `dist/native/cines`, prueba la consulta de demostración en un perfil temporal vacío y verifica los módulos. La prueba busca «La última órbita» y la vuelta a las 22:53. Las pruebas de OAuth pueden usar la interfaz local de red.

En GitHub Actions, los cambios enviados a `main` y las solicitudes de incorporación ejecutan estas comprobaciones en Ubuntu. Tras descargar los módulos, el flujo dirige las solicitudes HTTP y HTTPS externas que respetan el proxy a un puerto local sin servicio. Las pruebas usan datos ficticios y dobles de prueba. El flujo solo requiere lectura del repositorio, sin secretos de Google, publicación de paquetes ni instalación de servicios.

## Generar paquetes locales

| Destino | Solo binario | Binario y paquete |
| --- | --- | --- |
| macOS arm64, desde ese Mac | `make macos` | `make package-macos` |
| Linux x86-64, desde Linux o macOS | `make linux` | `make package-linux` |

El destino de macOS activa CGO. El de Linux usa `CGO_ENABLED=0` y `GOAMD64=v1`. Los ejecutables quedan en `dist/darwin-arm64/cines` y `dist/linux-amd64/cines`. Cada archivo `dist/cines-<sistema>-<arquitectura>.tar.gz` incluye únicamente el ejecutable `cines` con permisos 0755. La compilación cruzada requiere probar el binario en el sistema de destino antes de distribuirlo.

Para comparar dos compilaciones desde el mismo código en un Mac, por ejemplo, ejecuta lo siguiente.

```sh
make package-macos DIST=dist/a
make package-macos DIST=dist/b
cmp dist/a/cines-darwin-arm64.tar.gz dist/b/cines-darwin-arm64.tar.gz
tar -tvzf dist/a/cines-darwin-arm64.tar.gz
```

`cmp` termina con código cero y sin salida si coinciden. El proceso omite las rutas de compilación y los datos de Git y fija los metadatos de tar y gzip. Para repetirlo, conserva las mismas versiones de Go, Python, zlib y, en macOS, el compilador y SDK. La firma de distribución y la notarización quedan fuera de estas órdenes.
