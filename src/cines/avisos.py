"""Programación diaria opcional para el usuario de macOS o Windows."""

import os
import plistlib
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
from xml.parsers.expat import ExpatError

from . import avisos_windows, perfil, planes
from .errors import UsageError
from .plazo import remaining

LABEL = "com.github.mugar123.cines.avisos"
_HEADER = b'<?xml version="1.0" encoding="UTF-8"?>\n'
_MARKER = _HEADER + b"<!-- CINES daily reminder v1 -->\n"
_DEFAULT = "22:00-08:00"
_USAGE = "cines avisos activar --hora HH:MM [--silencio 22:00-08:00] [--estrenos] | estado | pausar | borrar-historial"


def _clock(value: str) -> time:
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("usa una hora HH:MM de 00:00 a 23:59")
    return time.fromisoformat(value)


@dataclass(frozen=True)
class Schedule:
    at: str
    quiet: str = _DEFAULT
    releases: bool = False

    def is_quiet(self, now: time) -> bool:
        try:
            start, end = map(_clock, self.quiet.split("-"))
            if start == end:
                raise ValueError
        except ValueError:
            raise ValueError("indica el silencio como HH:MM-HH:MM, con horas distintas") from None
        if start < end:
            return start <= now < end
        return now >= start or now < end

    def validate(self) -> None:
        if self.is_quiet(_clock(self.at)):
            raise ValueError("elige una hora fuera del intervalo de silencio")

    def plist(self, executable: Path, profile: Path) -> bytes:
        self.validate()
        if not executable.is_absolute() or not profile.is_absolute():
            raise ValueError("se necesitan rutas absolutas")
        at = _clock(self.at)
        args = [str(executable), "avisos", "ejecutar", "--hora", self.at, "--silencio", self.quiet]
        if self.releases:
            args.append("--estrenos")
        body = plistlib.dumps(
            {
                "Label": LABEL,
                "ProgramArguments": args,
                "EnvironmentVariables": {"CINES_HOME": str(profile)},
                "StartCalendarInterval": {"Hour": at.hour, "Minute": at.minute},
            },
            sort_keys=False,
        )
        return _MARKER + body.removeprefix(_HEADER)


def _plist(schedule: Schedule, *, preview: bool = False) -> bytes:
    # Mantener el enlace estable instalado por uv incluso si cambia su destino.
    executable = Path(sys.argv[0]).absolute()
    if executable.name != "cines":
        executable = Path(sys.executable).with_name("cines")
    if not preview and not (executable.is_file() and os.access(executable, os.X_OK)):
        raise ValueError("activa los avisos desde el comando cines instalado")
    return schedule.plist(executable, perfil.home().absolute())


