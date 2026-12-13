"""Dobles de PowerShell. Estas pruebas nunca crean ni eliminan tareas en Windows."""

import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cines import avisos, avisos_windows, perfil
from cines.plazo import budget


class WindowsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Mis datos $x 'Á'"
        self.home.mkdir()
        self.exe = self.home / "cines.exe"
        self.exe.touch()
        self.enterContext(patch.object(sys, "platform", "win32"))
        self.enterContext(patch.object(sys, "argv", [str(self.exe)]))
        self.enterContext(
            patch.dict(
                os.environ,
                SystemRoot=str(self.home),
                CINES_HOME=str(self.home),
                CINES_MAPS_KEY="secreto",
            )
        )
        self.run = self.enterContext(patch.object(subprocess, "run"))
        self.run.return_value.stdout = b"OK\r\n"
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.config = self.enterContext(
            patch.object(perfil, "config", return_value={"ubicacion": {"ciudad": "Madrid"}})
        )
        self.load = self.enterContext(patch.object(perfil, "load", return_value={"Privado": 2021}))

    def test_preview_and_demo_do_not_start_powershell(self):
        for confirm, demo in [(True, True), (False, False), (False, True)]:
            result = avisos.create_alert({"hora": "10:00", "confirmar": confirm}, demo)
            self.assertFalse(result["instalada"])
            self.assertIn("Windows", result["mensaje"])
        avisos.command(["avisos", "previsualizar", "--hora", "10:00", "--estrenos"], None)
        self.assertIn("solo estrenos", self.output.getvalue())
        self.assertNotIn(str(self.home), self.output.getvalue())
        with self.assertRaises(ValueError):
            avisos.command(["avisos", "activar", "--hora", "10:00", "--demo"], None)
        self.config.assert_not_called()
        self.run.assert_not_called()

    def test_mcp_and_cli_create_exclusive_task_for_interactive_user(self):
        for launcher in [self.exe, self.exe.with_suffix("")]:
            with patch.object(sys, "argv", [str(launcher)]):
                result = avisos.create_alert(
                    {"hora": "09:00", "confirmar": True, "estrenos": True}, False
                )
            self.assertTrue(result["instalada"])
            self.assertNotIn("Privado", str(result))
            self.assertNotIn(str(self.home), str(result))
            args = self.run.call_args.args[0]
            self.assertEqual(Path(args[0]).name, "powershell.exe")
            self.assertTrue(Path(args[0]).is_absolute())
            self.assertNotIn("secreto", str(args))
            self.assertNotIn(str(self.home), args[-1])
            self.assertIn("RegisterTaskDefinition($name, $def, 2, $sid, $null, 3)", args[-1])
            self.assertIn("$def.Principal.RunLevel = 0", args[-1])
            self.assertNotIn("CINES_MAPS_KEY", self.run.call_args.kwargs["env"])
            env = self.run.call_args.kwargs["env"]
            self.assertEqual(env["CINES_OPERATION"], "install")
            self.assertEqual(env["CINES_SCHEDULE"], "09:00 22:00-08:00")
            action = env["CINES_ACTION"]
            self.assertIn("avisos ejecutar --hora 09:00 --silencio 22:00-08:00 --estrenos", action)
            self.assertNotIn(str(self.home), action)
            encoded = re.search(r"FromBase64String\('([^']+)'\)", action)[1]
            self.assertEqual(
                json.loads(base64.b64decode(encoded)), {"home": str(self.home), "exe": str(self.exe)}
            )
        avisos.command(["avisos", "activar", "--hora=11:00"], None)
        self.assertNotIn("--estrenos", self.run.call_args.kwargs["env"]["CINES_ACTION"])
        self.assertIn("11:00", self.output.getvalue())

    def test_reject_bad_schedule_or_missing_launcher_and_expired_call(self):
        with self.assertRaises(ValueError):
            avisos_windows.install(avisos.Schedule("10:00; otro"))
        with budget(0), self.assertRaises(TimeoutError):
            avisos.create_alert({"hora": "10:00", "confirmar": True}, False)
        self.exe.unlink()
        with self.assertRaises(ValueError):
            avisos.command(["avisos", "activar", "--hora=11:00"], None)
        self.run.assert_not_called()

    def test_status_pause_missing_and_foreign(self):
        for reply, expected in [
            (b"MISSING", "desactivados"),
            (b"DISABLED", "deshabilitada"),
            (b"11:05 22:00-08:00", "11:05"),
        ]:
            self.run.return_value.stdout = reply
            avisos.command(["avisos", "estado"], None)
            self.assertEqual(self.run.call_args.kwargs["env"]["CINES_OPERATION"], "status")
            self.assertIn(expected, self.output.getvalue())
        for reply in [b"MISSING", b"OK"]:
            self.run.return_value.stdout = reply
            avisos.command(["avisos", "pausar"], None)
            self.assertEqual(self.run.call_args.kwargs["env"]["CINES_OPERATION"], "pause")
        self.run.return_value.stdout = b"FOREIGN"
        for command in ["estado", "pausar"]:
            with self.assertRaisesRegex(ValueError, "no pertenece"):
                avisos.command(["avisos", command], None)
        script = self.run.call_args.args[0][-1]
        self.assertLess(script.index("RegistrationInfo.Source -cne"), script.index("$root.DeleteTask"))
        self.assertLess(script.index("Principal.UserId -notin"), script.index("$root.DeleteTask"))
        self.run.return_value.stdout = b"private details"
        with self.assertRaisesRegex(ValueError, "^programación ilegible$"):
            avisos_windows.status()

    def test_failure_never_replaces_or_deletes_existing_task(self):
        self.run.side_effect = subprocess.CalledProcessError(1, ["private"], stderr=b"private")
        with self.assertRaisesRegex(RuntimeError, "avisos estado") as raised:
            avisos.command(["avisos", "activar", "--hora=11:00"], None)
        self.assertNotIn("private", str(raised.exception))
        self.run.assert_called_once()
        self.assertEqual(self.run.call_args.kwargs["env"]["CINES_OPERATION"], "install")

    def test_notification_count_only_and_retryable_errors(self):
        avisos.notify(1)
        avisos.notify(5)
        for call, first in zip(self.run.call_args_list, ("Una película", "5 películas"), strict=True):
            self.assertIn("ShowBalloonTip", call.args[0][-1])
            self.assertTrue(call.kwargs["env"]["CINES_NOTICE"].startswith(first))
            self.assertNotIn("CINES_HOME", call.kwargs["env"])
            self.assertNotIn("CINES_ACTION", call.kwargs["env"])
        self.run.side_effect = subprocess.TimeoutExpired(["private"], 10)
        with self.assertRaises(RuntimeError) as raised:
            avisos.notify(1)
        self.assertNotIn("private", str(raised.exception))
