from __future__ import annotations

from datetime import datetime, time
from typing import Literal

from pydantic import Field, computed_field

from .base import Salida


class MisDatos(Salida):
    alumno_id: int
    nombre: str
    apellidos: str


class MateriaBoleta(Salida):
    inscripcion_id: int
    materia_clave: str
    materia: str
    parcial1: float | None
    parcial2: float | None
    parcial3: float | None
    # db/17: el promedio solo existe con los 3 parciales; antes viene null.
    promedio_parciales: float | None
    final: float | None
    parciales_capturados: int = Field(ge=0, le=3)

    @computed_field
    @property
    def estado_promedio(self) -> Literal["completo", "incompleto"]:
        """'incompleto' mientras falte algún parcial (el promedio viene null)."""
        return "completo" if self.parciales_capturados == 3 else "incompleto"


class Pendiente(Salida):
    tarea_id: int
    titulo: str
    materia: str
    fecha_limite: datetime
    margen_tardia_horas: float
    cierre_entrega: datetime        # fecha_limite + margen_tardia: después ya no se acepta
    solo_tardia: bool               # True: ya pasó la fecha límite, solo se acepta como tardía


class SituacionAcademica(Salida):
    materias_aprobadas: int
    materias_reprobadas: int
    creditos_aprobados: int
    promedio_general: float | None


class TareaDelAlumno(Salida):
    """Una tarea de sus grupos, con descripción y, si ya entregó, su entrega."""

    tarea_id: int
    titulo: str
    descripcion: str | None
    materia: str
    fecha_limite: datetime
    margen_tardia_horas: float
    cierre_entrega: datetime
    entrega_id: int | None
    entregada_en: datetime | None
    estado: Literal["a_tiempo", "tardia"] | None
    calificacion: float | None
    retroalimentacion: str | None


class EntregaDelAlumno(Salida):
    """Una tarea que el alumno ya entregó, con su estado y, si ya la calificaron, la nota."""

    entrega_id: int
    tarea_id: int
    titulo: str
    materia: str
    entregada_en: datetime
    estado: Literal["a_tiempo", "tardia"]
    archivo_ruta: str | None
    archivo_tipo: str | None
    calificacion: float | None
    retroalimentacion: str | None


class ProfesorDeMateria(Salida):
    profesor_id: int
    nombre: str
    apellidos: str
    correo: str


class Horario(Salida):
    dia_semana: int          # 1 = lunes ... 7 = domingo
    hora_inicio: time
    hora_fin: time
    aula: str | None


class MateriaInscrita(Salida):
    """Una materia en la que el alumno está inscrito, con su profe y su horario."""

    inscripcion_id: int
    grupo_id: int
    grupo: str
    materia_clave: str
    materia: str
    periodo: str
    profesor: ProfesorDeMateria
    horario: list[Horario]


class MateriaEnComun(Salida):
    materia: str
    grupo: str


class PerfilDeProfesor(Salida):
    """Perfil que ve el alumno. Sin foto todavía: la app muestra las iniciales."""

    profesor_id: int
    nombre: str
    apellidos: str
    correo: str
    centro: str
    tiene_foto: bool = False
    materias_en_comun: list[MateriaEnComun]
