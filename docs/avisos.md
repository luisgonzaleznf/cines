# Avisos de pendientes en macOS y Windows

La consulta manual y la programación diaria comparten un historial. Por cada película y zona se muestra la primera sesión compatible que encuentra CINES. El primer uso incluye los títulos que ya están en cartelera.

## Elegir qué comprobar

Guarda una ciudad o coordenadas, configura el radio y [vincula tu exportación de Letterboxd](../README.md#vincular-los-pendientes-de-letterboxd). Comprueba las coincidencias con `pendientes`, que deja intacto el historial.

```sh
cines config set ciudad Sevilla
cines config set radio 6
cines letterboxd vincular "/ruta/a/mis/exportaciones"
cines pendientes
cines pendientes --estrenos
```

Con `--estrenos` el proveedor decide qué títulos cuentan como estreno. Sin esa opción también se detectan las reposiciones. Los avisos se refieren a sesiones restantes del día local de cada cine. Una nueva sesión de una película que ya conoces no genera otro aviso. La consulta manual permite elegir otra fecha con `cines alertas --fecha mañana`.

## Programación voluntaria

```sh
cines avisos previsualizar --hora 10:00 --silencio 22:00-08:00 --estrenos
cines avisos activar --hora 10:00 --silencio 22:00-08:00 --estrenos
cines avisos estado
cines avisos pausar
```

La programación empieza desactivada. `previsualizar` muestra el plan en la terminal sin instalarlo. El comando `activar` confirma la instalación desde el ejecutable de CINES. En MCP, `create_alert` solo instala con `confirmar=true` fuera del modo demo. En Linux puedes consultar una vez con `cines alertas`.

La hora es la local del equipo. El intervalo de silencio se comprueba al inicio y antes de notificar. Una ejecución silenciada se omite. La siguiente comprobará las sesiones disponibles entonces.

La notificación muestra el número de películas. Usa `cines pendientes` para consultar nombres y horarios. Si el sistema acepta el aviso y después lo oculta, los títulos ya constan en el historial.

`pausar` retira la programación y conserva el historial. Pausa antes de cambiar el horario, mover o desinstalar el ejecutable o desvincular la lista. Para empezar de cero, ejecuta `cines avisos borrar-historial`. Esta acción olvida todos los avisos reales del perfil. Los originales de Letterboxd y las preferencias se conservan.

### macOS

CINES crea el [agente de usuario](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html) `~/Library/LaunchAgents/com.github.mugar123.cines.avisos.plist`. Si el Mac está en reposo a la hora del aviso, macOS puede iniciar la consulta al despertarse. El sistema puede limitar las [notificaciones de scripts](https://developer.apple.com/library/archive/documentation/LanguagesUtilities/Conceptual/MacAutomationScriptingGuide/DisplayNotifications.html) o la lectura de carpetas protegidas.

### Windows

CINES usa Windows PowerShell y el [Programador de tareas](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskfolder-registertaskdefinition). La tarea se llama `com.github.mugar123.cines.avisos-` seguida del identificador de seguridad de la cuenta. Cada usuario puede tener una programación. La tarea usa la sesión interactiva de esa cuenta, sin guardar una contraseña ni pedir elevación. Requiere que hayas iniciado sesión. Si el equipo estaba suspendido, Windows puede ejecutar la consulta más tarde.

El registro incluye las rutas del ejecutable y del perfil, el horario y la opción de estrenos. Las rutas están codificadas y se pueden recuperar. La tarea no guarda claves, ubicación ni títulos. `estado` distingue entre una tarea activa, una deshabilitada en Windows y la ausencia de programación. CINES rechaza sobrescribir una tarea existente y comprueba su marca y su cuenta antes de retirarla.

Si falla el alta, comprueba `cines avisos estado` y los permisos del Programador de tareas. Si aparece programada y falta el aviso, comprueba las preferencias de [notificaciones del área de Windows](https://learn.microsoft.com/en-us/dotnet/api/system.windows.forms.notifyicon.showballoontip) y el modo No molestar. La cuenta debe seguir teniendo acceso al perfil y la exportación.

## Alcance de las pruebas

Las pruebas usan directorios temporales y dobles de launchd, PowerShell y las notificaciones. Comprueban silencio, reintentos, concurrencia, integridad, activación y pausa sin instalar tareas reales. Queda por validar la entrega en equipos macOS y Windows con las notificaciones permitidas.
