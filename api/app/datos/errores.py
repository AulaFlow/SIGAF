"""Traduce los errores de PostgreSQL a excepciones de negocio de SIGAF.

Se decide por SQLSTATE (el código estándar del error), no por el texto.
Lo que no se reconoce devuelve None y el llamador lo deja pasar tal cual:
un error inesperado debe verse como 500, no disfrazarse de error de negocio.
"""

from __future__ import annotations

import psycopg

from ..dominio.excepciones import (
    CalificacionInvalidaError,
    DatoInvalidoError,
    EntregaFueraDeTiempoError,
    InscripcionDuplicadaError,
    NoEncontradoError,
    RegistroDuplicadoError,
    ReglaDeNegocioError,
    ServicioNoDisponibleError,
    SigafError,
)

SQLSTATE_ENTREGA_FUERA_DE_TIEMPO = "SG001"   # propio, lo lanza trg_estado_entrega (db/07)
SQLSTATE_REGLA = "P0001"                     # RAISE EXCEPTION genérico
SQLSTATE_NO_ENCONTRADO = "P0002"
SQLSTATE_UNICO = "23505"                     # unique_violation
SQLSTATE_LLAVE_FORANEA = "23503"             # foreign_key_violation (#62)
SQLSTATE_CHECK = "23514"                     # check_violation
# Se cortó la conexión, el servidor se está apagando o la sentencia pasó de
# statement_timeout (p. ej. el fragmento se cayó o la VPN se cortó a media consulta,
# D20): 08xxx = connection_exception, 57P0x = admin/crash shutdown, 57014 = cancelada.
PREFIJOS_SIN_CONEXION = ("08", "57P01", "57P02", "57P03", "57014")


def _sqlstate(error: psycopg.Error) -> str | None:
    # psycopg 3.3 no tiene subclase para SG001: llega como DatabaseError y el
    # código está en e.sqlstate o en e.diag.sqlstate.
    return error.sqlstate or error.diag.sqlstate


def traducir_error_bd(error: psycopg.Error) -> SigafError | None:
    estado = _sqlstate(error)
    if isinstance(error, psycopg.OperationalError) and (
            estado is None or estado.startswith(PREFIJOS_SIN_CONEXION)):
        return ServicioNoDisponibleError("Se perdió la conexión con la base de datos")
    mensaje = error.diag.message_primary or "La base de datos rechazó la operación"
    restriccion = error.diag.constraint_name or ""
    tabla = error.diag.table_name or ""

    if estado == SQLSTATE_ENTREGA_FUERA_DE_TIEMPO:
        return EntregaFueraDeTiempoError(mensaje)
    if estado == SQLSTATE_NO_ENCONTRADO:
        return NoEncontradoError(mensaje)
    if estado == SQLSTATE_UNICO:
        if tabla == "inscripcion":
            return InscripcionDuplicadaError("El alumno ya está inscrito en ese grupo")
        return RegistroDuplicadoError("Ya existe un registro igual")
    if estado == SQLSTATE_LLAVE_FORANEA:
        # P. ej. un grupo con un profesor que no existe o vive en otro fragmento (#62).
        return NoEncontradoError("Un registro relacionado no existe (revisa los ids)")
    if estado == SQLSTATE_CHECK:
        if "calificacion" in restriccion:
            return CalificacionInvalidaError("La calificación debe estar entre 0 y 10")
        # Sin el nombre de la restricción: es un detalle interno del esquema.
        return DatoInvalidoError("Un valor no cumple las reglas de la base")
    if estado == SQLSTATE_REGLA:
        # sp_inscribir_alumno usa P0001 para varios casos; el duplicado se
        # reconoce por su mensaje. (Mejora futura: un SQLSTATE propio, como SG001.)
        if "ya está inscrito" in mensaje:
            return InscripcionDuplicadaError(mensaje)
        return ReglaDeNegocioError(mensaje)
    return None
