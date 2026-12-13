"""Backend PEP 517 sin dependencias. El único script instalado es el binario Go."""

import base64
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sysconfig
import tarfile
import tempfile
import tomllib
import urllib.request
import zipfile


ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
VERSION = PROJECT["version"]
DIST = f"cines-{VERSION}"

# Official tarballs from https://go.dev/dl/?mode=json, pinned at review time.
GO_VERSION = "1.27.5"
GO_SHA256 = {
    "darwin-amd64": "830cfc7aa9cac957f03908131bee2a0e0e5d5b22f1596e2b5dcdd8740e1ee597",
    "darwin-arm64": "fc3e42ad253316ca380b8c79650e5949a2070035240bcba14020400eef19d2b0",
    "linux-amd64": "174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91",
    "linux-arm64": "6646f0fca41f88090aef3ebbfc2b93a80b33c329f16f8a140302809eea0ebbdb",
}


def compiler(tmp, env):
    go = shutil.which("go")
    if go:
        version = subprocess.run(
            [go, "version"], cwd=tmp, env=env, text=True, capture_output=True
        )
        found = re.search(r"go(\d+)\.(\d+)", version.stdout)
        if found and tuple(map(int, found.groups())) >= (1, 26):
            return go

    machine = platform.machine().lower()
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(machine, machine)
    target = f"{platform.system().lower()}-{arch}"
    if target not in GO_SHA256:
        raise RuntimeError(f"No hay instalación automática de Go para {target}.")
    name = f"go{GO_VERSION}.{target}.tar.gz"
    archive = tmp / name
    with urllib.request.urlopen(f"https://go.dev/dl/{name}", timeout=90) as response:
        with archive.open("wb") as stream:
            shutil.copyfileobj(response, stream)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != GO_SHA256[target]:
            raise RuntimeError(f"El SHA-256 de {name} no coincide. Instalación cancelada.")
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(tmp, filter="data")
    archive.unlink()
    env.pop("GOROOT", None)
    env.setdefault("GOPATH", str(tmp / "gopath"))
    env.setdefault("GOCACHE", str(tmp / "cache"))
    return str(tmp / "go" / "bin" / "go")


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    target = sysconfig.get_platform().replace("-", "_").replace(".", "_")
    if platform.system() == "Darwin":
        # El Python anfitrión puede ser universal2, el ejecutable de Go no lo es.
        target = f"macosx_{platform.mac_ver()[0].split('.')[0]}_0_{platform.machine()}"
    tag = f"py3-none-{target}"
    filename = f"{DIST}-{tag}.whl"
    script = "cines"
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GOTOOLCHAIN="local", GOWORK="off", GOTELEMETRY="off")
        go = compiler(Path(tmp), env)
        binary = Path(tmp) / script
        subprocess.run(
            [go, "build", "-mod=readonly", "-trimpath", "-buildvcs=false",
             "-ldflags=-s -w", "-p", "2",
             "-o", str(binary), "./cmd/cines"],
            cwd=ROOT, check=True, env=env,
        )
        data = binary.read_bytes()

    info = f"{DIST}.dist-info"
    metadata = (
        f"Metadata-Version: 2.1\nName: cines\nVersion: {VERSION}\n"
        f"Requires-Python: {PROJECT['requires-python']}\nSummary: {PROJECT['description']}\n\n"
    )
    wheel = f"Wheel-Version: 1.0\nGenerator: cines_build\nRoot-Is-Purelib: false\nTag: {tag}\n"
    record = []
    with zipfile.ZipFile(Path(wheel_directory) / filename, "w") as archive:
        for path, content, mode in [
            (f"{DIST}.data/scripts/{script}", data, 0o755),
            (f"{info}/METADATA", metadata.encode(), 0o644),
            (f"{info}/WHEEL", wheel.encode(), 0o644),
        ]:
            entry = zipfile.ZipInfo(path)
            entry.create_system = 3
            entry.external_attr = (0o100000 | mode) << 16
            archive.writestr(entry, content)
            digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=")
            record.append(f"{path},sha256={digest.decode()},{len(content)}\n")
        record.append(f"{info}/RECORD,,\n")
        archive.writestr(zipfile.ZipInfo(f"{info}/RECORD"), "".join(record))
    return filename


# uv run recompila el binario cuando cambian los ficheros de tool.uv.cache-keys.
build_editable = build_wheel
