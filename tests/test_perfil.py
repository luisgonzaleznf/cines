import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cines import perfil


class PerfilTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())) / "perfil"
        self.enterContext(patch.dict(os.environ, CINES_HOME=str(self.home)))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.place = {"ciudad": "Madrid", "radio": 10}

    def test_platform_paths(self):
        with (
            patch.dict(os.environ, CINES_HOME="", XDG_CONFIG_HOME="", LOCALAPPDATA=""),
            patch.object(Path, "home", return_value=self.home),
        ):
            with patch.object(sys, "platform", "darwin"):
                self.assertEqual(perfil.home(), self.home / "Library/Application Support/cines")
            with patch.object(sys, "platform", "linux"):
                self.assertEqual(perfil.home(), self.home / ".config/cines")
                os.environ["XDG_CONFIG_HOME"] = str(self.home / "config")
                self.assertEqual(perfil.home(), self.home / "config/cines")
            with patch.object(sys, "platform", "win32"):
                self.assertEqual(perfil.home(), self.home / "AppData/Local/cines")
                os.environ["LOCALAPPDATA"] = str(self.home / "Datos del usuario")
                self.assertEqual(perfil.home(), self.home / "Datos del usuario/cines")
                os.environ["LOCALAPPDATA"] = "relativa"
                with self.assertRaises(ValueError):
                    perfil.home()
                os.environ["CINES_HOME"] = str(self.home)
                self.assertEqual(perfil.home(), self.home)

    def test_external_lock_independent_of_profile(self):
        lock = self.home.parent / "Ámbito de usuario" / "calendar.lock"
        with self.assertRaises(RuntimeError), perfil.lock_file(lock):
            raise RuntimeError
        with perfil.lock_file(lock):
            self.assertTrue(lock.is_file())
            self.assertFalse(self.home.exists())

    @unittest.skipUnless(os.name == "nt", "bloqueo de Windows")
    def test_windows_lock_excludes_other_descriptor(self):
        import msvcrt

        with perfil.lock_file("alertas.lock"):
            with (self.home / "alertas.lock").open("r+b") as second:
                with self.assertRaises(OSError):
                    msvcrt.locking(second.fileno(), msvcrt.LK_NBLCK, 1)
        with (self.home / "alertas.lock").open("r+b") as second:
            msvcrt.locking(second.fileno(), msvcrt.LK_NBLCK, 1)
            msvcrt.locking(second.fileno(), msvcrt.LK_UNLCK, 1)

    def test_settings_private_atomic_and_corrupt(self):
        perfil.command(["config", "set", "radio", "4"])
        self.assertEqual(perfil.config()["ubicacion"], {"radio": 4})
        perfil.command(["config", "set", "coords", "40.2,-3"])
        perfil.command(["config", "set", "ciudad", "Béjar"])
        path = self.home / "config.json"
        if os.name == "posix":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.home.stat().st_mode & 0o777, 0o700)
        self.assertEqual(json.loads(path.read_bytes()), {"ubicacion": {"radio": 4, "ciudad": "Béjar"}})
        before = path.read_bytes()
        for key, value in (("ciudad", ""), ("coords", "99,2"), ("radio", "201"), ("radio", "nan")):
            with self.assertRaises(ValueError):
                perfil.command(["config", "set", key, value])
        with patch.object(os, "replace", side_effect=OSError), self.assertRaises(OSError):
            perfil.command(["config", "set", "ciudad", "Sevilla"])
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.home.iterdir()), [path])
        for bad in (b"{", b'{"ubicacion":"Madrid"}', b'{"titulos_es":{"foo":true}}'):
            path.write_bytes(bad)
            with self.assertRaises(ValueError):
                perfil.command(["config", "set", "ciudad", "Madrid"])
            self.assertEqual(path.read_bytes(), bad)

    def test_alert_dedupe_and_limits(self):
        for total, delivered in [(2, [1]), (1, [2]), (0, [])]:
            result = {"sesiones": [{"pelicula_id": i, "pelicula": "Privada"} for i in [1, 1, 2]]}
            perfil.deliver(self.place, result, False, 1)
            self.assertEqual(result["total_encontrado"], total)
            self.assertEqual([s["pelicula_id"] for s in result["sesiones"]], delivered)
        path = self.home / "alertas.json"
        expected = {hashlib.sha256(f"madrid||10|{i}".encode()).hexdigest(): True for i in (1, 2)}
        self.assertEqual(json.loads(path.read_bytes()), expected)
        if os.name == "posix":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        result = {"sesiones": [{"pelicula_id": 1}]}
        perfil.deliver(self.place, result, True, 0)
        self.assertEqual(result["total_encontrado"], 1)
        perfil.reset_alerts()
        self.assertEqual(json.loads(path.read_bytes()), {})
        perfil.deliver(self.place, result, True, 0)
        self.assertEqual(result["total_encontrado"], 0)

    def test_same_coordinates_share_history(self):
        for coords, count in (("40.4,-3.7", 1), ("40.400, -3.700", 0)):
            result = {"sesiones": [{"pelicula_id": 1}]}
            perfil.deliver({"coords": coords, "radio": 2}, result, False, 1)
            self.assertEqual(len(result["sesiones"]), count)
        result = {"sesiones": [{"pelicula": "Película 3-D"}]}
        perfil.deliver({"coords": "40.4168123,-3.7109273", "radio": 0.00001}, result, False, 0)
        digest = hashlib.sha256(b"|40.4168123,-3.7109273|1e-05|pelicula 3 d").hexdigest()
        self.assertIn(digest, json.loads((self.home / "alertas.json").read_bytes()))

    def test_deliver_concurrent(self):
        def run(_):
            result = {"sesiones": [{"pelicula_id": 1}] * 2}
            perfil.deliver(self.place, result, False, 10)
            return len(result["sesiones"])

        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(run, range(16))), 1)
        perfil.reset_alerts()
        self.assertEqual(run(None), 1)

    def test_deliver_processes(self):
        code = """
from cines import perfil
result = {'sesiones': [{'pelicula_id': 2}]}
perfil.deliver({'ciudad':'Madrid', 'radio':10}, result, False, 10)
print(len(result['sesiones']))
"""
        env = os.environ.copy()
        env["PYTHONPATH"] = str(Path(perfil.__file__).resolve().parents[1])
        with ThreadPoolExecutor(max_workers=4) as pool:
            runs = pool.map(
                lambda _: int(
                    subprocess.check_output([sys.executable, "-c", code], env=env, timeout=30)
                ),
                range(4),
            )
            self.assertEqual(sum(runs), 1)

    def test_failed_notification_retries(self):
        def fail(_):
            raise OSError("sin notificación")

        result = {"sesiones": [{"pelicula_id": 42}]}
        with self.assertRaises(OSError):
            perfil.deliver(self.place, result, False, 10, fail)
        perfil.deliver(self.place, result, False, 10)
        self.assertEqual(len(result["sesiones"]), 1)
        path = self.home / "alertas.json"
        path.write_bytes(b'{"broken":42}')
        with self.assertRaises(ValueError):
            perfil.deliver(self.place, result, False, 10)
        self.assertEqual(path.read_bytes(), b'{"broken":42}')
