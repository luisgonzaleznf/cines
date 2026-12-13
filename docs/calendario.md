# Disponibilidad con Google Calendar

CINES consulta el calendario principal cuando pides `--agenda` en la terminal o `agenda: true` en MCP. Envía a Google el intervalo de búsqueda y el identificador `primary`. La [operación FreeBusy](https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query) devuelve bloques ocupados. CINES no lee títulos, asistentes ni ubicaciones, y tampoco crea citas. Si Google no confirma la disponibilidad, la consulta falla.

Para trabajar sin conectar una cuenta, indica los bloques a mano.

```sh
cines cartelera --ciudad Madrid --fecha mañana --ocupado 18:00-20:00 --ida 30 --vuelta 30
```

## Conexión en macOS y Windows

CINES usa Python 3.12 o posterior. Si trabajas desde el código fuente, ejecuta `uv sync --locked` en el repositorio y sustituye `cines` por `uv run cines` en los ejemplos.

1. Usa un proyecto de Google Cloud dedicado a CINES y habilita [Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com). Al desconectar, [Google puede revocar permisos de otros clientes del mismo proyecto](https://developers.google.com/identity/protocols/oauth2/native-app#tokenrevoke).
2. Configura la pantalla de consentimiento y la audiencia en Google Auth Platform. Si el proyecto está en pruebas, incluye la cuenta de ensayo. El único permiso solicitado es `https://www.googleapis.com/auth/calendar.freebusy`.
3. Crea un [cliente OAuth de escritorio](https://console.cloud.google.com/auth/clients) y descarga su JSON. Consérvalo en una carpeta privada fuera del repositorio. Usa la ruta al archivo, sin pegar su contenido en la terminal ni en el agente.
4. Conecta desde una terminal del equipo donde vayas a consultar tu agenda. Sustituye la ruta del ejemplo por la del archivo descargado.

En macOS, usa una ruta como esta.

```sh
cines calendario conectar "/ruta/privada/cliente.json"
```

En PowerShell de Windows también puedes usar la carpeta de tu usuario.

```powershell
cines calendario conectar "$HOME\Privado\cliente.json"
```

El [flujo de escritorio de Google](https://developers.google.com/identity/protocols/oauth2/native-app) abre el navegador habitual. Revisa la cuenta y el permiso antes de aceptar. CINES espera la respuesta hasta tres minutos en un puerto temporal de `127.0.0.1`, valida el parámetro `state` y usa PKCE con S256. Vuelve a la terminal para comprobar el resultado.

Comprueba la conexión y consulta una cartelera en cualquiera de los dos sistemas.

```sh
cines calendario estado
cines cartelera --ciudad Madrid --fecha mañana --agenda --ida 30 --vuelta 30
```

## Dónde se guarda el acceso

La conexión es única para el usuario local, aunque cambies `CINES_HOME`. CINES guarda los datos del cliente y los tokens para renovar el acceso cuando caduque. El comando `estado` comprueba la credencial local sin contactar con Google. Una autorización revocada puede seguir apareciendo hasta que la retires.

- En macOS, el [llavero](https://developer.apple.com/documentation/security/adding-a-password-to-the-keychain) conserva la entrada «CINES · Google Calendar». El sistema puede pedir permiso de acceso.
- En Windows, CINES cifra la credencial con [DPAPI para el usuario actual](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) y escribe el bloque cifrado en `%LOCALAPPDATA%\cines-credenciales\calendar.dpapi`. Las aplicaciones que se ejecutan con tu misma cuenta pueden [descifrarlo](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptunprotectdata). Mantén privada esa carpeta y vuelve a conectar si cambias de equipo.

## Token externo en Linux, macOS y Windows

Puedes proporcionar un token de acceso vigente mediante `CINES_GOOGLE_TOKEN` desde un gestor de secretos. En Linux es la vía para usar `--agenda`. En macOS y Windows tiene prioridad sobre la cuenta conectada. CINES no renueva ese token ni elimina la variable al desconectar. Retírala del entorno del proceso si quieres volver a usar la cuenta conectada.

## Desconexión y cambio de cuenta

```sh
cines calendario desconectar
```

El comando elimina la credencial local y solicita la revocación en Google. Si la credencial está dañada o la revocación falla, revisa las [conexiones de tu cuenta](https://myaccount.google.com/connections). Para cambiar de cuenta o recuperar una autorización caducada, desconecta y vuelve a conectar.

## Comprobación antes de usar una cuenta personal

Desde el repositorio, ejecuta `uv run python -m unittest discover -s tests -p "test_google*.py"`. Las pruebas simulan Google, el navegador y el llavero. Usan credenciales ficticias y directorios temporales. En Windows, una prueba adicional cifra y descifra datos ficticios en memoria con DPAPI. Las pruebas del retorno HTTP necesitan permiso para abrir un puerto local.

El recorrido completo con Google requiere una cuenta de ensayo. Comprueba que un evento durante la vuelta descarta la sesión, que una renovación permite volver a consultar y que al desconectar deja de funcionar `--agenda` sin token externo.
