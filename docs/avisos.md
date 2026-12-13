# Avisos de pendientes en macOS

La consulta manual y la programación diaria comparten un historial. Por cada película y zona se muestra la primera sesión compatible que encuentra CINES. El primer uso incluye los títulos que ya están en cartelera.

## Elegir qué comprobar

Guarda una ciudad o coordenadas, configura el radio y [vincula tu exportación de Letterboxd](../README.md#vincular-los-pendientes-de-letterboxd). Comprueba las coincidencias con `pendientes`, que deja intacto el historial.

```sh
./bin/cines config set ciudad Sevilla
./bin/cines config set radio 6
./bin/cines letterboxd vincular "/ruta/a/mis/exportaciones"
./bin/cines pendientes
./bin/cines pendientes --estrenos
```

Con `--estrenos` el proveedor decide qué títulos cuentan como estreno. Sin esa opción también se detectan las reposiciones. Los avisos se refieren a sesiones restantes del día local de cada cine. Una nueva sesión de una película que ya conoces no genera otro aviso. La consulta manual permite elegir otra fecha con `./bin/cines alertas --fecha mañana`.

## Programación voluntaria

```sh
./bin/cines avisos previsualizar --hora 10:00 --silencio 22:00-08:00 --estrenos
./bin/cines avisos activar --hora 10:00 --silencio 22:00-08:00 --estrenos
./bin/cines avisos estado
./bin/cines avisos pausar
```

- `previsualizar` escribe el archivo de configuración en la terminal. No lo instala.
- `activar` crea el agente de usuario `~/Library/LaunchAgents/com.github.mugar123.cines.avisos.plist`. Necesitas mantener la ruta del ejecutable. El archivo registra el horario, la ruta del programa y la carpeta del perfil. Las claves, la ubicación y la lista personal se excluyen.
- La hora es la del Mac. Si el equipo está en reposo a esa hora, macOS puede iniciar la consulta al despertarse. El intervalo de silencio se comprueba al inicio y antes de notificar. Una ejecución silenciada se omite. La siguiente comprobará las sesiones disponibles entonces.
- El aviso muestra el número de películas para proteger la privacidad en pantalla. Usa `./bin/cines pendientes` para consultar nombres y horarios. macOS puede limitar las notificaciones de scripts o la lectura de carpetas protegidas. Si el sistema acepta el aviso y después lo oculta, el título ya consta en el historial.
- `pausar` descarga la tarea y retira su archivo sin borrar el historial. Para cambiar el horario, pausa antes de activar la nueva programación. Pausa también antes de mover el ejecutable o desvincular la lista.

Para empezar de cero, ejecuta `./bin/cines avisos borrar-historial`. Esta acción olvida todos los avisos reales del perfil. Los originales de Letterboxd y las preferencias se conservan.

## Alcance de las pruebas

La integración usa [agentes de usuario de macOS](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html) y [notificaciones locales](https://developer.apple.com/library/archive/documentation/LanguagesUtilities/Conceptual/MacAutomationScriptingGuide/DisplayNotifications.html). Las pruebas usan directorios temporales y sustitutos de launchd y del sistema de notificaciones. Comprueban silencio, reintentos, concurrencia, integridad del archivo, activación y pausa. Falta validar la entrega real en un Mac con las notificaciones permitidas.
