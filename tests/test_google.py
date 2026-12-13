import base64
import hashlib
import io
import json
import os
import socket
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from cines import google, oauth, ranking
from cines.app import App
from cines.errors import NoRoute


class ServicesTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, CINES_MAPS_KEY="maps", CINES_GOOGLE_TOKEN="token"))
        self.post = self.enterContext(patch.object(oauth, "post"))
        self.keychain = self.enterContext(patch.object(oauth, "system_store", return_value=None))
        self.start = datetime(2026, 12, 13, 19, tzinfo=UTC)
        self.end = self.start + timedelta(hours=2)
        self.services = google.Services()
        self.place = {"coords": "40.4168,-3.7038"}
        self.cinema = {"nombre": "Alameda", "direccion": "Calle 1", "localidad_nombre": "Madrid"}

    def trip(self, mode):
        return self.services.travel(self.place, self.cinema, mode, self.start, self.end)

    def test_calendar(self):
        item = {"start": "2026-12-13T21:00:00Z", "end": "2026-12-13T21:55:00Z"}
        self.post.return_value = (200, json.dumps({"calendars": {"primary": {"busy": [item]}}}).encode())
        busy = self.services.free_busy(self.start, self.end)
        self.assertEqual(busy, [(self.end, self.end + timedelta(minutes=55))])
        host, path, body, headers = self.post.call_args.args
        self.assertFalse(self.post.call_args.kwargs["use_proxy"])
        self.assertEqual((host, path), ("www.googleapis.com", "/calendar/v3/freeBusy"))
        self.assertEqual(headers, {"Authorization": "Bearer token", "Content-Type": "application/json"})
        self.assertEqual(
            json.loads(body),
            {
                "timeMin": "2026-12-13T19:00:00Z",
                "timeMax": "2026-12-13T21:00:00Z",
                "items": [{"id": "primary"}],
            },
        )
        self.post.return_value = (200, b'{"calendars":{"account":{"busy":[]}}}')
        self.assertEqual(self.services.free_busy(self.start, self.end), [])
        for calendar in [
            {},
            {"busy": [], "errors": [{}]},
            {"busy": [{"start": "bad"}]},
            {"busy": [dict(item, end=item["start"])]},
        ]:
            self.post.return_value = (200, json.dumps({"calendars": {"primary": calendar}}).encode())
            with self.assertRaises(RuntimeError):
                self.services.free_busy(self.start, self.end)
        self.keychain.assert_not_called()

    def test_walk_and_drive(self):
        self.post.return_value = (200, b'{"routes":[{"duration":"601s"}]}')
        for mode, travel in [("pie", "WALK"), ("coche", "DRIVE")]:
            self.post.reset_mock()
            self.assertEqual(self.trip(mode), (11, 11))
            self.assertEqual(self.post.call_count, 2)
            for i, request in enumerate(self.post.call_args_list):
                host, path, data, headers = request.args
                self.assertTrue(request.kwargs["use_proxy"])
                self.assertEqual((host, path), ("routes.googleapis.com", "/directions/v2:computeRoutes"))
                self.assertEqual(headers["X-Goog-Api-Key"], "maps")
                self.assertNotIn("Authorization", headers)
                body = json.loads(data)
                self.assertEqual(body["travelMode"], travel)
                self.assertNotIn("arrivalTime", body)
                self.assertEqual("address" in body["origin"], bool(i))
        for duration in ["0s", "-1s", "36000.1s", ""]:
            self.post.return_value = (200, json.dumps({"routes": [{"duration": duration}]}).encode())
            with self.assertRaises(ValueError):
                self.trip("pie")

    @staticmethod
    def leg(start, end):
        steps = [
            {"staticDuration": "180s"},
            {
                "transitDetails": {
                    "stopDetails": {
                        "departureTime": f"2026-12-13T{start}:00Z",
                        "arrivalTime": f"2026-12-13T{end}:00Z",
                    }
                }
            },
            {"staticDuration": "120s"},
        ]
        return 200, json.dumps({"routes": [{"legs": [{"steps": steps}]}]}).encode()

    def test_transit_includes_wait_and_walk(self):
        self.post.side_effect = [
            self.leg("18:40", "18:55"),
            self.leg("21:10", "21:25"),
            self.leg("18:40", "18:59"),
        ]
        self.assertEqual(self.trip("transporte"), (23, 27))
        out, back = (json.loads(request.args[2]) for request in self.post.call_args_list)
        self.assertEqual(out["arrivalTime"], "2026-12-13T19:00:00Z")
        self.assertEqual(back["departureTime"], "2026-12-13T21:00:00Z")
        with self.assertRaises(NoRoute):
            self.trip("transporte")

    def test_planner_with_transit_early_arrival_and_return_deadline(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CINES_HOME=home, CINES_MAPS_KEY="fake-private-key"))
        source = Mock()
        source.nearby.return_value = [dict(self.cinema, id=1, distancia_km=1.5)]
        source.listings.return_value = [
            {"cinema_id": 1, "date": "2026-12-13", "hour": "20:30", "minutes": 108, "title": "Órbita"}
        ]
        app = App(source=source, now=self.start)
        q = dict(self.place, fecha="2026-12-13", modo="transporte", antelacion=10, antes_de="22:53")
        self.post.side_effect = [self.leg("19:08", "19:18"), self.leg("21:40", "21:51")] * 2
        result = ranking.plan(app, q)
        (option,) = result["sesiones"]
        keys = ("salir", "llegar_antes_de", "inicio", "fin_estimado", "regreso_estimado")
        self.assertEqual([option[k][11:16] for k in keys], ["20:05", "20:20", "20:30", "22:33", "22:53"])
        self.assertEqual(option["trayecto_min"], 35)
        self.assertIn("Sal a las 20:05 para estar en el cine a las 20:20", result["recomendacion"])
        self.assertIn("de vuelta hacia las 22:53", result["recomendacion"])
        self.assertNotIn("fake-private-key", json.dumps(result))
        outbound, back = (json.loads(request.args[2]) for request in self.post.call_args_list)
        self.assertEqual(outbound["arrivalTime"], "2026-12-13T19:20:00Z")
        self.assertEqual(back["departureTime"], "2026-12-13T21:33:00Z")
        self.assertEqual(outbound["destination"], back["origin"])
        self.assertNotIn("Órbita", str(outbound) + str(back))
        too_late = ranking.plan(app, dict(q, antes_de="22:52"))
        self.assertEqual(too_late["total_encontrado"], 0)
        self.assertTrue(any("volver después" in s for s in too_late["avisos"]))

    def test_demo_missing_keys_and_http_failures(self):
        with patch.dict(os.environ, CINES_GOOGLE_TOKEN="", CINES_MAPS_KEY=""):
            with self.assertRaisesRegex(RuntimeError, "conecta Google"):
                self.services.free_busy(self.start, self.end)
            with self.assertRaisesRegex(RuntimeError, "CINES_MAPS_KEY"):
                self.trip("pie")
        with self.assertRaises(RuntimeError):
            google.Services(demo=True).free_busy(self.start, self.end)
        self.post.assert_not_called()
        for response in [(302, b""), (500, b"secret"), (200, b"{}" + b" " * (2 << 20))]:
            self.post.return_value = response
            with self.assertRaises(RuntimeError) as err:
                self.services.free_busy(self.start, self.end)
            self.assertNotIn("secret", str(err.exception))


class ProxyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy.example:8080"}, clear=True)
        )
        self.connection = self.enterContext(patch.object(oauth, "HTTPSConnection"))
        self.client = self.connection.return_value
        self.response = self.client.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.response.read1.side_effect = [b"{}", b""]
        self.headers = {"X-Goog-Api-Key": "placeholder"}

    def test_https_proxy_keeps_destination_and_key_out_of_connect(self):
        result = oauth.post("routes.googleapis.com", "/route", b"{}", self.headers, use_proxy=True)
        self.assertEqual(result, (200, b"{}"))
        self.connection.assert_called_once_with("proxy.example", 8080, timeout=10)
        self.client.set_tunnel.assert_called_once_with("routes.googleapis.com", 443)
        self.client.request.assert_called_once_with("POST", "/route", b"{}", self.headers)
        self.client.close.assert_called_once()

    def test_direct_oauth_and_no_proxy(self):
        oauth.post("oauth2.googleapis.com", "/token", b"", {})
        self.connection.assert_called_once_with("oauth2.googleapis.com", timeout=10)
        self.connection.reset_mock()
        self.response.read1.side_effect = [b""]
        with patch.dict(os.environ, NO_PROXY="routes.googleapis.com"):
            oauth.post("routes.googleapis.com", "/route", b"", self.headers, use_proxy=True)
        self.connection.assert_called_once_with("routes.googleapis.com", timeout=10)
        self.client.set_tunnel.assert_not_called()

    def test_invalid_proxy_does_not_send_requests_or_expose_secrets(self):
        for value in (
            "http://user:private@host",
            "http://host:xyz",
            "http://host/private",
            "ftp://host",
        ):
            with patch.dict(os.environ, HTTPS_PROXY=value), self.assertRaises(RuntimeError) as err:
                oauth.post("routes.googleapis.com", "/route", b"", self.headers, use_proxy=True)
            self.assertNotIn("private", str(err.exception))
            self.assertNotIn("placeholder", str(err.exception))
        self.connection.assert_not_called()


