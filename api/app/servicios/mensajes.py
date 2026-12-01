"""Casos de uso de la mensajería (#7, db/12). Ver las decisiones en esquemas/mensajes.py.

Todo se revisa contra la base en cada petición: si el alumno se da de baja del grupo,
deja de ver ese chat y el directo con ese profesor (si no comparten otro grupo).
"""

from __future__ import annotations

from ..datos.postgres import BaseDeDatos
from ..dominio.excepciones import NoEncontradoError
from ..dominio.personas import Alumno, Persona, Profesor
from ..esquemas.mensajes import MAX_MENSAJES, Conversacion, MensajeNuevo, MensajeVisible
from ..repositorios.mensajes import RepositorioMensajes

CONVERSACION_AJENA = "La conversación no existe o no es tuya"
GRUPO_AJENO = "El grupo no existe o no es tuyo"
SIN_GRUPO_EN_COMUN = "No existe o no comparten un grupo activo"
COMPANERO = "Compañero"
ALUMNO = "Alumno"
YO = "Tú"


def _quien(persona: Persona) -> dict[str, int | None]:
    """Parámetros del SQL: el usuario, y el alumno_id o el profesor_id (el otro, None)."""
    return {
        "yo": persona.usuario_id,
        "alumno": persona.alumno_id if isinstance(persona, Alumno) else None,
        "profesor": persona.profesor_id if isinstance(persona, Profesor) else None,
    }


class ServicioMensajes:
    def __init__(self, bd: BaseDeDatos) -> None:
        self._bd = bd

    def conversaciones(self, persona: Persona) -> list[Conversacion]:
        """Primero el chat de cada uno de mis grupos (exista o no), luego los directos."""
        quien = _quien(persona)
        with self._bd.transaccion(persona) as cur:
            repo = RepositorioMensajes(cur)
            grupos = repo.chats_de_grupo(quien)
            directas = repo.directas(quien)
            nombres = (repo.nombres_de_mis_alumnos(persona.profesor_id)
                       if isinstance(persona, Profesor) and directas else {})
        lista = [Conversacion(tipo="grupo", titulo=f"{g['materia']} · {g['clave']}", **{
            k: g[k] for k in ("conversacion_id", "grupo_id", "ultimo_mensaje",
                              "ultimo_enviado_en", "no_leidos")}) for g in grupos]
        for d in directas:
            titulo = (nombres.get(d["alumno_id"], ALUMNO) if isinstance(persona, Profesor)
                      else d["nombre_profesor"])
            lista.append(Conversacion(tipo="directa", titulo=titulo, **{
                k: d[k] for k in ("conversacion_id", "alumno_id", "profesor_id",
                                  "ultimo_mensaje", "ultimo_enviado_en", "no_leidos")}))
        return lista

    def _una(self, persona: Persona, conversacion_id: int) -> Conversacion:
        for c in self.conversaciones(persona):
            if c.conversacion_id == conversacion_id:
                return c
        raise NoEncontradoError(CONVERSACION_AJENA)   # p. ej. se dio de baja en medio

    def abrir_grupo(self, persona: Persona, grupo_id: int) -> Conversacion:
        """La crea si nadie la había abierto; si ya existe, regresa la misma."""
        with self._bd.transaccion(persona) as cur:
            repo = RepositorioMensajes(cur)
            if not repo.es_mi_grupo(_quien(persona), grupo_id):
                raise NoEncontradoError(GRUPO_AJENO)
            conversacion_id = repo.abrir_grupo(grupo_id)
        return self._una(persona, conversacion_id)

    def abrir_directa(self, persona: Persona, alumno_id: int,
                      profesor_id: int) -> Conversacion:
        """La ruta pone mi propio id del token y el de la otra persona de la URL."""
        with self._bd.transaccion(persona) as cur:
            repo = RepositorioMensajes(cur)
            if not repo.comparten_grupo(alumno_id, profesor_id):
                raise NoEncontradoError(SIN_GRUPO_EN_COMUN)
            conversacion_id = repo.abrir_directa(alumno_id, profesor_id)
        return self._una(persona, conversacion_id)

    def mensajes(self, persona: Persona, conversacion_id: int,
                 despues_de: int = 0) -> list[MensajeVisible]:
        """Los más recientes (hasta MAX_MENSAJES) con id mayor a despues_de, del más
        viejo al más nuevo. La app manda el último id que ya tiene para traer solo los
        nuevos."""
        quien = _quien(persona)
        with self._bd.transaccion(persona) as cur:
            repo = RepositorioMensajes(cur)
            if repo.mi_conversacion(quien, conversacion_id) is None:
                raise NoEncontradoError(CONVERSACION_AJENA)
            filas = repo.mensajes(quien, conversacion_id, despues_de, MAX_MENSAJES)
            nombres = (repo.nombres_de_mis_alumnos(persona.profesor_id)
                       if isinstance(persona, Profesor) else {})
        return [MensajeVisible(mensaje_id=f["mensaje_id"], cuerpo=f["cuerpo"],
                               enviado_en=f["enviado_en"], es_mio=f["es_mio"],
                               de_profesor=f["de_profesor"],
                               autor=self._autor(persona, f, nombres))
                for f in reversed(filas)]

    @staticmethod
    def _autor(persona: Persona, fila: dict, nombres: dict[int, str]) -> str:
        if fila["es_mio"]:
            return YO
        if fila["de_profesor"]:
            return fila["nombre_profesor"]
        if isinstance(persona, Profesor):
            return nombres.get(fila["alumno_remitente"], ALUMNO)
        return COMPANERO      # un alumno no ve el nombre de otro alumno (#6)

    def enviar(self, persona: Persona, conversacion_id: int,
               datos: MensajeNuevo) -> MensajeVisible:
        with self._bd.transaccion(persona) as cur:
            repo = RepositorioMensajes(cur)
            if repo.mi_conversacion(_quien(persona), conversacion_id) is None:
                raise NoEncontradoError(CONVERSACION_AJENA)
            fila = repo.enviar(conversacion_id, persona.usuario_id, datos.cuerpo)
            repo.marcar_leido(conversacion_id, persona.usuario_id)
        return MensajeVisible(**fila, es_mio=True, de_profesor=isinstance(persona, Profesor),
                              autor=YO)

    def marcar_leido(self, persona: Persona, conversacion_id: int) -> None:
        with self._bd.transaccion(persona) as cur:
            repo = RepositorioMensajes(cur)
            if repo.mi_conversacion(_quien(persona), conversacion_id) is None:
                raise NoEncontradoError(CONVERSACION_AJENA)
            repo.marcar_leido(conversacion_id, persona.usuario_id)
