from __future__ import annotations

from datetime import date, time
from typing import Annotated, Self

from pydantic import Field, StrictBool, field_validator, model_validator

from .base import Entrada, Id, Salida


class DatosDeAlumno(Salida):
    """Lo que regresa fn_datos_alumno (nombre y apellidos ya descifrados por la base)."""

    alumno_id: int
    matricula: str      # seudónimo HMAC de 64 caracteres: la matrícula real no se guarda
    nombre: str
    apellidos: str


# ------------------------------------------------- administración académica (#62, M09)
# Entradas: extra="forbid" y tipos estrictos (esquemas/base.py). Nada se borra: las
# bajas son activo = false en usuario (05_seguridad.sql: la API no tiene DELETE).

Correo = Annotated[str, Field(min_length=5, max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                              strict=True)]
# bcrypt solo usa 72 bytes: más largo se rechaza (ver servicios/autenticacion.py).
Contrasena = Annotated[str, Field(min_length=8, max_length=72, strict=True)]
Nombre = Annotated[str, Field(min_length=1, max_length=80, strict=True)]
Apellidos = Annotated[str, Field(min_length=1, max_length=120, strict=True)]
# La matrícula real solo viaja aquí: la base guarda su HMAC (fn_seudonimizar).
Matricula = Annotated[str, Field(min_length=3, max_length=20, pattern=r"^[A-Za-z0-9-]+$",
                                 strict=True)]
NumEmpleado = Annotated[str, Field(min_length=1, max_length=12, pattern=r"^[A-Za-z0-9-]+$",
                                   strict=True)]
Semestre = Annotated[int, Field(ge=1, le=12, strict=True)]
ClaveGrupo = Annotated[str, Field(min_length=1, max_length=5, strict=True)]
Cupo = Annotated[int, Field(ge=1, le=500, strict=True)]


def _contrasena_cabe(valor: str | None) -> str | None:
    if valor is not None and len(valor.encode()) > 72:
        raise ValueError("La contraseña pasa de 72 bytes")
    return valor


class _ConCambios(Entrada):
    """Un PATCH vacío no tiene sentido: al menos un campo."""

    @model_validator(mode="after")
    def _algo_cambia(self) -> Self:
        if not self.model_dump(exclude_none=True):
            raise ValueError("Manda al menos un campo para cambiar")
        return self


class AlumnoNuevo(Entrada):
    correo: Correo
    contrasena: Contrasena
    carrera_id: Id
    matricula: Matricula
    semestre: Semestre
    nombre: Nombre
    apellidos: Apellidos

    _cabe = field_validator("contrasena")(_contrasena_cabe)


class AlumnoCambios(_ConCambios):
    correo: Correo | None = None
    contrasena: Contrasena | None = None
    activo: StrictBool | None = None        # false = baja, true = reactivar
    semestre: Semestre | None = None
    nombre: Nombre | None = None
    apellidos: Apellidos | None = None

    _cabe = field_validator("contrasena")(_contrasena_cabe)

    @model_validator(mode="after")
    def _nombre_completo(self) -> Self:
        # sp_guardar_datos_personales cifra los dos juntos.
        if (self.nombre is None) != (self.apellidos is None):
            raise ValueError("nombre y apellidos van juntos")
        return self


class ProfesorNuevo(Entrada):
    correo: Correo
    contrasena: Contrasena
    centro_academico_id: Id
    num_empleado: NumEmpleado
    nombre: Nombre
    apellidos: Apellidos

    _cabe = field_validator("contrasena")(_contrasena_cabe)


class ProfesorCambios(_ConCambios):
    correo: Correo | None = None
    contrasena: Contrasena | None = None
    activo: StrictBool | None = None
    num_empleado: NumEmpleado | None = None
    nombre: Nombre | None = None
    apellidos: Apellidos | None = None

    _cabe = field_validator("contrasena")(_contrasena_cabe)


class HorarioNuevo(Entrada):
    dia_semana: Annotated[int, Field(ge=1, le=7, strict=True)]   # 1 = lunes
    hora_inicio: time
    hora_fin: time
    aula: Annotated[str, Field(min_length=1, max_length=20, strict=True)] | None = None

    @model_validator(mode="after")
    def _fin_despues(self) -> Self:
        if self.hora_fin <= self.hora_inicio:
            raise ValueError("hora_fin debe ser después de hora_inicio")
        return self


class GrupoNuevo(Entrada):
    materia_id: Id
    periodo_id: Id
    profesor_id: Id                          # asignación del profesor
    clave: ClaveGrupo
    cupo: Cupo
    horarios: Annotated[list[HorarioNuevo], Field(max_length=14)] = []


class GrupoCambios(_ConCambios):
    profesor_id: Id | None = None            # reasignar el grupo a otro profesor
    clave: ClaveGrupo | None = None
    cupo: Cupo | None = None


class AlumnoCreado(Salida):
    alumno_id: int
    usuario_id: int
    centro_academico_id: int


class ProfesorCreado(Salida):
    profesor_id: int
    usuario_id: int
    centro_academico_id: int


class AlumnoAdmin(Salida):
    alumno_id: int
    usuario_id: int
    correo: str
    activo: bool
    carrera_id: int
    carrera: str
    centro_academico_id: int
    semestre: int


class ProfesorAdmin(Salida):
    profesor_id: int
    usuario_id: int
    correo: str
    activo: bool
    centro_academico_id: int
    num_empleado: str
    nombre: str
    apellidos: str


class HorarioDeGrupo(Salida):
    horario_id: int
    dia_semana: int
    hora_inicio: time
    hora_fin: time
    aula: str | None


class GrupoAdmin(Salida):
    grupo_id: int
    materia_id: int
    materia: str
    periodo_id: int
    periodo: str
    profesor_id: int
    profesor: str
    centro_academico_id: int
    clave: str
    cupo: int
    inscritos: int
    horarios: list[HorarioDeGrupo] = []


class Carrera(Salida):
    carrera_id: int
    clave: str
    nombre: str
    centro_academico_id: int


class Periodo(Salida):
    periodo_id: int
    clave: str
    fecha_inicio: date
    fecha_fin: date


class Materia(Salida):
    materia_id: int
    carrera_id: int
    clave: str
    nombre: str
    creditos: int
    semestre_sugerido: int | None
