class IgnavError(Exception):
    """Error base para la integración con la API de Ignav."""


class IgnavAuthError(IgnavError):
    """Error de autenticación (API key faltante, inválida o sin permisos)."""


class IgnavRateLimitError(IgnavError):
    """Límite de peticiones o cuota alcanzada en Ignav."""


class IgnavNotFoundError(IgnavError):
    """Recurso o enlace no encontrado (HTTP 404)."""


class IgnavRequestError(IgnavError):
    """Error de red, timeout o respuesta HTTP inesperada."""


class IgnavValidationError(IgnavError):
    """La respuesta de Ignav no coincide con la estructura esperada."""
