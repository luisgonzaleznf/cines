"""OAuth de escritorio, exclusivamente para la disponibilidad de Calendar."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
from datetime import UTC, datetime, timedelta
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import getproxies_environment, proxy_bypass_environment

from .plazo import remaining
from .salas import read_limited

SCOPE = "https://www.googleapis.com/auth/calendar.freebusy"
_HOST = "oauth2.googleapis.com"
_LIMIT = 65536
_LOCK = threading.Lock()
_HELP = "https://myaccount.google.com/connections"


class Keychain:
    """Mismo elemento del llavero predeterminado que la versión Go."""

    def __init__(self):
        import Security as sec

        self.sec = sec
        self.item = {
            sec.kSecClass: sec.kSecClassGenericPassword,
            sec.kSecAttrService: "cines.local.cines.google-calendar",
            sec.kSecAttrAccount: "primary",
        }

    @staticmethod
    def _check(status):
        if status:
            raise RuntimeError(f"no se pudo acceder al llavero de macOS (código {status})")

    def read(self) -> bytes | None:
        sec = self.sec
        status, data = sec.SecItemCopyMatching(
            {
                **self.item,
                sec.kSecReturnData: True,
                sec.kSecMatchLimit: sec.kSecMatchLimitOne,
            },
            None,
        )
        if status == sec.errSecItemNotFound:
            return None
        self._check(status)
        if not data or len(data) > _LIMIT:
            self._check(sec.errSecDecode)
        return bytes(data)

    def write(self, data: bytes, create: bool) -> None:
        from Foundation import NSData

        sec = self.sec
        values = {sec.kSecValueData: NSData.dataWithBytes_length_(data, len(data))}
        if create:
            item = {**self.item, **values, sec.kSecAttrLabel: "CINES · Google Calendar"}
            status, _ = sec.SecItemAdd(item, None)
        else:
            # Una renovación tardía nunca debe recrear una cuenta desconectada.
            status = sec.SecItemUpdate(self.item, values)
        self._check(status)

    def remove(self) -> None:
        status = self.sec.SecItemDelete(self.item)
        if status != self.sec.errSecItemNotFound:
            self._check(status)


def system_store():
    if sys.platform == "win32":
        from .credencial_windows import WindowsStore

        return WindowsStore()
    return Keychain() if sys.platform == "darwin" else None


def _connection(host: str, timeout: float, use_proxy: bool) -> HTTPSConnection:
    # Los agentes en la nube pueden necesitar el proxy del entorno para
    # inyectar una clave restringida al destino. OAuth conserva su ruta directa.
    proxies = getproxies_environment() if use_proxy else {}
    if "https" not in proxies or proxy_bypass_environment(host, proxies):
        return HTTPSConnection(host, timeout=timeout)
    try:
        proxy = urlsplit(proxies["https"])
        if (
            proxy.scheme != "http"
            or not proxy.hostname
            or proxy.port == 0
            or proxy.username is not None
            or proxy.path not in ("", "/")
            or proxy.query
            or proxy.fragment
        ):
            raise ValueError
        connection = HTTPSConnection(proxy.hostname, proxy.port or 80, timeout=timeout)
        connection.set_tunnel(host, 443)
        return connection
    except (ValueError, HTTPException):
        raise RuntimeError("HTTPS_PROXY debe indicar un proxy HTTP CONNECT sin credenciales") from None


def post(host: str, path: str, data: bytes, headers: dict, *, use_proxy=False) -> tuple[int, bytes]:
    """Una única petición HTTPS. Nunca reenviar credenciales a una redirección."""
    timeout = remaining(10)
    deadline = monotonic() + timeout
    connection = _connection(host, timeout, use_proxy)
    try:
        remaining()
        connection.request("POST", path, data, headers)
        with connection.getresponse() as response:
            return response.status, read_limited(response, 2 << 20, deadline)
    except (OSError, HTTPException, ValueError):
        remaining()
        raise RuntimeError(f"no se pudo acceder a {host}") from None
    finally:
        connection.close()


def _client(obj: dict) -> dict:
    client = {k: obj[k] for k in ("client_id", "client_secret")}
    if not all(isinstance(s, str) and s for s in client.values()):
        raise ValueError
    return client


def _read_client(path: str) -> dict:
    try:
        with open(path, "rb") as file:
            data = file.read(_LIMIT + 1)
        if len(data) > _LIMIT:
            raise ValueError
        return _client(json.loads(data)["installed"])
    except OSError:
        raise ValueError("no se pudo abrir el JSON de OAuth de escritorio") from None
    except (KeyError, ValueError, TypeError, RecursionError):
        raise ValueError(
            "se necesita el JSON de un cliente OAuth de Google de tipo aplicación de escritorio"
        ) from None


def _account(store) -> dict | None:
    data = store.read() if store else None
    if data is None:
        return None
    try:
        if len(data) > _LIMIT:
            raise ValueError
        obj = json.loads(data)
        token = obj["Token"]
        if not isinstance(token["refresh_token"], str) or not token["refresh_token"]:
            raise ValueError
        if not isinstance(token.get("access_token", ""), str):
            raise ValueError
        if "expiry" in token and datetime.fromisoformat(token["expiry"]).tzinfo is None:
            raise ValueError
        return {"Client": _client(obj["Client"]), "Token": token}
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ValueError("credencial de calendario dañada. Desconecta y vuelve a conectar") from None


def linked() -> bool:
    return _account(system_store()) is not None


def _form(path: str, params: dict) -> tuple[int, bytes]:
    return post(
        _HOST, path, urlencode(params).encode(), {"Content-Type": "application/x-www-form-urlencoded"}
    )


def _token(form: dict) -> dict:
    try:
        status, raw = _form("/token", form)
        obj = json.loads(raw) if len(raw) <= 2 << 20 else None
    except (ValueError, RuntimeError):
        obj = None
    # Los cuerpos de error pueden contener secretos del cliente.
    if isinstance(obj, dict):
        if status == 200 and not obj.get("error"):
            return obj
        if form["grant_type"] == "refresh_token" and obj.get("error") == "invalid_grant":
            raise RuntimeError(
                "Google rechazó la renovación. Desconecta y vuelve a conectar el calendario"
            )
    if form["grant_type"] == "refresh_token":
        raise RuntimeError("no se pudo renovar el acceso a Google Calendar. Vuelve a intentarlo")
    raise RuntimeError(
        "Google no completó la autorización. Comprueba el cliente de escritorio y vuelve a intentarlo"
    )


def _save(store, client: dict, response: dict, old_refresh: str = "") -> str:
    if response.get("scope") not in (None, SCOPE):
        raise ValueError("Google no confirmó el permiso exclusivo de disponibilidad")
    access = response.get("access_token")
    refresh = response.get("refresh_token") or old_refresh
    kind = response.get("token_type") or "Bearer"
    try:
        seconds = int(response.get("expires_in", 0))
        if not (
            isinstance(access, str)
            and access
            and isinstance(refresh, str)
            and refresh
            and isinstance(kind, str)
            and kind.lower() == "bearer"
            and seconds > 10
        ):
            raise ValueError
        expiry = datetime.now(UTC) + timedelta(seconds=seconds)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            "Google no entregó una credencial renovable válida. Repite la autorización"
        ) from None
    token = {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "Bearer",
        "expiry": expiry.isoformat().replace("+00:00", "Z"),
        "expires_in": seconds,
    }
    data = json.dumps({"Client": client, "Token": token}).encode()
    if len(data) > _LIMIT:
        raise ValueError("credencial de calendario no válida")
    store.write(data, not old_refresh)
    return access


def access_token() -> str:
    with _LOCK:
        store = system_store()
        obj = _account(store)
        if obj is None:
            raise RuntimeError(
                "conecta Google con cines calendario conectar RUTA_JSON, define CINES_GOOGLE_TOKEN o usa --ocupado"
            )
        token, client = obj["Token"], obj["Client"]
        if (
            token.get("access_token")
            and token.get("expiry")
            and datetime.fromisoformat(token["expiry"]) > datetime.now(UTC) + timedelta(seconds=10)
        ):
            return token["access_token"]
        refresh = token["refresh_token"]
        reply = _token({**client, "grant_type": "refresh_token", "refresh_token": refresh})
        return _save(store, client, reply, refresh)


def disconnect() -> None:
    with _LOCK:
        store = system_store()
        try:
            data = store.read() if store else None
        except ValueError:
            # Una credencial ilegible se puede eliminar localmente a petición del usuario.
            data = b""
        if data is None:
            return
        store.remove()
        try:
            if len(data) > _LIMIT:
                raise ValueError
            refresh = json.loads(data)["Token"]["refresh_token"]
            if isinstance(refresh, str) and refresh and _form("/revoke", {"token": refresh})[0] == 200:
                return
        except (RuntimeError, ValueError, KeyError, TypeError):
            pass
        raise RuntimeError(
            f"credencial local borrada. No se pudo confirmar la revocación en Google. Revisa {_HELP}"
        )


def _open_browser(address: str) -> bool:
    if sys.platform == "win32":
        try:
            os.startfile(address)
        except (OSError, NotImplementedError):
            return False
        return True

    from AppKit import NSWorkspace
    from Foundation import NSURL

    return NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(address))


class _Callback(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        # Ni siquiera los errores deben registrar el código del navegador.
        pass

    def _reply(self, status: int, message: str):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.end_headers()
        self.wfile.write(message.encode())

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.command != "GET" or len(self.raw_requestline) + len(self.headers.as_bytes()) > 8192:
            self._reply(400, "Solicitud no válida")
            return False
        return True

    def do_GET(self):
        target = urlsplit(self.path)
        query = parse_qs(target.query, keep_blank_values=True)
        states = query.get("state", [])
        server = self.server
        if (
            self.headers.get_all("Host") != [server.host]
            or target.path != "/"
            or target.netloc
            or target.scheme
            or len(states) != 1
            or not hmac.compare_digest(states[0].encode(), server.state.encode())
        ):
            self._reply(400, "Solicitud no válida")
            return
        codes = query.get("code", [])
        with server.lock:
            if server.done.is_set():
                self._reply(409, "Solicitud ya atendida")
                return
            server.code = codes[0] if len(codes) == 1 and "error" not in query else ""
            self._reply(
                200, "CINES ha recibido la respuesta. Cierra esta pestaña y vuelve a la terminal."
            )
            server.done.set()


class _Server(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request, client_address):
        # Un callback interrumpido no debe emitir trazas con datos privados.
        pass


def _authorize(client_id: str, verifier: str, timeout: int = 180) -> tuple[str, str]:
    try:
        server = _Server(("127.0.0.1", 0), _Callback)
    except OSError:
        raise RuntimeError("no se pudo abrir el puerto local de autorización") from None
    with server:
        server.host = f"127.0.0.1:{server.server_port}"
        server.state = secrets.token_urlsafe(32)
        server.done = threading.Event()
        server.lock = threading.Lock()
        redirect = f"http://{server.host}/"
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        )
        params = {
            "client_id": client_id,
            "scope": SCOPE,
            "redirect_uri": redirect,
            "response_type": "code",
            "access_type": "offline",
            "prompt": "consent",
            "state": server.state,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
        }
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            if not _open_browser("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)):
                raise RuntimeError("no se pudo abrir el navegador predeterminado")
            if not server.done.wait(timeout):
                raise RuntimeError("autorización cancelada o caducada")
            if not server.code:
                raise RuntimeError("no se autorizó el acceso a Google Calendar")
            return server.code, redirect
        finally:
            server.shutdown()
            thread.join()


def connect(path: str) -> None:
    store = system_store()
    if store is None:
        raise RuntimeError(
            "la conexión de escritorio requiere macOS o Windows. Usa CINES_GOOGLE_TOKEN o --ocupado"
        )
    client = _read_client(path)
    if _account(store):
        raise RuntimeError(
            "ya hay un calendario vinculado. Ejecuta cines calendario desconectar antes de cambiarlo"
        )
    print(
        "Autoriza la consulta de disponibilidad en el navegador y vuelve aquí. La espera caduca en 3 minutos.",
        flush=True,
    )
    verifier = secrets.token_urlsafe(32)
    code, redirect = _authorize(client["client_id"], verifier)
    response = _token(
        {
            **client,
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": redirect,
        }
    )
    try:
        _save(store, client, response)
    except (ValueError, RuntimeError) as exc:
        raise RuntimeError(f"{exc}. Revisa los permisos concedidos en {_HELP}") from None
