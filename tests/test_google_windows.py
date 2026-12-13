"""Calendar en Windows. Solo datos ficticios en memoria o directorios temporales."""

import ctypes as ct
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from cines import credencial_windows as windows
from cines import google, oauth


class DpapiTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "requiere DPAPI de Windows")
    def test_native_roundtrip_in_memory(self):
        data = b"cines\x00fake-refresh\x00"
        sealed = windows._dpapi(data, decrypt=False)
        self.assertNotIn(data, sealed)
        self.assertEqual(windows._dpapi(sealed, decrypt=True), data)

    def test_current_user_and_free_output(self):
        crypt, kernel = Mock(), Mock()
        source = b"fake\x00data"
        result = b"other\x00data"
        buffer = ct.create_string_buffer(result)

        def transform(blob, description, entropy, reserved, prompt, flags, output):
            self.assertEqual(
                (description, entropy, reserved, prompt, flags), (None, None, None, None, 1)
            )
            data = ct.cast(blob, ct.POINTER(windows._Blob)).contents
            self.assertEqual(ct.string_at(data.data, data.size), source)
            dst = ct.cast(output, ct.POINTER(windows._Blob)).contents
            dst.data, dst.size = ct.addressof(buffer), len(result)
            return True

        crypt.CryptProtectData.side_effect = transform
        crypt.CryptUnprotectData.return_value = False
        with patch.object(ct, "WinDLL", create=True, side_effect=[crypt, kernel] * 2):
            self.assertEqual(windows._dpapi(source, decrypt=False), result)
            self.assertEqual(buffer.raw, bytes(len(buffer)))
            kernel.LocalFree.assert_called_once_with(ct.addressof(buffer))
            with self.assertRaisesRegex(ValueError, "ilegible"):
                windows._dpapi(source, decrypt=True)


class WindowsCalendarTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.profile = self.base / "perfil"
        self.enterContext(
            patch.dict(
                os.environ,
                LOCALAPPDATA=str(self.base),
                CINES_HOME=str(self.profile),
                CINES_GOOGLE_TOKEN="",
            )
        )
        self.enterContext(patch.object(sys, "platform", "win32"))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.post = self.enterContext(patch.object(oauth, "post"))
        self.startfile = self.enterContext(patch.object(os, "startfile", create=True))
        self.crypt = self.enterContext(patch.object(windows, "_dpapi", side_effect=self.mock_dpapi))
        self.store = oauth.system_store()
        self.assertEqual(self.store.path, self.base / "cines-credenciales" / "calendar.dpapi")

    @staticmethod
    def mock_dpapi(data, *, decrypt):
        if not decrypt:
            return b"mock:" + data[::-1]
        if not data.startswith(b"mock:"):
            raise ValueError("ilegible")
        return data[5:][::-1]

    def test_connect_refresh_disconnect(self):
        google.command(["calendario", "estado"])
        self.assertFalse(self.store.path.parent.exists())
        client = {"client_id": "id", "client_secret": "fake-secret"}
        path = self.base / "cliente.json"
        path.write_text(json.dumps({"installed": client}), encoding="utf-8")
        self.post.side_effect = [
            (200, b'{"access_token":"fake-access","refresh_token":"fake-refresh","expires_in":3600}'),
            (200, b'{"access_token":"fake-next","refresh_token":"fake-rotated","expires_in":3600}'),
            (200, b"{}"),
        ]
        with patch.object(oauth, "_authorize", return_value=("fake-code", "http://127.0.0.1/")):
            google.command(["calendario", "conectar", str(path)])
        self.assertNotIn(b"fake-", self.store.path.read_bytes())
        google.command(["calendario", "estado"])
        self.assertEqual(oauth.access_token(), "fake-access")
        self.assertEqual(self.post.call_count, 1)
        obj = json.loads(self.store.read())
        obj["Token"]["expiry"] = "2020-01-01T00:00:00Z"
        self.store.write(json.dumps(obj).encode(), create=False)
        self.assertEqual(oauth.access_token(), "fake-next")
        self.assertNotIn(b"fake-", self.store.path.read_bytes())
        google.command(["calendario", "desconectar"])
        self.assertEqual(self.post.call_args.args[1:3], ("/revoke", b"token=fake-rotated"))
        self.assertFalse(self.store.path.exists())
        self.assertFalse(self.profile.exists())
        self.assertIn("Windows", self.output.getvalue())
        self.assertNotIn("fake-", self.output.getvalue())

    def test_browser(self):
        address = "https://accounts.google.com/o/oauth2/v2/auth?state=fake"
        self.assertTrue(oauth._open_browser(address))
        self.startfile.assert_called_once_with(address)
        self.startfile.side_effect = OSError(address)
        self.assertFalse(oauth._open_browser(address))

    def test_env_token_bypasses_storage(self):
        self.post.return_value = (200, b'{"calendars":{"primary":{"busy":[]}}}')
        with patch.dict(os.environ, LOCALAPPDATA="", CINES_GOOGLE_TOKEN="fake-env"):
            start = datetime.now(UTC)
            self.assertEqual(google.Services().free_busy(start, start + timedelta(hours=2)), [])
            self.assertEqual(self.post.call_args.args[3]["Authorization"], "Bearer fake-env")
            with self.assertRaisesRegex(RuntimeError, "LOCALAPPDATA"):
                oauth.system_store()
        self.crypt.assert_not_called()

    def test_stale_writes_and_deletes(self):
        self.store.write(b"old", create=True)
        other = oauth.system_store()
        self.assertEqual(other.read(), b"old")
        with self.assertRaisesRegex(RuntimeError, "cambió"):
            other.write(b"duplicate", create=True)
        self.store.remove()
        with self.assertRaisesRegex(RuntimeError, "cambió"):
            other.write(b"stale", create=False)
        self.assertFalse(self.store.path.exists())
        self.store.write(b"new", create=True)
        with self.assertRaisesRegex(RuntimeError, "cambió"):
            other.write(b"stale", create=False)
        with self.assertRaisesRegex(RuntimeError, "cambió"):
            other.remove()
        self.assertEqual(self.store.read(), b"new")

    def test_failed_write_preserves_previous_credential(self):
        self.store.write(b"old", create=True)
        before = list(self.store.path.parent.iterdir())
        with patch.object(os, "replace", side_effect=OSError("fake-private-path")):
            with self.assertRaises(RuntimeError) as error:
                self.store.write(b"fake-new", create=False)
        self.assertNotIn("fake-", str(error.exception))
        self.assertCountEqual(before, self.store.path.parent.iterdir())
        self.assertEqual(self.store.read(), b"old")

    def test_corrupt_storage_requires_explicit_deletion(self):
        self.store.path.parent.mkdir()
        for data in (b"", b"invalid", b"X" * (windows._MAX_SEALED + 1)):
            self.store.path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "ilegible"):
                oauth.linked()
            self.assertTrue(self.store.path.exists())
            with self.assertRaisesRegex(RuntimeError, "revocación"):
                oauth.disconnect()
            self.assertFalse(self.store.path.exists())
        self.post.assert_not_called()
