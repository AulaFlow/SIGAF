"""Rutas de la mensajería (#7): alumno y profesor. El administrador no las usa
(decisión de Ricardo: no lee conversaciones)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from ..dominio.personas import Alumno, Persona, Profesor, Rol
from ..esquemas.base import MAX_BIGINT
from ..esquemas.mensajes import Conversacion, MensajeNuevo, MensajeVisible
from ..seguridad import requiere_rol
from .respuestas import NO_ENCONTRADO, errores
from .servicios import IdRuta, Mensajes

router = APIRouter(prefix="/mensajes", tags=["mensajes"], responses=errores())

Participante = Annotated[Persona, Depends(requiere_rol(Rol.ALUMNO, Rol.PROFESOR))]
AlumnoActual = Annotated[Alumno, Depends(requiere_rol(Rol.ALUMNO))]
ProfesorActual = Annotated[Profesor, Depends(requiere_rol(Rol.PROFESOR))]


@router.get("/conversaciones", response_model=list[Conversacion],
            summary="Mis conversaciones")
def conversaciones(persona: Participante, servicio: Mensajes) -> list[Conversacion]:
    """El chat de cada grupo donde estoy activo o que doy (aunque nadie haya escrito:
    conversacion_id null) y mis directos, con el último mensaje y los no leídos."""
    return servicio.conversaciones(persona)


@router.post("/grupos/{grupo_id}", response_model=Conversacion,
             summary="Abrir el chat de un grupo", responses=errores(NO_ENCONTRADO))
def abrir_grupo(grupo_id: IdRuta, persona: Participante,
                servicio: Mensajes) -> Conversacion:
    """Lo crea la primera vez; después regresa siempre el mismo (único por grupo)."""
    return servicio.abrir_grupo(persona, grupo_id)


@router.post("/directas/profesores/{profesor_id}", response_model=Conversacion,
             summary="Abrir el directo con un profesor", responses=errores(NO_ENCONTRADO))
def directa_con_profesor(profesor_id: IdRuta, alumno: AlumnoActual,
                         servicio: Mensajes) -> Conversacion:
    """Solo con un profesor de un grupo donde estoy activo. Mi id sale del token."""
    return servicio.abrir_directa(alumno, alumno.alumno_id, profesor_id)


@router.post("/directas/alumnos/{alumno_id}", response_model=Conversacion,
             summary="Abrir el directo con un alumno", responses=errores(NO_ENCONTRADO))
def directa_con_alumno(alumno_id: IdRuta, profesor: ProfesorActual,
                       servicio: Mensajes) -> Conversacion:
    """Solo con un alumno activo en alguno de mis grupos. Mi id sale del token."""
    return servicio.abrir_directa(profesor, alumno_id, profesor.profesor_id)


@router.get("/conversaciones/{conversacion_id}/mensajes",
            response_model=list[MensajeVisible], summary="Mensajes de una conversación",
            responses=errores(NO_ENCONTRADO))
def mensajes(conversacion_id: IdRuta, persona: Participante, servicio: Mensajes,
             despues_de: Annotated[int, Query(ge=0, le=MAX_BIGINT)] = 0,
             ) -> list[MensajeVisible]:
    """Los más recientes (hasta 100), del más viejo al más nuevo. Con ?despues_de=<id>
    solo los que llegaron después de ese mensaje (la app lo consulta cada 5 s)."""
    return servicio.mensajes(persona, conversacion_id, despues_de)


@router.post("/conversaciones/{conversacion_id}/mensajes", response_model=MensajeVisible,
             status_code=status.HTTP_201_CREATED, summary="Enviar un mensaje",
             responses=errores(NO_ENCONTRADO))
def enviar(conversacion_id: IdRuta, datos: MensajeNuevo, persona: Participante,
           servicio: Mensajes) -> MensajeVisible:
    """De 1 a 4000 caracteres. La hora la pone la base."""
    return servicio.enviar(persona, conversacion_id, datos)


@router.post("/conversaciones/{conversacion_id}/leido",
             status_code=status.HTTP_204_NO_CONTENT, summary="Marcar como leída",
             responses=errores(NO_ENCONTRADO))
def marcar_leido(conversacion_id: IdRuta, persona: Participante,
                 servicio: Mensajes) -> Response:
    """Pone en cero los no leídos de esta conversación para mí."""
    servicio.marcar_leido(persona, conversacion_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
