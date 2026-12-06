"""Traduce las excepciones de negocio (app/dominio/excepciones.py) a respuestas HTTP.

El dominio no sabe nada de HTTP; aquí se decide el código. Todas las respuestas de
error tienen la misma forma, para que la app las muestre igual:

    {"error": "<código corto y estable>", "mensaje": "<texto para el usuario>"}

- "error" es para el programa de la app (no cambia aunque cambie el texto).
- "mensaje" es para la persona. Nunca lleva SQL, nombres de tablas ni trazas.

Se registra UN solo manejador para SigafError y se busca la traducción recorriendo
la jerarquía de la excepción (su MRO), de la clase más específica a la más general.
Ejemplo: InscripcionDuplicadaError -> RegistroDuplicadoError -> ReglaDeNegocioError:
se usa la primera que esté en la tabla. Si mañana alguien crea una subclase nueva,
hereda el código de su padre sin tocar este archivo.

Los errores de validación de FastAPI (422: tipo equivocado, campo faltante o de más)
también usan esta forma, con "campos" = [{"campo", "motivo"}]. El formato propio de
FastAPI ({"detail": [...]}) regresa en "input" lo que mandó el cliente, contraseña
incluida; aquí nunca se regresa el valor recibido.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .datos.disponibilidad import estado_actual
from .dominio.excepciones import (
    ArchivoMuyGrandeError,
    CalificacionInvalidaError,
    ConfirmacionInciertaError,
    CredencialesInvalidasError,
    DatoInvalidoError,
    DatoNoEnCopiaError,
    EntregaFueraDeTiempoError,
    FinalValidadaError,
    FragmentoNoDisponibleError,
    InscripcionDuplicadaError,
    NoEncontradoError,
    PermisoDenegadoError,
    RegistroDuplicadoError,
    ReglaDeNegocioError,
    ServicioNoDisponibleError,
    SigafError,
    TipoDeArchivoNoPermitidoError,
)

log = logging.getLogger("sigaf.api")

MENSAJE_INTERNO = "Ocurrió un error inesperado; intenta de nuevo más tarde"
MENSAJE_NO_DISPONIBLE = "El servicio no está disponible por el momento; intenta más tarde"
MENSAJE_VALIDACION = "Los datos enviados no son válidos; revisa los campos marcados"


@dataclass(frozen=True)
class Traduccion:
    estado: int
    error: str
    mensaje_fijo: str | None = None   # None: se usa el mensaje de la excepción
    # Encabezados extra de la respuesta. Vacío para casi todas; el 401 del login
    # manda WWW-Authenticate como pide HTTP (#11). Tupla y no dict: Traduccion es frozen.
    encabezados: tuple[tuple[str, str], ...] = ()


TRADUCCIONES: dict[type[SigafError], Traduccion] = {
    # Mismo 401 para correo inexistente, contraseña mala o cuenta inactiva (#11).
    CredencialesInvalidasError: Traduccion(status.HTTP_401_UNAUTHORIZED, "credenciales_invalidas",
                                           encabezados=(("WWW-Authenticate", "Bearer"),)),
    NoEncontradoError: Traduccion(status.HTTP_404_NOT_FOUND, "no_encontrado"),
    PermisoDenegadoError: Traduccion(status.HTTP_403_FORBIDDEN, "permiso_denegado"),
    EntregaFueraDeTiempoError: Traduccion(status.HTTP_409_CONFLICT, "entrega_fuera_de_tiempo"),
    FinalValidadaError: Traduccion(status.HTTP_409_CONFLICT, "final_validada"),
    InscripcionDuplicadaError: Traduccion(status.HTTP_409_CONFLICT, "inscripcion_duplicada"),
    RegistroDuplicadoError: Traduccion(status.HTTP_409_CONFLICT, "registro_duplicado"),
    ReglaDeNegocioError: Traduccion(status.HTTP_409_CONFLICT, "regla_de_negocio"),
    CalificacionInvalidaError: Traduccion(422, "calificacion_invalida"),
    # Subida de archivos (#29): 413 muy grande y 415 tipo no permitido, como pide HTTP.
    ArchivoMuyGrandeError: Traduccion(status.HTTP_413_CONTENT_TOO_LARGE, "archivo_muy_grande"),
    TipoDeArchivoNoPermitidoError: Traduccion(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                                              "tipo_de_archivo_no_permitido"),
    DatoInvalidoError: Traduccion(422, "dato_invalido"),
    # D20: el mensaje dice qué fragmento no responde y qué pasó con la petición; es
    # lo que la app le muestra a la persona (no trae hosts ni SQL).
    DatoNoEnCopiaError: Traduccion(status.HTTP_503_SERVICE_UNAVAILABLE, "dato_no_en_copia"),
    ConfirmacionInciertaError: Traduccion(status.HTTP_503_SERVICE_UNAVAILABLE,
                                          "confirmacion_pendiente"),
    FragmentoNoDisponibleError: Traduccion(status.HTTP_503_SERVICE_UNAVAILABLE,
                                           "fragmento_no_disponible"),
    # El mensaje original dice qué base falló (detalle interno): se manda uno fijo.
    ServicioNoDisponibleError: Traduccion(status.HTTP_503_SERVICE_UNAVAILABLE,
                                          "servicio_no_disponible", MENSAJE_NO_DISPONIBLE),
    # Un SigafError "a secas" no debería lanzarse nunca: se trata como error interno.
    SigafError: Traduccion(status.HTTP_500_INTERNAL_SERVER_ERROR, "error_interno",
                           MENSAJE_INTERNO),
}


def traduccion_de(error: SigafError) -> Traduccion:
    # Siempre encuentra una: SigafError está en la MRO de toda excepción de negocio.
    return next(TRADUCCIONES[clase] for clase in type(error).__mro__ if clase in TRADUCCIONES)


def cuerpo(error: str, mensaje: str) -> dict[str, str]:
    return {"error": error, "mensaje": mensaje}


def segun_la_copia(error: SigafError) -> SigafError:
    """D20: si esta petición leyó de la copia de un fragmento y "no se encontró", no
    es 404: el dato podría existir en el fragmento caído y ser más nuevo que la copia."""
    estado = estado_actual()
    if isinstance(error, NoEncontradoError) and estado is not None and estado.copias:
        return DatoNoEnCopiaError(", ".join(sorted(estado.copias)))
    return error


async def manejar_error_de_negocio(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, SigafError):   # solo se registra para SigafError
        return await manejar_error_inesperado(request, exc)
    exc = segun_la_copia(exc)
    t = traduccion_de(exc)
    if t.estado >= 500:
        # Al log va el tipo y el texto original (para depurar); al cliente, no.
        log.warning("%s %s -> %s: %s", request.method, request.url.path,
                    type(exc).__name__, exc.mensaje)
    return JSONResponse(status_code=t.estado,
                        content=cuerpo(t.error, t.mensaje_fijo or exc.mensaje),
                        headers=dict(t.encabezados) or None)


def campos_invalidos(exc: RequestValidationError) -> list[dict[str, str]]:
    """Solo dónde falló y por qué. Se descartan "input" y "ctx" (traen lo que mandó
    el cliente) y el prefijo "body" de la ubicación, que no le dice nada a la app."""
    campos = []
    for detalle in exc.errors():
        ubicacion = [str(parte) for parte in detalle.get("loc", ()) if parte != "body"]
        campos.append({"campo": ".".join(ubicacion) or "cuerpo",
                       "motivo": str(detalle.get("msg", "Valor inválido"))})
    return campos


async def manejar_validacion(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):   # solo se registra para ese tipo
        return await manejar_error_inesperado(request, exc)
    return JSONResponse(status_code=422,
                        content={**cuerpo("dato_invalido", MENSAJE_VALIDACION),
                                 "campos": campos_invalidos(exc)})


async def manejar_error_inesperado(request: Request, exc: Exception) -> JSONResponse:
    """Cualquier otra excepción (bug, base caída, permiso de la base...): 500 genérico.

    La traza completa solo queda en el log del servidor.
    """
    log.error("Error no controlado en %s %s", request.method, request.url.path,
              exc_info=(type(exc), exc, exc.__traceback__))
    return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        content=cuerpo("error_interno", MENSAJE_INTERNO))


def registrar_manejadores(app: FastAPI) -> None:
    app.add_exception_handler(SigafError, manejar_error_de_negocio)
    app.add_exception_handler(RequestValidationError, manejar_validacion)
    app.add_exception_handler(Exception, manejar_error_inesperado)
