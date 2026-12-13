"""Programador de tareas del usuario y notificaciones de Windows, sin dependencias externas."""

import base64
import json
import os
import subprocess
import sys
from pathlib import Path

from . import perfil
from .plazo import remaining

# El código de administración es fijo. Los datos se leen del entorno del hijo.
# TASK_CREATE (2) es exclusivo incluso si dos clientes intentan instalar a la vez.
_TASK = r"""
$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent()
$sid = $user.User.Value
$name = 'com.github.mugar123.cines.avisos-' + $sid
$marker = 'CINES daily reminder v1'
$service = New-Object -ComObject 'Schedule.Service'
$service.Connect()
$root = $service.GetFolder('\')
$op = $env:CINES_OPERATION
if ($op -eq 'install') {
    $def = $service.NewTask(0)
    $def.RegistrationInfo.Source = $marker
    $def.RegistrationInfo.Author = $sid
    $def.RegistrationInfo.Description = $env:CINES_SCHEDULE
    $def.Principal.UserId = $sid
    $def.Principal.LogonType = 3
    $def.Principal.RunLevel = 0
    $def.Settings.StartWhenAvailable = $true
    $def.Settings.DisallowStartIfOnBatteries = $false
    $def.Settings.StopIfGoingOnBatteries = $false
    $def.Settings.MultipleInstances = 2
    $def.Settings.ExecutionTimeLimit = 'PT5M'
    $trigger = $def.Triggers.Create(2)
    $trigger.DaysInterval = 1
    $today = [DateTime]::Today.ToString('yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture)
    $trigger.StartBoundary = $today + 'T' + $env:CINES_SCHEDULE.Substring(0,5) + ':00'
    $action = $def.Actions.Create(0)
    $action.Path = Join-Path $PSHOME 'powershell.exe'
    $action.Arguments = $env:CINES_ACTION
    $null = $root.RegisterTaskDefinition($name, $def, 2, $sid, $null, 3)
    'OK'
    exit 0
}
try {
    $task = $root.GetTask($name)
} catch {
    $errorCode = $_.Exception.GetBaseException().HResult
    if ($errorCode -ne -2147024894) { throw }
    'MISSING'
    exit 0
}
$def = $task.Definition
if ($def.RegistrationInfo.Source -cne $marker -or
    $def.RegistrationInfo.Author -ne $sid -or
    $def.Principal.UserId -notin @($sid, $user.Name) -or
    $def.Principal.LogonType -ne 3 -or $def.Principal.RunLevel -ne 0 -or
    $def.Actions.Count -ne 1 -or $def.Actions.Item(1).Type -ne 0 -or
    $def.Actions.Item(1).Path -ne (Join-Path $PSHOME 'powershell.exe') -or
    $def.Triggers.Count -ne 1 -or $def.Triggers.Item(1).Type -ne 2) {
    'FOREIGN'
    exit 0
}
if ($op -eq 'pause') {
    $root.DeleteTask($name, 0)
    'OK'
} elseif (!$task.Enabled -or !$def.Triggers.Item(1).Enabled) {
    'DISABLED'
} else {
    $def.RegistrationInfo.Description
}
"""

_NOTIFY = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$icon = New-Object System.Windows.Forms.NotifyIcon
try {
    $icon.Icon = [Drawing.SystemIcons]::Information
    $icon.Visible = $true
    $icon.ShowBalloonTip(5000, 'CINES', $env:CINES_NOTICE, [Windows.Forms.ToolTipIcon]::Info)
    Start-Sleep -Seconds 5
    'OK'
} finally {
    $icon.Dispose()
}
"""


def _run(script, **values):
    root = Path(os.environ.get("SystemRoot", ""))
    if not root.is_absolute():
        raise RuntimeError("no se ha encontrado Windows PowerShell")
    shell = root / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("CINES_")}
    try:
        proc = subprocess.run(
            [str(shell), "-NoProfile", "-NonInteractive", "-Command", script],
            env={**env, **values},
            check=True,
            capture_output=True,
            timeout=remaining(20),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return proc.stdout.decode("ascii").strip()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise RuntimeError("no se pudo completar la operación de avisos en Windows") from None


def _action(schedule):
    schedule.validate()
    launcher = Path(sys.argv[0])
    if launcher.name.lower() == "cines":
        launcher = launcher.with_suffix(".exe")
    if not launcher.is_absolute() or launcher.name.lower() != "cines.exe":
        launcher = Path(sys.executable).with_name("cines.exe")
    if not launcher.is_file():
        raise ValueError("activa los avisos desde el comando cines instalado")
    # Las rutas pueden incluir apóstrofos, espacios, signos de dólar o Unicode.
    # Se decodifican como datos sin interpolarlas como código de PowerShell.
    data = {"exe": str(launcher), "home": str(perfil.home().absolute())}
    encoded = base64.b64encode(json.dumps(data).encode()).decode("ascii")
    flags = f"--hora {schedule.at} --silencio {schedule.quiet}"
    if schedule.releases:
        flags += " --estrenos"
    return (
        '-NoProfile -NonInteractive -WindowStyle Hidden -Command "'
        "$ErrorActionPreference='Stop'; "
        f"$p=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{encoded}')) | ConvertFrom-Json; "
        f'$env:CINES_HOME=$p.home; & $p.exe avisos ejecutar {flags}; exit $LASTEXITCODE"'
    )


def install(schedule):
    try:
        result = _run(
            _TASK,
            CINES_OPERATION="install",
            CINES_SCHEDULE=f"{schedule.at} {schedule.quiet}",
            CINES_ACTION=_action(schedule),
        )
    except RuntimeError:
        raise RuntimeError(
            "no se pudo crear la tarea en Windows. Comprueba cines avisos estado "
            "y, si ya existe una, usa cines avisos pausar antes de cambiarla"
        ) from None
    if result != "OK":
        raise RuntimeError("no se pudo confirmar la creación de la tarea de Windows")


def _query(op):
    result = _run(_TASK, CINES_OPERATION=op)
    if result == "FOREIGN":
        raise ValueError("la tarea de Windows no pertenece a CINES")
    return result


def status():
    from .avisos import Schedule

    result = _query("status")
    if result == "MISSING":
        return "Avisos desactivados."
    if result == "DISABLED":
        return "Programación guardada, deshabilitada en Windows."
    try:
        at, quiet = result.split()
        Schedule(at, quiet).validate()
    except ValueError:
        raise ValueError("programación ilegible") from None
    return f"Avisos diarios a las {at}, con silencio de {quiet}."


def pause():
    if _query("pause") not in {"OK", "MISSING"}:
        raise RuntimeError("no se pudo confirmar la pausa de los avisos en Windows")


def notify(text):
    if _run(_NOTIFY, CINES_NOTICE=text) != "OK":
        raise RuntimeError("no se pudo enviar la notificación de Windows")
