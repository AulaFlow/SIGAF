"""Forma de las respuestas de error, para documentarlas en OpenAPI.

Todas las respuestas de error de la API tienen {"error", "mensaje"}; las de
validación (422 de FastAPI) agregan "campos" para que la app marque cuál falló.
Nunca se regresa lo que mandó el cliente (podría ser una contraseña).
"""

from __future__ import annotations

from .base import Salida


class Error(Salida):
    error: str
    mensaje: str


class CampoInvalido(Salida):
    campo: str
    motivo: str


class ErrorDeValidacion(Error):
    campos: list[CampoInvalido]