@dataclass(frozen=True)
class Manager:
    path: Path
    domain: str

    @classmethod
    def local(cls):
        if sys.platform != "darwin":
            raise RuntimeError(
                "la programación local requiere macOS. Usa cines alertas para consultar una vez"
            )
        return cls(Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist", f"gui/{os.getuid()}")

    def _run(self, *args: str) -> None:
        subprocess.run(["/bin/launchctl", *args], check=True, capture_output=True, timeout=remaining(30))

    def _read(self) -> bytes | None:
        try:
            if not stat.S_ISREG(self.path.lstat().st_mode):
                raise ValueError("se esperaba un archivo de programación normal")
            body = self.path.read_bytes()
        except FileNotFoundError:
            return None
        if not body.startswith(_MARKER.rstrip()):
            raise ValueError("el archivo de programación no pertenece a CINES")
        return body

    def status(self) -> str:
        body = self._read()
        if body is None:
            return "Avisos desactivados."
        try:
            self._run("print", f"{self.domain}/{LABEL}")
        except (OSError, subprocess.SubprocessError):
            return "Programación guardada, sin confirmar que esté cargada."
        try:
            args = plistlib.loads(body)["ProgramArguments"]
            return f"Avisos diarios a las {args[4]}, con silencio de {args[6]}."
        except (ValueError, KeyError, TypeError, IndexError, ExpatError, plistlib.InvalidFileException):
            raise ValueError("programación ilegible") from None

    def install(self, body: bytes) -> None:
        remaining()
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        try:
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
            fd = os.open(self.path, flags, 0o600)
        except FileExistsError:
            raise ValueError(
                "ya hay una programación. Ejecuta cines avisos pausar antes de cambiarla"
            ) from None
        try:
            with os.fdopen(fd, "wb") as file:
                remaining()
                file.write(body)
            remaining()
            self._run("bootstrap", self.domain, str(self.path))
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            self.path.unlink(missing_ok=True)
            if isinstance(exc, KeyboardInterrupt):
                raise
            raise RuntimeError(f"no se pudo activar la programación: {exc}") from None

    def pause(self) -> None:
        if self._read() is None:
            return
        try:
            self._run("bootout", f"{self.domain}/{LABEL}")
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 3:  # launchd no tenía cargado el agente.
                raise RuntimeError(f"no se pudo pausar la programación: {exc}") from None
        self.path.unlink()


def _install(schedule: Schedule) -> None:
    if sys.platform == "win32":
        avisos_windows.install(schedule)
    else:
        Manager.local().install(_plist(schedule))


def notify(count: int) -> None:
    if sys.platform not in {"darwin", "win32"}:
        raise RuntimeError("las notificaciones locales requieren macOS")
    text = (
        f"{count} películas nuevas de tus pendientes tienen sesiones cerca. Consulta cines pendientes."
    )
    if count == 1:
        text = "Una película de tus pendientes tiene sesiones cerca. Consulta cines pendientes."
    if sys.platform == "win32":
        return avisos_windows.notify(text)
    script = 'on run argv\n display notification (item 1 of argv) with title "CINES"\nend run'
    subprocess.run(
        ["/usr/bin/osascript", "-e", script, "--", text],
        check=True,
        timeout=10,
        capture_output=True,
    )


class _Silenced(Exception):
    """La consulta terminó dentro del intervalo de silencio."""


def _execute(schedule: Schedule, find) -> None:
    if schedule.is_quiet(datetime.now().time()):
        return

    def send(items):
        # Al obtener el bloqueo del historial la hora puede haber cambiado.
        if schedule.is_quiet(datetime.now().time()):
            raise _Silenced
        notify(len(items))

    try:
        find({"pendientes": True, "estrenos": schedule.releases, "limite": 100}, alert=True, notify=send)
    except _Silenced:
        pass


def create_alert(args: dict, demo: bool) -> dict:
    types = {"hora": str, "silencio": str, "estrenos": bool, "confirmar": bool}
    if any(type(value) is not types.get(key) for key, value in args.items()):
        raise ValueError("argumentos no válidos para crear el aviso")
    s = Schedule(args.get("hora", ""), args.get("silencio") or _DEFAULT, args.get("estrenos", False))
    s.validate()
    system = "Windows" if sys.platform == "win32" else "macOS"
    result = {
        "hora": s.at,
        "silencio": s.quiet,
        "estrenos": s.releases,
        "demo": demo,
        "instalada": False,
        "mensaje": f"Vista previa sin cambios. Para instalar en {system}, confirma con confirmar=true fuera del modo demo.",
    }
    if demo or args.get("confirmar") is not True:
        return result
    try:
        cfg = perfil.config()
        planes.validate_place(cfg["ubicacion"])
    except (OSError, ValueError, RuntimeError):
        raise ValueError("configura una ubicación local con cines config set ciudad o coords") from None
    try:
        perfil.load(cfg)
    except (OSError, ValueError, RuntimeError):
        raise ValueError("vincula una exportación válida con cines letterboxd vincular") from None
    remaining()
    try:
        _install(s)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        raise RuntimeError(
            f"no se pudo instalar el aviso diario en {system}. Comprueba cines avisos estado y, "
            "si ya existe uno, usa cines avisos pausar antes de cambiarlo"
        ) from None
    result.update(
        instalada=True,
        mensaje="Aviso diario instalado en Windows."
        if sys.platform == "win32"
        else "Aviso diario instalado en el Mac.",
        deshacer="cines avisos pausar",
    )
    return result


def _options(args: list[str]) -> Schedule | None:
    flags = {"hora": "", "silencio": _DEFAULT, "estrenos": False}
    device = "equipo" if sys.platform == "win32" else "Mac"
    options = iter(args)
    for raw in options:
        if raw in ("-h", "-help", "--help"):
            print(
                "Usage of avisos:\n  -estrenos\n    \tsolo títulos marcados como estreno\n"
                f"  -hora string\n    \thora diaria del {device}, HH:MM\n"
                '  -silencio string\n    \tintervalo sin avisos (default "22:00-08:00")'
            )
            return None
        if raw == "--" and next(options, None) is None:
            break
        if not raw.startswith("-") or raw in ("-", "--"):
            raise ValueError(_USAGE)
        name, sep, value = raw.removeprefix("-").removeprefix("-").partition("=")
        if name == "estrenos":
            if sep and value not in (
                "1",
                "t",
                "T",
                "TRUE",
                "true",
                "True",
                "0",
                "f",
                "F",
                "FALSE",
                "false",
                "False",
            ):
                raise UsageError(f'invalid boolean value "{value}" for -estrenos: parse error')
            flags[name] = not sep or value.lower() in ("1", "t", "true")
        elif name in ("hora", "silencio"):
            if not sep:
                value = next(options, None)
                if value is None:
                    raise UsageError(f"flag needs an argument: -{name}")
            flags[name] = value
        else:
            raise UsageError(f"flag provided but not defined: -{name}")
    s = Schedule(flags["hora"], flags["silencio"], flags["estrenos"])
    s.validate()
    return s


def command(args: list[str], find) -> None:
    if len(args) == 1 or args[1] == "--help":
        print(_USAGE)
        return
    cmd = args[1]
    windows = sys.platform == "win32"
    if len(args) == 2 and cmd == "borrar-historial":
        perfil.reset_alerts()
        print("Historial de avisos borrado. Las coincidencias actuales volverán a aparecer.")
    elif len(args) == 2 and cmd == "estado":
        print(avisos_windows.status() if windows else Manager.local().status())
    elif len(args) == 2 and cmd == "pausar":
        if windows:
            avisos_windows.pause()
        else:
            Manager.local().pause()
        print("Avisos diarios desactivados. Se conserva el historial.")
    elif cmd in ("activar", "ejecutar", "previsualizar"):
        schedule = _options(args[2:])
        if not schedule:
            return
        if cmd == "ejecutar":
            _execute(schedule, find)
        elif cmd == "previsualizar":
            if windows:
                releases = "solo estrenos" if schedule.releases else "todos los pendientes"
                print(
                    f"Tarea diaria de Windows a las {schedule.at}, "
                    f"con silencio de {schedule.quiet}, {releases}. Vista previa sin cambios."
                )
            else:
                print(_plist(schedule, preview=True).decode(), end="")
        else:
            cfg = perfil.config()
            try:
                planes.validate_place(cfg["ubicacion"])
            except ValueError:
                raise ValueError("guarda una ubicación con cines config set ciudad o coords") from None
            perfil.load(cfg)
            _install(schedule)
            device = "equipo" if windows else "Mac"
            print(
                f"Avisos diarios activados a las {schedule.at}, hora local del {device}. Pausa con cines avisos pausar."
            )
    else:
        raise ValueError(_USAGE)
