"""Inicio de sesión (issue #11). Es la única ruta que no pide token."""

from __future__ import annotations

from fastapi import APIRouter, Request

from ..esquemas.auth import Login, Token
from ..esquemas.errores import ErrorDeValidacion
from .respuestas import CREDENCIALES
from .servicios import Autenticacion

router = APIRouter(prefix="/auth", tags=["auth"])

FORMATO_INVALIDO = {422: {"description": "Correo o contraseña con formato inválido",
                          "model": ErrorDeValidacion}}


@router.post("/login", response_model=Token, summary="Iniciar sesión",
             responses={**CREDENCIALES, **FORMATO_INVALIDO})
def login(datos: Login, request: Request, servicio: Autenticacion) -> Token:
    """Correo y contraseña -> token JWT para mandar en `Authorization: Bearer <token>`.

    Cualquier fallo (correo que no existe, contraseña mala, cuenta inactiva) responde
    el mismo 401. Cada intento, bueno o malo, queda en la bitácora de accesos.
    """
    # IP del cliente. Por HTTPS llega a través del HAProxy de "https" (D14): uvicorn
    # toma la IP del X-Forwarded-For solo si viene de ese HAProxy (FORWARDED_ALLOW_IPS
    # en docker-compose.yml); si alguien entra directo al 8000, es la IP de conexión.
    ip = request.client.host if request.client else None
    sesion = servicio.iniciar_sesion(datos.correo, datos.contrasena, ip)
    return Token(access_token=sesion.token, expira_en=sesion.expira_en, rol=sesion.persona.rol)
