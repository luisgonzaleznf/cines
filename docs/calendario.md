# Disponibilidad con Google Calendar

CINES consulta el calendario principal cuando pides `--agenda` en la terminal o `agenda: true` en MCP. Envía a Google el intervalo de búsqueda y el identificador `primary`. La [operación FreeBusy](https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query) devuelve bloques ocupados. CINES no lee títulos, asistentes ni ubicaciones, y tampoco crea citas. Si Google no confirma la disponibilidad, la consulta falla.

Para trabajar sin conectar una cuenta, indica los bloques a mano.

```sh
cines cartelera --ciudad Madrid --fecha mañana --ocupado 18:00-20:00 --ida 30 --vuelta 30
```

## Conexión en macOS

Hace falta una compilación con CGO. Si compilas desde el código fuente, ejecuta `CGO_ENABLED=1 go build -trimpath -o bin/cines ./cmd/cines` y sustituye `cines` por `./bin/cines` en los ejemplos.

1. Usa un proyecto de Google Cloud dedicado a CINES y habilita [Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com). Al desconectar, [Google puede revocar permisos de otros clientes del mismo proyecto](https://developers.google.com/identity/protocols/oauth2/native-app#tokenrevoke).
2. Configura la pantalla de consentimiento y la audiencia en Google Auth Platform. Si el proyecto está en pruebas, incluye la cuenta de ensayo. El único permiso solicitado es `https://www.googleapis.com/auth/calendar.freebusy`.
3. Crea un [cliente OAuth de escritorio](https://console.cloud.google.com/auth/clients) y descarga su JSON. Consérvalo en una carpeta privada fuera del repositorio. Usa la ruta al archivo, sin pegar su contenido en la terminal ni en el agente.
4. Conecta desde una terminal de ese Mac. Sustituye la ruta de ejemplo por la del archivo descargado.

```sh
cines calendario conectar "/ruta/privada/cliente.json"
cines calendario estado
cines cartelera --ciudad Madrid --fecha mañana --agenda --ida 30 --vuelta 30
```

El [flujo de escritorio de Google](https://developers.google.com/identity/protocols/oauth2/native-app) abre el navegador habitual. Revisa la cuenta y el permiso antes de aceptar. CINES espera la respuesta hasta tres minutos en un puerto temporal de `127.0.0.1`, valida el parámetro `state` y usa PKCE con S256. Vuelve a la terminal para comprobar el resultado.

CINES guarda los datos del cliente y los tokens en el [llavero de macOS](https://developer.apple.com/documentation/security/adding-a-password-to-the-keychain), bajo «CINES · Google Calendar». El sistema puede pedir permiso de acceso. La conexión es única para el usuario local, aunque cambies `CINES_HOME`. Las consultas reutilizan el acceso y lo renuevan al caducar. El comando `estado` comprueba la credencial local sin contactar con Google. Una autorización revocada puede seguir apareciendo hasta que la retires.

## Desconexión y cambio de cuenta

```sh
cines calendario desconectar
```

El comando elimina la credencial local y solicita la revocación en Google. Si la revocación falla, revisa las [conexiones de tu cuenta](https://myaccount.google.com/connections). Para cambiar de cuenta o recuperar una autorización caducada, desconecta y vuelve a conectar.

En otras plataformas y en compilaciones sin CGO, puedes proporcionar un token de acceso vigente mediante `CINES_GOOGLE_TOKEN` desde un gestor de secretos. Esa variable tiene prioridad sobre el llavero. CINES no la renueva ni la elimina al desconectar. Retírala del entorno del proceso si quieres volver al llavero.

## Comprobación antes de usar una cuenta personal

Las pruebas de `go test ./internal/google` simulan Google, el navegador y el llavero. Las pruebas del retorno HTTP necesitan permiso para abrir un puerto local. Queda por verificar el recorrido real en macOS con una cuenta de ensayo. Comprueba que un evento durante la vuelta descarta la sesión, que una renovación permite volver a consultar y que al desconectar deja de funcionar `--agenda` sin token externo.
