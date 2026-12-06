"""Rutas del administrador (issue #7, Ricardo; CRUD de M09 en el #62).

El administrador no tiene centro: el servicio averigua el fragmento del grupo o del
alumno antes de operar (ver ServicioAdministrador._ubicar).

CRUD (#62): alumnos, profesores y grupos (con horario y asignación de profesor).
Carreras, materias y periodos solo se listan: la API no tiene permiso de escritura en
los catálogos. "Eliminar" = PATCH con activo: false (la API no borra nada).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from ..dependencias import BD
from ..dominio.personas import Administrador, Rol
from ..esquemas.administrador import (
    AlumnoAdmin,
    AlumnoCambios,
    AlumnoCreado,
    AlumnoNuevo,
    Carrera,
    DatosDeAlumno,
    GrupoAdmin,
    GrupoCambios,
    GrupoNuevo,
    HorarioDeGrupo,
    HorarioNuevo,
    Materia,
    Periodo,
    ProfesorAdmin,
    ProfesorCambios,
    ProfesorCreado,
    ProfesorNuevo,
)
from ..esquemas.base import MAX_BIGINT
from ..esquemas.inscripciones import InscripcionCreada, InscripcionPorAdmin
from ..seguridad import requiere_rol
from ..servicios.administrador import ServicioAdministrador
from .respuestas import CONFLICTO, NO_ENCONTRADO, errores
from .servicios import IdRuta

router = APIRouter(prefix="/admin", tags=["administrador"], responses=errores())

AdminActual = Annotated[Administrador, Depends(requiere_rol(Rol.ADMINISTRADOR))]


def servicio_administrador(bd: BD) -> ServicioAdministrador:
    return ServicioAdministrador(bd)


Administracion = Annotated[ServicioAdministrador, Depends(servicio_administrador)]


@router.post("/inscripciones", response_model=InscripcionCreada,
             status_code=status.HTTP_201_CREATED, summary="Inscribir a un alumno",
             responses=errores(NO_ENCONTRADO, CONFLICTO))
def inscribir(datos: InscripcionPorAdmin, admin: AdminActual,
              servicio: Administracion) -> InscripcionCreada:
    """Inscribe a cualquier alumno en un grupo de su carrera (alumno_id y grupo_id en el body)."""
    return servicio.inscribir(admin, datos)


@router.get("/alumnos/{alumno_id}/datos", response_model=DatosDeAlumno,
            summary="Datos personales de un alumno", responses=errores(NO_ENCONTRADO))
def datos_alumno(alumno_id: IdRuta, admin: AdminActual,
                 servicio: Administracion) -> DatosDeAlumno:
    """Nombre y apellidos descifrados por la base (fn_datos_alumno)."""
    return servicio.datos_alumno(admin, alumno_id)


# ------------------------------------------------- CRUD de administración (#62, M09)

# Filtros opcionales en la URL (?carrera_id=3&activo=true) y paginación por id:
# ?desde=<último id que recibiste>&limite=50.
Filtro = Annotated[int | None, Query(gt=0, le=MAX_BIGINT)]
Activo = Annotated[bool | None, Query(description="true = activos, false = dados de baja")]
Desde = Annotated[int, Query(ge=0, le=MAX_BIGINT, description="Regresa ids mayores a este")]
Limite = Annotated[int, Query(ge=1, le=200)]


@router.get("/carreras", response_model=list[Carrera], summary="Carreras (catálogo)")
def carreras(admin: AdminActual, servicio: Administracion) -> list[Carrera]:
    return servicio.carreras(admin)


@router.get("/periodos", response_model=list[Periodo], summary="Periodos (catálogo)")
def periodos(admin: AdminActual, servicio: Administracion) -> list[Periodo]:
    return servicio.periodos(admin)


@router.get("/materias", response_model=list[Materia], summary="Materias (catálogo)")
def materias(admin: AdminActual, servicio: Administracion,
             carrera_id: Filtro = None) -> list[Materia]:
    return servicio.materias(admin, carrera_id)


@router.post("/alumnos", response_model=AlumnoCreado, status_code=status.HTTP_201_CREATED,
             summary="Dar de alta un alumno", responses=errores(NO_ENCONTRADO, CONFLICTO))
def crear_alumno(datos: AlumnoNuevo, admin: AdminActual,
                 servicio: Administracion) -> AlumnoCreado:
    """Crea su usuario en los dos fragmentos (2PC) y el alumno en el de su carrera."""
    return servicio.crear_alumno(admin, datos)


@router.get("/alumnos", response_model=list[AlumnoAdmin], summary="Alumnos")
def alumnos(admin: AdminActual, servicio: Administracion, carrera_id: Filtro = None,
            activo: Activo = None, desde: Desde = 0, limite: Limite = 50) -> list[AlumnoAdmin]:
    return servicio.alumnos(admin, carrera_id, activo, desde, limite)


@router.get("/alumnos/{alumno_id}", response_model=AlumnoAdmin, summary="Un alumno",
            responses=errores(NO_ENCONTRADO))
def alumno(alumno_id: IdRuta, admin: AdminActual, servicio: Administracion) -> AlumnoAdmin:
    return servicio.alumno(admin, alumno_id)


@router.patch("/alumnos/{alumno_id}", response_model=AlumnoAdmin,
              summary="Editar, dar de baja o reactivar un alumno",
              responses=errores(NO_ENCONTRADO, CONFLICTO))
def cambiar_alumno(alumno_id: IdRuta, cambios: AlumnoCambios, admin: AdminActual,
                   servicio: Administracion) -> AlumnoAdmin:
    """Solo cambia lo que mandes. activo: false = baja (no se borra nada)."""
    return servicio.cambiar_alumno(admin, alumno_id, cambios)


@router.post("/profesores", response_model=ProfesorCreado, status_code=status.HTTP_201_CREATED,
             summary="Dar de alta un profesor", responses=errores(NO_ENCONTRADO, CONFLICTO))
def crear_profesor(datos: ProfesorNuevo, admin: AdminActual,
                   servicio: Administracion) -> ProfesorCreado:
    """Crea su usuario en los dos fragmentos (2PC) y el profesor en el de su centro."""
    return servicio.crear_profesor(admin, datos)


@router.get("/profesores", response_model=list[ProfesorAdmin], summary="Profesores")
def profesores(admin: AdminActual, servicio: Administracion, centro_academico_id: Filtro = None,
               activo: Activo = None, desde: Desde = 0,
               limite: Limite = 50) -> list[ProfesorAdmin]:
    return servicio.profesores(admin, centro_academico_id, activo, desde, limite)


@router.get("/profesores/{profesor_id}", response_model=ProfesorAdmin, summary="Un profesor",
            responses=errores(NO_ENCONTRADO))
def profesor(profesor_id: IdRuta, admin: AdminActual,
             servicio: Administracion) -> ProfesorAdmin:
    return servicio.profesor(admin, profesor_id)


@router.patch("/profesores/{profesor_id}", response_model=ProfesorAdmin,
              summary="Editar, dar de baja o reactivar un profesor",
              responses=errores(NO_ENCONTRADO, CONFLICTO))
def cambiar_profesor(profesor_id: IdRuta, cambios: ProfesorCambios, admin: AdminActual,
                     servicio: Administracion) -> ProfesorAdmin:
    return servicio.cambiar_profesor(admin, profesor_id, cambios)


@router.post("/grupos", response_model=GrupoAdmin, status_code=status.HTTP_201_CREATED,
             summary="Abrir un grupo (con profesor y horario)",
             responses=errores(NO_ENCONTRADO, CONFLICTO))
def crear_grupo(datos: GrupoNuevo, admin: AdminActual, servicio: Administracion) -> GrupoAdmin:
    """El grupo va al fragmento de su materia; el profesor tiene que ser de ese fragmento."""
    return servicio.crear_grupo(admin, datos)


@router.get("/grupos", response_model=list[GrupoAdmin], summary="Grupos")
def grupos(admin: AdminActual, servicio: Administracion, periodo_id: Filtro = None,
           materia_id: Filtro = None, profesor_id: Filtro = None, desde: Desde = 0,
           limite: Limite = 50) -> list[GrupoAdmin]:
    """Sin horarios (para eso, GET /admin/grupos/{id})."""
    return servicio.grupos(admin, periodo_id, materia_id, profesor_id, desde, limite)


@router.get("/grupos/{grupo_id}", response_model=GrupoAdmin, summary="Un grupo con su horario",
            responses=errores(NO_ENCONTRADO))
def grupo(grupo_id: IdRuta, admin: AdminActual, servicio: Administracion) -> GrupoAdmin:
    return servicio.grupo(admin, grupo_id)


@router.patch("/grupos/{grupo_id}", response_model=GrupoAdmin,
              summary="Cambiar profesor, clave o cupo de un grupo",
              responses=errores(NO_ENCONTRADO, CONFLICTO))
def cambiar_grupo(grupo_id: IdRuta, cambios: GrupoCambios, admin: AdminActual,
                  servicio: Administracion) -> GrupoAdmin:
    """El cupo no puede quedar por debajo de los inscritos (409)."""
    return servicio.cambiar_grupo(admin, grupo_id, cambios)


@router.post("/grupos/{grupo_id}/horarios", response_model=HorarioDeGrupo,
             status_code=status.HTTP_201_CREATED, summary="Agregar un horario a un grupo",
             responses=errores(NO_ENCONTRADO, CONFLICTO))
def agregar_horario(grupo_id: IdRuta, horario: HorarioNuevo, admin: AdminActual,
                    servicio: Administracion) -> HorarioDeGrupo:
    """409 si choca con otro grupo del profesor o de un alumno inscrito (db/18)."""
    return servicio.agregar_horario(admin, grupo_id, horario)
