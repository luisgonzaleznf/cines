# Llegar al cine y volver a tiempo

La CLI y el [servidor MCP](mcp.md) usan [Compute Routes de Google Maps](https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes) cuando pides una ruta. Puedes probar primero el cálculo de horarios sin cuenta y sin red.

```sh
cines search Madrid "La última órbita" -d tomorrow --demo --vose --after 19:00 --outbound 15 --return 20 --arrive-early 10 --arrive-by 23:30 --text
```

En esta demostración la película empieza a las 20:30. Hay que salir a las **20:05** para estar en el cine a las **20:20**. Con 108 minutos de película y 15 de anuncios, el final previsto son las **22:33**. La vuelta termina a las **22:53**. Un límite de las 22:52 descartaría el plan.

## Configurar una clave

- Para pruebas, Google ofrece una [Maps Demo Key](https://developers.google.com/maps/demo-key) a cuentas personales elegibles. Admite Compute Routes con cuota diaria y sin configurar facturación. Usa la clave con la cartelera real. La opción `--demo` de CINES bloquea todas las consultas a Google.
- Para uso habitual, [activa Routes API](https://developers.google.com/maps/documentation/routes/get-api-key) en un proyecto con facturación. Restringe la clave a esa API y a los orígenes permitidos para tu aplicación. Revisa las [cuotas y costes](https://developers.google.com/maps/documentation/routes/usage-and-billing).
- Guarda la clave como `CINES_MAPS_KEY` en el entorno que ejecuta CINES. No la incluyas en la pregunta al agente, en los argumentos del comando ni en un fichero del repositorio. La autorización de [Google Calendar](calendario.md) es independiente.

En Bash o Zsh puedes introducir la clave con la escritura oculta. La primera orden espera a que pegues la clave y pulses Intro. Ejecuta las órdenes una a una y elimina la variable al terminar.

```sh
read -r -s CINES_MAPS_KEY
export CINES_MAPS_KEY
cines search --coords 40.4168,-3.7038 -d tomorrow --after 19:00 --mode transit --arrive-early 10 --arrive-by 23:30 --text
unset CINES_MAPS_KEY
```

En PowerShell 7.1 o posterior puedes usar `$env:CINES_MAPS_KEY = Read-Host -MaskInput` y eliminarla después con `Remove-Item Env:CINES_MAPS_KEY`. Para el MCP asegúrate de que el cliente pasa la variable al proceso `cines mcp` y reinicia el servidor cuando cambie.

En [Codex Cloud](https://learn.chatgpt.com/docs/environments/cloud-environments#configure-environment-variables-and-network-secrets), si el entorno permite secretos de red, configura un secreto HTTP llamado `CINES_MAPS_KEY` solo para `routes.googleapis.com`. El cálculo usa POST por HTTPS en el puerto 443. La conexión de rutas admite un proxy HTTP CONNECT sin credenciales a través de `HTTPS_PROXY` y respeta `NO_PROXY`. Si dependes de la sustitución del secreto, mantén el dominio de Google dentro del proxy.

## Pedírselo al agente

> Busca una sesión para mañana a partir de las 19:00. Salgo de la Puerta del Sol de Madrid, en 40.4168,-3.7038. Usa Google Maps para ir y volver en transporte público. Quiero llegar diez minutos antes del pase y volver al punto de partida como tarde a las 23:30. Dime a qué hora tengo que salir, cuándo acaba la película y cuánto tiempo me sobra. Avísame si la cobertura es parcial.

El agente puede llamar a `plan_movie` con estos argumentos.

```json
{
  "coords": "40.4168,-3.7038",
  "fecha": "mañana",
  "desde": "19:00",
  "modo": "transporte",
  "antelacion": 10,
  "antes_de": "23:30",
  "criterio": "regreso"
}
```

| CLI | MCP | Cálculo |
| --- | --- | --- |
| `--mode walk` | `"modo":"pie"` | Duración estimada a pie. Las rutas peatonales pueden omitir caminos o aceras. |
| `--mode drive` | `"modo":"coche"` | Duración estimada en coche. Reserva tiempo para tráfico y aparcamiento. |
| `--mode transit` | `"modo":"transporte"` | Busca llegar a la hora objetivo y salir tras la película. Incluye caminatas y esperas. |
| `--arrive-early 10` | `"antelacion":10` | Se adelanta la llegada objetivo diez minutos. Admite entre 0 y 180. Si vale cero se omite `llegar_antes_de`. |
| `--buffer 15` | `"margen":15` | Se añaden 15 minutos al tiempo de proyección para anuncios y tráileres. |
| `--arrive-by 23:30` | `"antes_de":"23:30"` | El regreso estimado debe ser a esa hora o antes. Para el día siguiente, usa `YYYY-MM-DDTHH:MM`. |

Se descartan las sesiones para las que tendrías que haber salido ya, las que carecen de duración o de ruta compatible y las que se solapan con tus franjas ocupadas. El trayecto de vuelta termina en el mismo origen. Si el siguiente plan es en otro lugar, necesitas calcular ese desplazamiento por separado.

## Alcance y privacidad

- Elige coordenadas de partida o un punto público cercano. Una ciudad por sí sola no determina tu posición. El agente y la fuente de cines reciben las coordenadas de búsqueda. Google Routes recibe el origen y la dirección del cine. En transporte público recibe además las horas objetivo. El cálculo no envía la lista de pendientes ni los eventos del calendario a Routes.
- Se consideran como máximo las cinco primeras sesiones candidatas después de filtrar. Se consulta cada sentido por separado, hasta diez peticiones por búsqueda. Acota por película, cine o franja horaria antes de pedir rutas. `--limit` se aplica al resultado.
- Los horarios son estimaciones. Si no hay ruta compatible, revisa los avisos. Si falla Google o falta la clave, la consulta devuelve un error. Puedes indicar `--outbound` y `--return` en minutos en lugar de `--mode`.
