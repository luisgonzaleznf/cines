import io
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, time
from pathlib import Path, PurePosixPath
from unittest.mock import Mock, call, patch

from cines import avisos, perfil
from cines.errors import UsageError


class AvisosTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CINES_HOME=str(self.home)))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(sys, "platform", "darwin"))
        self.manager = avisos.Manager(self.home / "test.plist", "gui/1")
        self.launch = self.enterContext(patch.object(avisos.Manager, "_run"))
        self.local = self.enterContext(patch.object(avisos.Manager, "local", return_value=self.manager))
        self.schedule = avisos.Schedule("10:05", releases=True)

    def test_quiet_hours(self):
        for quiet, at, blocked in [
            ("22:00-08:00", "21:59", False),
            ("22:00-08:00", "22:00", True),
            ("22:00-08:00", "00:00", True),
            ("22:00-08:00", "07:59", True),
            ("22:00-08:00", "08:00", False),
            ("13:00-16:00", "15:30", True),
            ("13:00-16:00", "16:00", False),
        ]:
            schedule = avisos.Schedule(at, quiet)
            self.assertEqual(schedule.is_quiet(time.fromisoformat(at)), blocked)
            if blocked:
                with self.assertRaises(ValueError):
                    schedule.validate()
            else:
                schedule.validate()
        for schedule in [
            avisos.Schedule("25:00"),
            avisos.Schedule("9:30"),
            avisos.Schedule("10:00", "08:00-08:00"),
            avisos.Schedule("10:00", "otro"),
        ]:
            with self.assertRaises(ValueError):
                schedule.validate()

    def test_agent_only_uses_chosen_profile(self):
        with patch.dict(os.environ, CINES_GOOGLE_TOKEN="oculto"):
            body = self.schedule.plist(
                PurePosixPath("/apps/test & demo/cines"), PurePosixPath("/data/A < B")
            )
        self.assertNotIn(b"oculto", body)
        parsed = plistlib.loads(body)
        self.assertEqual(
            parsed["ProgramArguments"],
            [
                "/apps/test & demo/cines",
                "avisos",
                "ejecutar",
                "--hora",
                "10:05",
                "--silencio",
                "22:00-08:00",
                "--estrenos",
            ],
        )
        self.assertEqual(parsed["EnvironmentVariables"], {"CINES_HOME": "/data/A < B"})
        self.assertEqual(parsed["StartCalendarInterval"], {"Hour": 10, "Minute": 5})

    @unittest.skipIf(os.name == "nt", "los enlaces de launchd requieren privilegios en Windows")
    def test_stable_launcher_across_update(self):
        launcher = self.home / "cines"
        old = self.home / "old"
        new = self.home / "new"
        old.touch(mode=0o700)
        new.touch(mode=0o700)
        launcher.symlink_to(old)
        with patch.object(sys, "argv", [str(launcher)]):
            avisos.command(["avisos", "previsualizar", "--hora=10:05", "--estrenos"], None)
        self.local.assert_not_called()
        plist = plistlib.loads(self.output.getvalue().encode())
        path = Path(plist["ProgramArguments"][0])
        self.assertEqual(path, launcher)
        launcher.unlink()
        launcher.symlink_to(new)
        self.assertEqual(path.resolve(), new.resolve())
        self.assertTrue(os.access(path, os.X_OK))

    def test_install_and_pause_without_launchd(self):
        body = self.schedule.plist(PurePosixPath("/bin/cines"), self.home)
        manager = self.manager
        self.assertEqual(manager.status(), "Avisos desactivados.")
        manager.install(body)
        if os.name == "posix":
            self.assertEqual(manager.path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            manager.install(body)
        self.assertEqual(manager.status(), "Avisos diarios a las 10:05, con silencio de 22:00-08:00.")
        manager.pause()
        manager.pause()
        self.assertFalse(manager.path.exists())
        self.assertEqual(
            self.launch.call_args_list,
            [
                call("bootstrap", "gui/1", str(manager.path)),
                call("print", f"gui/1/{avisos.LABEL}"),
                call("bootout", f"gui/1/{avisos.LABEL}"),
            ],
        )
        manager.path.write_bytes(b"ajeno")
        with self.assertRaises(ValueError):
            manager.pause()
        self.assertEqual(manager.path.read_bytes(), b"ajeno")

    def test_go_agent_and_bootout_code(self):
        args = ["/bin/cines", "avisos", "ejecutar", "--hora", "10:00", "--silencio", "22:00-08:00"]
        body = '<?xml version="1.0" encoding="UTF-8"?>\n<!-- CINES daily reminder v1 -->\n<plist version="1.0"><dict>\n'
        body += "<key>ProgramArguments</key><array>" + "".join(f"<string>{s}</string>\n" for s in args)
        self.manager.path.write_text(body + "</array></dict></plist>\n", newline="\n")
        self.assertIn("10:00", self.manager.status())
        self.launch.side_effect = subprocess.CalledProcessError(1, "bootout")
        with self.assertRaises(RuntimeError):
            self.manager.pause()
        self.assertTrue(self.manager.path.exists())
        self.launch.side_effect = subprocess.CalledProcessError(3, "bootout")
        self.manager.pause()
        self.assertFalse(self.manager.path.exists())

    def test_rollback_when_install_fails(self):
        self.launch.side_effect = OSError("sin permiso")
        with self.assertRaises(RuntimeError):
            self.manager.install(b"test")
        self.assertFalse(self.manager.path.exists())

    def test_mcp_alert_demo(self):
        result = avisos.create_alert({"hora": "08:00", "estrenos": True, "confirmar": True}, True)
        self.assertTrue(result["demo"])
        self.assertFalse(result["instalada"])
        self.assertEqual(result["silencio"], "22:00-08:00")
        self.assertNotIn("deshacer", result)
        self.assertNotIn(str(self.home), str(result))
        for args in [
            {"hora": "08:00", "confirmar": "true"},
            {"hora": "08:00", "ruta": "/tmp/otro"},
            {"hora": "22:00"},
            {"hora": "09:00 --estrenos"},
            {"hora": "09:00", "silencio": "00:00-00:00"},
        ]:
            with self.assertRaises(ValueError):
                avisos.create_alert(args, True)
        self.local.assert_not_called()
        self.assertFalse(list(self.home.iterdir()))

    def test_alert_confirmation(self):
        args = {"hora": "10:30", "silencio": "21:30-09:00", "estrenos": True}
        self.assertFalse(avisos.create_alert(args, False)["instalada"])
        args["confirmar"] = True
        with self.assertRaisesRegex(ValueError, "ubicación"):
            avisos.create_alert(args, False)
        perfil.command(["config", "set", "ciudad", "Madrid"])
        perfil.command(["letterboxd", "vincular", str(self.home)])
        with self.assertRaisesRegex(ValueError, "exportación"):
            avisos.create_alert(args, False)
        self.local.assert_not_called()
        (self.home / "watchlist.csv").write_text("Name,Year\nConfidencial,2024\n")
        launcher = self.home / "cines"
        launcher.touch(mode=0o700)
        self.enterContext(patch.object(sys, "argv", [str(launcher)]))
        result = avisos.create_alert(args, False)
        self.assertTrue(result["instalada"])
        self.assertEqual(result["deshacer"], "cines avisos pausar")
        self.assertNotIn("Confidencial", str(result))
        with self.assertRaises(RuntimeError) as err:
            avisos.create_alert(args, False)
        self.assertNotIn(str(self.home), str(err.exception))
        self.launch.assert_called_once()

    def test_no_alert_at_quiet_boundary(self):
        def find(q, alert, notify):
            self.assertTrue(alert)
            self.assertEqual(q, {"pendientes": True, "estrenos": False, "limite": 100})
            perfil.deliver({"ciudad": "Madrid"}, {"sesiones": [{"pelicula_id": 12}]}, False, 10, notify)

        command = ["avisos", "ejecutar", "--hora", "21:59"]
        with patch.object(avisos, "notify") as send, patch.object(avisos, "datetime") as clock:
            clock.now.side_effect = [
                datetime(2026, 1, 1, h, m) for h, m in [(21, 59), (22, 0), (22, 1), (8, 0), (8, 1)]
            ]
            avisos.command(command, find)
            send.assert_not_called()
            skipped = Mock()
            avisos.command(command, skipped)
            skipped.assert_not_called()
            avisos.command(command, find)
            send.assert_called_once_with(1)
        with self.assertRaises(UsageError):
            avisos.command(["avisos", "activar", "--bad"], find)

    def test_notification_count_only(self):
        with patch.object(sys, "platform", "darwin"), patch.object(subprocess, "run") as run:
            avisos.notify(1)
            avisos.notify(4)
        one, many = [c.args[0] for c in run.call_args_list]
        self.assertEqual(one[:-1], many[:-1])
        self.assertEqual(one[0], "/usr/bin/osascript")
        self.assertEqual(one[-2], "--")
        self.assertTrue(one[-1].startswith("Una película"))
        self.assertTrue(many[-1].startswith("4 películas"))


class LinuxTests(unittest.TestCase):
    def test_linux_no_scheduler(self):
        with patch.object(sys, "platform", "linux"), patch.object(subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "macOS"):
                avisos.Manager.local()
            with self.assertRaisesRegex(RuntimeError, "macOS"):
                avisos.notify(1)
            run.assert_not_called()
