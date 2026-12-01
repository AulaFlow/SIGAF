"""Mensajería (#7, db/12): chat de grupo y directo alumno-profesor.

Decisiones de Ricardo (2026-12-01): una conversación por grupo y una por pareja
(índices únicos en la base); escriben y leen solo los inscritos activos y su profesor
(el directo, mientras compartan un grupo activo); el administrador no las lee; texto
plano protegido por permisos y TLS; la app consulta cada 5 s; solo contador de no
leídos.

Privacidad (decisión #6): un alumno no ve los datos personales de otros alumnos, así
que en el chat de grupo los demás alumnos le aparecen como "Compañero".
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import StringConstraints

from .base import Entrada, Salida

MAX_CUERPO = 4000          # igual que el CHECK de mensaje en db/01
MAX_MENSAJES = 100         # cuántos regresa una consulta
TipoConversacion = Literal["grupo", "directa"]


class MensajeNuevo(Entrada):
    cuerpo: Annotated[str, StringConstraints(min_length=1, max_length=MAX_CUERPO)]


class Conversacion(Salida):
    """Una conversación que puedo abrir. En la lista, los chats de mis grupos salen
    aunque nadie haya escrito: entonces conversacion_id es None y se abren con
    POST /mensajes/grupos/{grupo_id}."""

    conversacion_id: int | None
    tipo: TipoConversacion
    grupo_id: int | None = None
    alumno_id: int | None = None
    profesor_id: int | None = None
    titulo: str
    ultimo_mensaje: str | None = None
    ultimo_enviado_en: datetime | None = None
    no_leidos: int = 0


class MensajeVisible(Salida):
    mensaje_id: int
    cuerpo: str
    enviado_en: datetime
    es_mio: bool
    de_profesor: bool
    autor: str
