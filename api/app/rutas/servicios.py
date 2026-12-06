"""Fábricas de servicios para las rutas. En las pruebas se reemplazan con
app.dependency_overrides para no necesitar base de datos."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi import Path as RutaParam

from ..dependencias import BD, Estadisticas
from ..esquemas.base import MAX_BIGINT
from ..servicios.alumno import ServicioAlumno
from ..servicios.autenticacion import ServicioAutenticacion
from ..servicios.avisos import ServicioAvisos
from ..servicios.examenes import ServicioExamenes
from ..servicios.inscripciones import ServicioInscripciones
from ..servicios.mensajes import ServicioMensajes
from ..servicios.profesor import ServicioProfesor


def servicio_alumno(bd: BD, request: Request) -> ServicioAlumno:
    return ServicioAlumno(bd, request.app.state.almacen)    # archivos de entregas (#29)


def servicio_profesor(bd: BD, request: Request) -> ServicioProfesor:
    return ServicioProfesor(bd, request.app.state.almacen)


def servicio_examenes(bd: BD) -> ServicioExamenes:
    return ServicioExamenes(bd)


def servicio_mensajes(bd: BD) -> ServicioMensajes:
    return ServicioMensajes(bd)


def servicio_avisos(bd: BD) -> ServicioAvisos:
    return ServicioAvisos(bd)


def servicio_inscripciones(bd: BD) -> ServicioInscripciones:
    return ServicioInscripciones(bd)


def servicio_autenticacion(bd: BD, request: Request) -> ServicioAutenticacion:
    return ServicioAutenticacion(bd, request.app.state.config)   # la llave del JWT (#11)


Alumnos = Annotated[ServicioAlumno, Depends(servicio_alumno)]
Autenticacion = Annotated[ServicioAutenticacion, Depends(servicio_autenticacion)]
Avisos = Annotated[ServicioAvisos, Depends(servicio_avisos)]
Examenes = Annotated[ServicioExamenes, Depends(servicio_examenes)]
Profesores = Annotated[ServicioProfesor, Depends(servicio_profesor)]
Inscripciones = Annotated[ServicioInscripciones, Depends(servicio_inscripciones)]
Mensajes = Annotated[ServicioMensajes, Depends(servicio_mensajes)]
__all__ = ["Alumnos", "Autenticacion", "Avisos", "Estadisticas", "Examenes", "IdRuta",
           "Inscripciones", "Mensajes", "Profesores"]

# Id en la URL: entero positivo que cabe en BIGINT (FastAPI convierte el texto).
IdRuta = Annotated[int, RutaParam(gt=0, le=MAX_BIGINT)]
