from __future__ import annotations

from .base import Salida


class GrupoDelProfesor(Salida):
    grupo_id: int
    clave: str
    materia_clave: str
    materia: str
    periodo: str
    cupo: int
    inscritos: int


class AlumnoDelGrupo(Salida):
    """Sin matrícula: en la base solo está su seudónimo, que no le sirve al profesor."""

    alumno_id: int
    nombre: str
    apellidos: str
    inscripcion_id: int             # el que usa POST /profesor/calificaciones
    # Lo ya capturado (None: falta). Cada una se registra una sola vez (409 si se repite).
    parcial1: float | None = None
    parcial2: float | None = None
    parcial3: float | None = None
    final: float | None = None
