"""Rutas de los avisos (#76): el administrador publica generales, el profesor publica
en sus grupos y los tres roles leen los suyos. No se editan, no se borran y no hay
estado de leído (decisiones de Ricardo, 2026-12-01)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from ..dominio.personas import Administrador, Persona, Profesor, Rol
from ..esquemas.avisos import Aviso, AvisoNuevo
from ..seguridad import requiere_rol
from .respuestas import NO_ENCONTRADO, errores
from .servicios import Avisos, IdRuta

router = APIRouter(prefix="/avisos", tags=["avisos"], responses=errores())

Lector = Annotated[Persona, Depends(requiere_rol(Rol.ALUMNO, Rol.PROFESOR,
                                                 Rol.ADMINISTRADOR))]
ProfesorActual = Annotated[Profesor, Depends(requiere_rol(Rol.PROFESOR))]
AdminActual = Annotated[Administrador, Depends(requiere_rol(Rol.ADMINISTRADOR))]


@router.get("", response_model=list[Aviso], summary="Mis avisos")
def avisos(persona: Lector, servicio: Avisos) -> list[Aviso]:
    """Los 20 más recientes, del más nuevo al más viejo. Alumno: generales y de los grupos
    donde está activo. Profesor: generales y de sus grupos. Administrador: todos."""
    return servicio.avisos(persona)


@router.post("/generales", response_model=Aviso, status_code=status.HTTP_201_CREATED,
             summary="Publicar un aviso general")
def publicar_general(datos: AvisoNuevo, admin: AdminActual, servicio: Avisos) -> Aviso:
    """Para todos los centros: se guarda en los dos fragmentos o en ninguno."""
    return servicio.publicar_general(admin, datos)


@router.post("/grupos/{grupo_id}", response_model=Aviso,
             status_code=status.HTTP_201_CREATED, summary="Publicar un aviso en mi grupo",
             responses=errores(NO_ENCONTRADO))
def publicar_en_grupo(grupo_id: IdRuta, datos: AvisoNuevo, profesor: ProfesorActual,
                      servicio: Avisos) -> Aviso:
    """Solo en un grupo que doy (mi id sale del token). La hora la pone la base."""
    return servicio.publicar_en_grupo(profesor, grupo_id, datos)
