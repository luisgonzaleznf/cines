"""Excepciones que comparten proveedores, planificador y clientes."""


class UsageError(ValueError):
    """Entrada del usuario incompatible con la operación."""


class UpstreamError(RuntimeError):
    """Fallo o indisponibilidad de la cartelera remota."""


class SchemaError(RuntimeError):
    """El proveedor ha cambiado la estructura de sus respuestas."""


class NoRoute(RuntimeError):
    """No hay ruta compatible con el horario."""


def status(error: BaseException) -> tuple[str, int]:
    if isinstance(error, KeyboardInterrupt):
        return "cancelled", 130
    if isinstance(error, UsageError):
        return "usage", 2
    if isinstance(error, SchemaError):
        return "api_changed", 7
    if isinstance(error, (UpstreamError, TimeoutError)):
        return "upstream", 5
    return "internal", 1
