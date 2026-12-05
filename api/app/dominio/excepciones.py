"""Excepciones de negocio de SIGAF.

No saben nada de HTTP: la capa de rutas decide qué código responder.
Así el dominio se puede probar y reutilizar sin FastAPI.
"""

from __future__ import annotations


class SigafError(Exception):
    """Base de todos los errores de negocio de SIGAF."""

    def __init__(self, mensaje: str) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje


class NoEncontradoError(SigafError):
    """El registro pedido no existe (o no le pertenece al usuario)."""


class PermisoDenegadoError(SigafError):
    """El usuario autenticado no puede hacer esta operación."""


class ReglaDeNegocioError(SigafError):
    """La base rechazó la operación por una regla (RAISE ... P0001)."""


class RegistroDuplicadoError(ReglaDeNegocioError):
    """Se violó una restricción UNIQUE."""


class InscripcionDuplicadaError(RegistroDuplicadoError):
    """El alumno ya está inscrito en esa materia en el periodo."""


class FinalValidadaError(ReglaDeNegocioError):
    """Se intentó corregir una calificación final que el profesor ya validó."""


class EntregaFueraDeTiempoError(ReglaDeNegocioError):
    """La entrega llegó después de fecha_limite + margen_tardia (SQLSTATE SG001)."""


class DatoInvalidoError(SigafError, ValueError):
    """Un valor no es válido. También es ValueError: si se lanza dentro de un
    validador de Pydantic, FastAPI responde 422 con el mensaje."""


class CalificacionInvalidaError(DatoInvalidoError):
    """La calificación está fuera de 0 a 10 o no es válida."""


class ArchivoMuyGrandeError(SigafError):
    """El archivo de una entrega pasa del máximo (50 MB, igual que el CHECK de entrega)."""


class TipoDeArchivoNoPermitidoError(SigafError):
    """El contenido del archivo no es JPEG, PNG ni PDF (se revisan sus primeros bytes)."""


class ServicioNoDisponibleError(SigafError):
    """Una base de la que depende la operación no responde (p. ej. MongoDB)."""


class FragmentoNoDisponibleError(ServicioNoDisponibleError):
    """Un fragmento de PostgreSQL no responde (D20, issue #27).

    Escrituras: siempre este error; nunca se escribe en la copia ni se guarda
    para después (CP). Lecturas: solo si tampoco hay copia de ese fragmento.
    """

    def __init__(self, fragmento: str, escritura: bool) -> None:
        if escritura:
            mensaje = f"El fragmento {fragmento} no está disponible; no se puede escribir"
        else:
            mensaje = f"El fragmento {fragmento} no está disponible y su copia tampoco responde"
        super().__init__(mensaje)
        self.fragmento = fragmento


class ConfirmacionInciertaError(ServicioNoDisponibleError):
    """Se cortó la conexión justo al confirmar un 2PC en el primer fragmento (D20).

    No se sabe todavía si quedó guardado: recuperar_2pc() lo deja igual en todos
    los fragmentos (guardado en todos o en ninguno) en cuanto vuelva la conexión.
    """

    def __init__(self) -> None:
        super().__init__("Se perdió la conexión al guardar el cambio. En cuanto vuelva "
                         "queda guardado en los dos fragmentos o en ninguno; revisa "
                         "antes de repetirlo")


class DatoNoEnCopiaError(FragmentoNoDisponibleError):
    """Se leyó de la copia porque el fragmento no responde, y el dato no estaba.

    No es 404: el dato podría existir en el fragmento y ser más nuevo que la copia.
    """

    def __init__(self, fragmento: str) -> None:
        SigafError.__init__(
            self, f"El fragmento {fragmento} no está disponible y el dato no está en la copia")
        self.fragmento = fragmento


class CredencialesInvalidasError(SigafError):
    """Correo o contraseña incorrectos (issue #11).

    Es UNA sola excepción para todos los casos (correo que no existe, contraseña mala,
    cuenta inactiva o hash dañado): el cliente no debe poder distinguirlos.
    El motivo real solo queda en la bitácora de accesos.
    """
