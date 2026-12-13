"""Credencial de Calendar protegida por DPAPI para el usuario actual de Windows."""

import ctypes as ct
import os
import tempfile
from pathlib import Path

from .perfil import lock_file

_MAX_SEALED = 128 * 1024
_CRYPTPROTECT_UI_FORBIDDEN = 1
_LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x800
_DAMAGED = "credencial de calendario ilegible. Desconecta y vuelve a conectar"
_STORAGE_ERROR = "no se pudo acceder a la credencial de calendario de Windows"
_CHANGED = "la autorización de calendario cambió en otro proceso. Consulta su estado"


class _Blob(ct.Structure):
    _fields_ = [("size", ct.c_uint32), ("data", ct.c_void_p)]


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    """Usar DPAPI sin interfaz y sin habilitar CRYPTPROTECT_LOCAL_MACHINE."""
    try:
        crypt = ct.WinDLL("crypt32.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
        kernel = ct.WinDLL("kernel32.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
        function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
        free = kernel.LocalFree
    except (OSError, AttributeError):
        raise RuntimeError("DPAPI de Windows no está disponible") from None
    function.argtypes = [
        ct.POINTER(_Blob),
        ct.c_void_p,  # Descripción opcional (entrada o salida, aquí siempre NULL).
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_uint32,
        ct.POINTER(_Blob),
    ]
    function.restype = ct.c_int
    free.argtypes = [ct.c_void_p]
    free.restype = ct.c_void_p
    buffer = ct.create_string_buffer(data, len(data))
    source = _Blob(len(data), ct.addressof(buffer))
    output = _Blob()
    try:
        ok = function(
            ct.byref(source), None, None, None, None, _CRYPTPROTECT_UI_FORBIDDEN, ct.byref(output)
        )
        if not ok or not output.data or not 0 < output.size <= _MAX_SEALED:
            if decrypt:
                raise ValueError(_DAMAGED)
            raise RuntimeError("Windows no pudo cifrar la credencial de calendario")
        return ct.string_at(output.data, output.size)
    finally:
        ct.memset(buffer, 0, len(data))
        if output.data:
            ct.memset(output.data, 0, output.size)
            free(output.data)


class WindowsStore:
    """Guardar solo el bloque cifrado, fuera de CINES_HOME, incluso durante la renovación."""

    def __init__(self):
        base = Path(os.environ.get("LOCALAPPDATA", ""))
        if not base.is_absolute():
            raise RuntimeError("se necesita una ruta absoluta en LOCALAPPDATA para Google Calendar")
        self.path = base / "cines-credenciales" / "calendar.dpapi"
        self._snapshot: bytes | None = None

    def _load(self) -> bytes | None:
        try:
            with self.path.open("rb") as file:
                return file.read(_MAX_SEALED + 1)
        except FileNotFoundError:
            return None
        except OSError:
            raise RuntimeError(_STORAGE_ERROR) from None

    def read(self) -> bytes | None:
        self._snapshot = self._load()
        if self._snapshot is None:
            return None
        if not 0 < len(self._snapshot) <= _MAX_SEALED:
            raise ValueError(_DAMAGED)
        return _dpapi(self._snapshot, decrypt=True)

    def write(self, data: bytes, create: bool) -> None:
        sealed = _dpapi(data, decrypt=False)
        try:
            with lock_file(self.path.with_suffix(".lock")):
                # Si se desconectó o cambió de cuenta entre la lectura y la respuesta
                # de Google, la renovación anterior ya no se puede aplicar.
                current = self._load()
                if create != (current is None) or (not create and current != self._snapshot):
                    raise RuntimeError(_CHANGED)
                with tempfile.NamedTemporaryFile(dir=self.path.parent, delete_on_close=False) as out:
                    out.write(sealed)
                    out.close()
                    os.replace(out.name, self.path)
                self._snapshot = sealed
        except OSError:
            raise RuntimeError(_STORAGE_ERROR) from None

    def remove(self) -> None:
        try:
            with lock_file(self.path.with_suffix(".lock")):
                if self._load() != self._snapshot:
                    raise RuntimeError(_CHANGED)
                self.path.unlink(missing_ok=True)
                self._snapshot = None
        except OSError:
            raise RuntimeError(_STORAGE_ERROR) from None
