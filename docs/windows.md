# CINES en Windows

## Instalar y probar

Usa PowerShell con [uv](https://docs.astral.sh/uv/getting-started/installation/) y Git para Windows. Comprueba con `git --version` y `uv --version` que ambos están en el PATH. El repositorio es público y la instalación funciona sin credenciales de GitHub.

```powershell
uv tool install git+https://github.com/mugar123/cines
cines --version
cines search Madrid "La última órbita" --demo --format IMAX --ida 15 --vuelta 20 --text
```

El resultado de la demostración incluye el pase de las 20:30, fin a las 22:33 y vuelta a las 22:53. Para consultas reales hace falta conexión. Si no encuentras `cines.exe`, ejecuta `uv tool update-shell` y abre una terminal nueva. Usa `Get-Command cines.exe` para ver la ruta.

En Windows x64 y ARM64 se usa la misma orden de instalación. uv gestiona el intérprete y el lanzador `cines.exe`. Se ejecuta escribiendo `cines` en la terminal, igual que en macOS y Linux. Según la versión de uv, en un equipo ARM64 puede utilizarse Python x64 emulado. También se prueba el intérprete ARM64 nativo.

## Consultar el cine y enlazar un agente

```powershell
cines cinemas "Béjar" --radius 10
cines cinema "Béjar" --cinema Multicines --text
cines search "Bejar" -d tomorrow --text
cines prices "Béjar" -d tomorrow --text
```

Para explorar el JSON desde PowerShell, usa `$r = cines cinemas Bejar | ConvertFrom-Json` y `$r.cines`. Al convertir fechas ISO, PowerShell puede usar la zona del equipo. La salida original contiene el desfase horario del cine. Si Windows PowerShell clásico muestra mal las tildes al encadenar programas, utiliza PowerShell 7 o establece `[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)` en esa sesión.

Para conectar tu agente, la opción por defecto es [Cloudflare](remoto.md). Funciona sin instalar la CLI. Elige el bloque de tu cliente. Si ya habías añadido `cines`, revisa la [configuración existente](mcp.md#cambiar-una-conexión-existente) antes de cambiarla.

```powershell
codex mcp add cines --url https://cines-mcp.papertok-mugar123.workers.dev/mcp
codex mcp get cines
```

```powershell
claude mcp add --transport http --scope user cines https://cines-mcp.papertok-mugar123.workers.dev/mcp
claude mcp get cines
```

Para las [11 herramientas locales](mcp.md#servidor-local-opcional), instala CINES, guarda la ruta y elige una de las dos últimas órdenes.

```powershell
$exe = (Get-Command cines.exe).Source
codex mcp add cines-local -- "$exe" mcp
claude mcp add --transport stdio --scope user cines-local -- "$exe" mcp
```

Abre una sesión nueva. El servidor local comparte el perfil de la terminal. Puedes probarlo sin servicios externos añadiendo `--demo` después de `mcp` en el registro local.

## Perfil y servicios opcionales

- La configuración, el historial y los datos públicos se guardan bajo `%LOCALAPPDATA%\cines`. Para elegir otro perfil, define `$env:CINES_HOME` antes de ejecutar CINES. El directorio hereda los permisos del perfil de Windows. Evita carpetas públicas o compartidas.
- [Google Calendar](calendario.md) protege la credencial con DPAPI para el usuario de Windows en una carpeta independiente. También puedes usar intervalos manuales de agenda y tiempos de desplazamiento.
- [Los avisos diarios](avisos.md) requieren una lista local vinculada, ubicación guardada y una sesión iniciada. El Programador de tareas ejecuta CINES con permisos de usuario. Las notificaciones dependen de la configuración de Windows. La instalación normal de la herramienta no crea tareas.
- Para vincular una exportación, usa por ejemplo `cines letterboxd vincular "$HOME\Downloads\Letterboxd"`. CINES acepta CSV, ZIP o un directorio con las exportaciones.
- `open` utiliza el navegador predeterminado para una única sesión con un enlace de entrada validado. Para consultar sin abrirlo usa `--no-browser`.

## Actualizar o desinstalar

Cierra los clientes que mantengan `cines.exe` en ejecución para que Windows pueda sustituirlo. Usa `uv tool upgrade cines` y vuelve a abrir el cliente. Si ya tenías una alerta, comprueba `cines avisos estado`. Antes de desinstalar, pausa los avisos que hayas activado y desconecta Calendar si quieres revocar el acceso. `uv tool uninstall cines` conserva tu perfil.

La [prueba de instalación](../scripts/probar_windows.ps1) utiliza datos sintéticos en directorios temporales. Las pruebas del Programador de tareas simulan las llamadas de registro, pausa y notificación. La entrega de un aviso de escritorio y el consentimiento de Google se deben verificar en una sesión interactiva de prueba.
