"""Asistencias: el profesor pasa lista de su grupo por fecha; el alumno ve las suyas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator

from .base import Entrada, Id, Salida

# Mismos valores que el CHECK de la tabla asistencia (db/01).
EstadoAsistencia = Literal["presente", "falta", "retardo", "justificada"]
MAX_REGISTROS = 500   # límite técnico: un grupo real no llega a tanto
# "Hoy" es el día en Aguascalientes, no el del servidor (que corre en UTC). Misma regla
# que el trigger de db/11 (hallazgo de Salvador en el #45).
ZONA_ESCOLAR = ZoneInfo("America/Mexico_City")
FECHA_FUTURA = "No se puede pasar lista de una fecha futura"


def hoy_escolar() -> date:
    return datetime.now(ZONA_ESCOLAR).date()


class RegistroDeAsistencia(Entrada):
    alumno_id: Id
    estado: EstadoAsistencia


class ListaDeAsistencia(Entrada):
    """Lista de un día. Si ya había registro de ese alumno en esa fecha, se corrige."""

    fecha: date
    registros: list[RegistroDeAsistencia] = Field(min_length=1, max_length=MAX_REGISTROS)

    @field_validator("fecha")
    @classmethod
    def _no_futura(cls, fecha: date) -> date:
        if fecha > hoy_escolar():
            raise ValueError(FECHA_FUTURA)
        return fecha

    @model_validator(mode="after")
    def _sin_alumnos_repetidos(self) -> ListaDeAsistencia:
        ids = [r.alumno_id for r in self.registros]
        if len(ids) != len(set(ids)):
            raise ValueError("Un alumno aparece más de una vez en la lista")
        return self


class ListaRegistrada(Salida):
    grupo_id: int
    fecha: date
    registradas: int


class AsistenciaDelGrupo(Salida):
    """Un alumno del grupo y su estado ese día (None: aún no se pasa lista)."""

    alumno_id: int
    nombre: str
    apellidos: str
    estado: EstadoAsistencia | None


class AsistenciaDelAlumno(Salida):
    materia: str
    fecha: date
    estado: EstadoAsistencia
    # fn_porcentaje_asistencia: presente, retardo y justificada cuentan como asistencia
    porcentaje_materia: float | None