class MemoryStore:
    data = None

    def read(self):
        return self.data

    def write(self, data, create):
        if create != (self.data is None):
            raise AssertionError("operación incorrecta")
        self.data = data

    def remove(self):
        self.data = None


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.enterContext(patch.object(oauth, "system_store", return_value=self.store))
        self.post = self.enterContext(patch.object(oauth, "post"))
        self.browser = self.enterContext(patch.object(oauth, "_open_browser"))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "client.json"
        self.client = {"client_id": "test", "client_secret": "fake-secret"}
        self.path.write_text(
            json.dumps(
                {
                    "installed": {
                        **self.client,
                        "auth_uri": "https://untrusted.invalid",
                        "token_uri": "https://untrusted.invalid",
                    }
                }
            )
        )

    def loopback(self):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", 0))
            except PermissionError:
                self.skipTest("el entorno impide abrir puertos locales")

    def test_calendar_desktop_flow(self):
        self.loopback()
        auth = {}

        def browser(url):
            address = urlsplit(url)
            self.assertEqual((address.scheme, address.hostname), ("https", "accounts.google.com"))
            self.assertNotIn("fake-secret", url)
            auth.update(parse_qs(address.query))
            self.assertEqual(auth["scope"], [oauth.SCOPE])
            self.assertEqual(auth["access_type"], ["offline"])
            self.assertEqual(auth["code_challenge_method"], ["S256"])
            state = auth["state"][0]
            self.assertGreaterEqual(len(state), 40)
            redirect = urlsplit(auth["redirect_uri"][0])
            self.assertEqual(redirect.hostname, "127.0.0.1")
            for method, query, headers, status in [
                ("GET", "state=otro&code=mal", {}, 400),
                ("GET", f"state={state}&state=otro&code=mal", {}, 400),
                ("POST", f"state={state}&code=mal", {}, 400),
                ("GET", f"state={state}&code=mal", {"Host": "invalid.local"}, 400),
                ("GET", f"state={state}&code=test-code", {}, 200),
            ]:
                conn = HTTPConnection(redirect.hostname, redirect.port, timeout=3)
                try:
                    conn.request(method, "/?" + query, headers=headers)
                    with conn.getresponse() as response:
                        self.assertEqual(response.status, status)
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        response.read()
                finally:
                    conn.close()
            return True

        self.browser.side_effect = browser
        self.post.side_effect = [
            (
                200,
                json.dumps(
                    {
                        "access_token": "fake-access",
                        "refresh_token": "fake-refresh",
                        "expires_in": 3600,
                        "scope": oauth.SCOPE,
                    }
                ).encode(),
            ),
            (200, b'{"access_token":"fake-new","expires_in":3600}'),
            (200, b"{}"),
        ]
        google.command(["calendario", "conectar", str(self.path)])
        host, path, data, _ = self.post.call_args.args
        self.assertEqual((host, path), ("oauth2.googleapis.com", "/token"))
        form = parse_qs(data.decode())
        self.assertEqual(form["client_secret"], ["fake-secret"])
        self.assertEqual(form["redirect_uri"], auth["redirect_uri"])
        self.assertEqual(form["code"], ["test-code"])
        verifier = form["code_verifier"][0]
        self.assertNotEqual(verifier, auth["state"][0])
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        )
        self.assertEqual(auth["code_challenge"], [challenge])
        self.assertEqual(oauth.access_token(), "fake-access")
        google.command(["calendario", "estado"])
        self.assertEqual(self.post.call_count, 1)
        obj = json.loads(self.store.data)
        self.assertEqual(obj["Client"], self.client)
        obj["Token"]["expiry"] = "2020-01-01T00:00:00Z"
        self.store.data = json.dumps(obj).encode()
        self.assertEqual(oauth.access_token(), "fake-new")
        google.command(["calendario", "desconectar"])
        google.command(["calendario", "desconectar"])
        self.assertEqual(self.post.call_count, 3)
        self.assertIsNone(self.store.data)
        self.assertEqual(
            self.post.call_args.args[:3], ("oauth2.googleapis.com", "/revoke", b"token=fake-refresh")
        )
        for secret in ("fake-", "test-code", auth["state"][0]):
            self.assertNotIn(secret, self.output.getvalue())

    def test_calendar_no_secrets_on_failure(self):
        self.store.data = json.dumps(
            {"Client": self.client, "Token": {"refresh_token": "privado"}}
        ).encode()
        self.post.return_value = (400, b'{"error":"invalid_grant","error_description":"privado"}')
        for function in (oauth.access_token, oauth.disconnect):
            with self.assertRaises(RuntimeError) as err:
                function()
            self.assertNotIn("privado", str(err.exception))
        self.assertIsNone(self.store.data)
        self.path.write_text(json.dumps({"web": self.client}))
        with self.assertRaises(ValueError):
            oauth.connect(str(self.path))
        self.browser.assert_not_called()
        for extra in [{"scope": "otro", "refresh_token": "fake"}, {"scope": oauth.SCOPE}]:
            with self.assertRaises(ValueError):
                oauth._save(
                    self.store, self.client, {"access_token": "fake", "expires_in": 3600, **extra}
                )
            self.assertIsNone(self.store.data)

    def test_calendar_callback_cancelled(self):
        self.loopback()
        self.browser.return_value = True
        with self.assertRaisesRegex(RuntimeError, "cancelada"):
            oauth._authorize("test", "fake", timeout=0)

    def test_calendar_refresh_rotation_and_revocation(self):
        self.store.data = json.dumps({"Client": self.client, "Token": {"refresh_token": "old"}}).encode()

        def request(host, path, data, headers):
            if path == "/token":
                self.assertEqual(parse_qs(data.decode())["refresh_token"], ["old"])
                return 200, b'{"access_token":"current","refresh_token":"rotated","expires_in":3600}'
            self.assertIsNone(self.store.data)
            self.assertEqual(path, "/revoke")
            self.assertEqual(data, b"token=rotated")
            return 200, b"{}"

        self.post.side_effect = request
        self.assertEqual(oauth.access_token(), "current")
        self.assertEqual(oauth.access_token(), "current")
        oauth.disconnect()
        self.assertEqual(self.post.call_count, 2)

    def test_keychain_item_and_separate_update(self):
        sec, foundation = Mock(), Mock()
        sec.SecItemCopyMatching.return_value = (0, b"stored")
        sec.SecItemAdd.return_value = (0, None)
        sec.SecItemUpdate.return_value = sec.SecItemDelete.return_value = 0
        with patch.dict(sys.modules, {"Security": sec, "Foundation": foundation}):
            store = oauth.Keychain()
            self.assertEqual(store.read(), b"stored")
            store.write(b"first", True)
            store.write(b"second", False)
            store.remove()
        self.assertEqual(store.item[sec.kSecAttrService], "cines.local.cines.google-calendar")
        self.assertEqual(store.item[sec.kSecAttrAccount], "primary")
        self.assertEqual(store.item[sec.kSecClass], sec.kSecClassGenericPassword)
        self.assertEqual(sec.SecItemAdd.call_count, 1)
        self.assertEqual(sec.SecItemUpdate.call_args.args[0], store.item)
        sec.SecItemDelete.assert_called_once_with(store.item)


class LinuxTests(unittest.TestCase):
    def test_linux_no_keychain(self):
        with patch.object(sys, "platform", "linux"), patch.object(oauth, "Keychain") as keychain:
            self.assertFalse(oauth.linked())
            oauth.disconnect()
            with self.assertRaisesRegex(RuntimeError, "macOS"):
                oauth.connect("dummy")
            keychain.assert_not_called()
