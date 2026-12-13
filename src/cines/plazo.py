"""Plazos cooperativos de una consulta, también en hilos de asyncio.to_thread."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from math import inf
from threading import Event
from time import monotonic

# asyncio.to_thread copia el contexto. Una señal compartida permite avisar al
# hilo cuando se cancela la tarea que esperaba su respuesta.
_scopes: ContextVar[tuple[tuple[float, Event], ...]] = ContextVar("cines_plazos", default=())


@contextmanager
def budget(seconds: float) -> Iterator[None]:
    """Acota las operaciones de este ámbito sin prolongar el plazo del padre."""
    closed = Event()
    token = _scopes.set((*_scopes.get(), (monotonic() + seconds, closed)))
    try:
        yield
    finally:
        closed.set()
        _scopes.reset(token)


def remaining(max_seconds: float = inf) -> float:
    """Devuelve el tiempo disponible o detiene el trabajo cancelado o caducado."""
    scopes = _scopes.get()
    if scopes:
        now = monotonic()
        for deadline, closed in scopes:
            if closed.is_set():
                raise TimeoutError("consulta cancelada")
            max_seconds = min(max_seconds, deadline - now)
    if max_seconds <= 0:
        raise TimeoutError("tiempo de consulta agotado")
    return max_seconds
