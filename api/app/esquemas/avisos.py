"""Avisos (#76): generales (del administrador) y de grupo (del profesor).

Decisiones de Ricardo (2026-12-01): el administrador publica solo avisos generales y
el profesor solo a sus grupos; los generales están replicados en A y B y se escriben
con commit en dos fases (mismo aviso_id en los dos); no hay estado de leído ni se
editan o borran; la lista regresa los 20 más recientes.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import StringConstraints

from .base import Entrada, Salida

MAX_TITULO = 150           # igual que aviso.titulo VARCHAR(150) en db/01
MAX_CUERPO = 4000          # la columna es TEXT; mismo tope que un mensaje
MAX_AVISOS = 20            # cuántos regresa la lista (como la consulta C6 de db/04)
GENERAL = "General"        # origen de un aviso sin grupo
ADMINISTRACION = "Administración"   # autor de un aviso que no publicó un profesor


class AvisoNuevo(Entrada):
    titulo: Annotated[str, StringConstraints(min_length=1, max_length=MAX_TITULO)]
    cuerpo: Annotated[str, StringConstraints(min_length=1, max_length=MAX_CUERPO)]


class Aviso(Salida):
    """Un aviso como lo ve la app. grupo_id es None en los generales."""

    aviso_id: int
    grupo_id: int | None
    origen: str                # "General" o "<materia> · <clave del grupo>"
    titulo: str
    cuerpo: str
    publicado_en: datetime
    autor: str                 # nombre del profesor o "Administración" (sin correo)
