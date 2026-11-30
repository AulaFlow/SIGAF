"""Rutas del alumno. Todo es sobre SUS datos: el alumno_id sale del token."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from ..dominio.personas import Alumno, Rol
from ..esquemas.alumno import (
    EntregaDelAlumno,
    MateriaBoleta,
    MateriaInscrita,
    MisDatos,
    Pendiente,
    PerfilDeProfesor,
    SituacionAcademica,
    TareaDelAlumno,
)
from ..esquemas.asistencias import AsistenciaDelAlumno
from ..esquemas.entregas import EntregaNueva, EntregaRegistrada
from ..esquemas.estadisticas import ActividadDelAlumno
from ..esquemas.inscripciones import InscripcionCreada, InscripcionNueva
from ..seguridad import requiere_rol
from .respuestas import CONFLICTO, NO_ENCONTRADO, SIN_ANALITICA, errores
from .servicios import Alumnos, Estadisticas, IdRuta, Inscripciones

router = APIRouter(prefix="/alumno", tags=["alumno"], responses=errores())

AlumnoActual = Annotated[Alumno, Depends(requiere_rol(Rol.ALUMNO))]


@router.get("/datos", response_model=MisDatos, summary="Mis datos personales",
            responses=errores(NO_ENCONTRADO))
def mis_datos(alumno: AlumnoActual, servicio: Alumnos) -> MisDatos:
    """Nombre y apellidos del alumno, descifrados en la base solo para él."""
    return servicio.mis_datos(alumno)


@router.get("/boleta", response_model=list[MateriaBoleta], summary="Mi boleta")
def boleta(alumno: AlumnoActual, servicio: Alumnos) -> list[MateriaBoleta]:
    """Materias inscritas con sus parciales, promedio y final."""
    return servicio.boleta(alumno)


@router.get("/pendientes", response_model=list[Pendiente], summary="Mis tareas pendientes")
def pendientes(alumno: AlumnoActual, servicio: Alumnos) -> list[Pendiente]:
    """Tareas sin entregar que todavía aceptan entrega (a tiempo o como tardía)."""
    return servicio.pendientes(alumno)


@router.get("/tareas/{tarea_id}", response_model=TareaDelAlumno, summary="Una de mis tareas",
            responses=errores(NO_ENCONTRADO))
def tarea(tarea_id: IdRuta, alumno: AlumnoActual, servicio: Alumnos) -> TareaDelAlumno:
    """Descripción completa de la tarea y, si ya la entregó, su entrega y calificación."""
    return servicio.tarea(alumno, tarea_id)


@router.get("/entregas", response_model=list[EntregaDelAlumno], summary="Mis entregas")
def mis_entregas(alumno: AlumnoActual, servicio: Alumnos) -> list[EntregaDelAlumno]:
    """Tareas que ya entregué, con su estado y calificación (de la más reciente)."""
    return servicio.mis_entregas(alumno)


@router.get("/asistencias", response_model=list[AsistenciaDelAlumno], summary="Mis asistencias")
def mis_asistencias(alumno: AlumnoActual, servicio: Alumnos) -> list[AsistenciaDelAlumno]:
    """Cada día registrado por materia y el porcentaje de asistencia de esa materia."""
    return servicio.mis_asistencias(alumno)


@router.get("/materias", response_model=list[MateriaInscrita], summary="Mis materias")
def mis_materias(alumno: AlumnoActual, servicio: Alumnos) -> list[MateriaInscrita]:
    """Materias inscritas del alumno, con el profe que la imparte y su horario."""
    return servicio.mis_materias(alumno)


@router.get("/profesores/{profesor_id}", response_model=PerfilDeProfesor,
            summary="Perfil de uno de mis profes", responses=errores(NO_ENCONTRADO))
def perfil_de_profesor(profesor_id: IdRuta, alumno: AlumnoActual,
                       servicio: Alumnos) -> PerfilDeProfesor:
    """Nombre, correo, centro y las materias que llevo con él. Solo de profes que me dan
    clase (404 si no). tiene_foto es false por ahora: la app muestra sus iniciales."""
    return servicio.perfil_de_profesor(alumno, profesor_id)


@router.get("/situacion", response_model=SituacionAcademica, summary="Mi situación académica",
            responses=errores(NO_ENCONTRADO))
def situacion(alumno: AlumnoActual, servicio: Alumnos) -> SituacionAcademica:
    """Materias aprobadas y reprobadas, créditos y promedio general."""
    return servicio.situacion(alumno)


@router.post("/tareas/{tarea_id}/entregas", response_model=EntregaRegistrada,
             status_code=status.HTTP_201_CREATED, summary="Entregar una tarea",
             responses=errores(NO_ENCONTRADO, CONFLICTO))
def entregar(tarea_id: IdRuta, datos: EntregaNueva, alumno: AlumnoActual,
             servicio: Alumnos) -> EntregaRegistrada:
    """La fecha la pone la base. Pasado el margen de la tarea se rechaza (409)."""
    return servicio.entregar(alumno, tarea_id, datos)


@router.post("/inscripciones", response_model=InscripcionCreada,
             status_code=status.HTTP_201_CREATED, summary="Inscribirme a un grupo",
             responses=errores(NO_ENCONTRADO, CONFLICTO))
def inscribirme(datos: InscripcionNueva, alumno: AlumnoActual,
                servicio: Inscripciones) -> InscripcionCreada:
    """El alumno solo se inscribe a sí mismo; el grupo va en el body."""
    return servicio.inscribir(alumno, datos.grupo_id)


@router.get("/actividad", response_model=list[ActividadDelAlumno], summary="Mi actividad",
            responses=errores(SIN_ANALITICA))
def mi_actividad(alumno: AlumnoActual, servicio: Estadisticas) -> list[ActividadDelAlumno]:
    """Entregas a tiempo, tardías, no entregadas y faltas por periodo (desde MongoDB;
    puede ir un poco atrás de PostgreSQL: ver actualizado_en)."""
    return servicio.mi_actividad(alumno)
