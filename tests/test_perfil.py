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
        with patch.dict(os.environ, CINES_HOME="", HOME="/datos", XDG_CONFIG_HOME=""):
            with patch.object(sys, "platform", "darwin"):
                self.assertEqual(perfil.home(), Path("/datos/Library/Application Support/cines"))
            with patch.object(sys, "platform", "linux"):
                self.assertEqual(perfil.home(), Path("/datos/.config/cines"))
                os.environ["XDG_CONFIG_HOME"] = "/config"
                self.assertEqual(perfil.home(), Path("/config/cines"))

    def test_settings_private_atomic_and_corrupt(self):
        perfil.command(["config", "set", "radio", "4"])
        self.assertEqual(perfil.config()["ubicacion"], {"radio": 4})
        perfil.command(["config", "set", "coords", "40.2,-3"])
        perfil.command(["config", "set", "ciudad", "Béjar"])
        path = self.home / "config.json"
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
        with ThreadPoolExecutor(max_workers=4) as pool:
            runs = pool.map(
                lambda _: int(subprocess.check_output([sys.executable, "-c", code])), range(4)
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
