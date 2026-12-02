"""Casos de uso de los avisos (#76). Ver las decisiones en esquemas/avisos.py.

Dónde vive cada aviso (datos/reparto): los generales están en A y en B; los de grupo,
solo en el fragmento del grupo. El alumno y el profesor leen de su fragmento (el de su
centro, que sale del token), que tiene sus grupos y la copia de los generales.
"""

from __future__ import annotations

from datetime import datetime

from ..datos.postgres import BaseDeDatos
from ..dominio.excepciones import NoEncontradoError
from ..dominio.personas import Administrador, Alumno, Persona, Profesor
from ..esquemas.avisos import ADMINISTRACION, GENERAL, MAX_AVISOS, Aviso, AvisoNuevo
from ..repositorios.avisos import RepositorioAvisos

GRUPO_AJENO = "El grupo no existe o no es tuyo"


def _quien(persona: Persona) -> dict[str, object]:
    """Parámetros del SQL: alumno_id o profesor_id (el otro, None); todos, solo el admin."""
    return {
        "alumno": persona.alumno_id if isinstance(persona, Alumno) else None,
        "profesor": persona.profesor_id if isinstance(persona, Profesor) else None,
        "todos": isinstance(persona, Administrador),
    }


def _aviso(fila: dict) -> Aviso:
    origen = (GENERAL if fila["grupo_id"] is None
              else f"{fila['materia']} · {fila['clave']}")
    return Aviso(aviso_id=fila["aviso_id"], grupo_id=fila["grupo_id"], origen=origen,
                 titulo=fila["titulo"], cuerpo=fila["cuerpo"],
                 publicado_en=fila["publicado_en"],
                 autor=fila["nombre_profesor"] or ADMINISTRACION)


def _mas_recientes(filas: list[dict]) -> list[dict]:
    """Junta lo de A y B: un general sale en los dos con el mismo aviso_id."""
    unicos = {f["aviso_id"]: f for f in filas}
    orden: list[dict] = sorted(unicos.values(),
                               key=lambda f: (f["publicado_en"], f["aviso_id"]), reverse=True)
    return orden[:MAX_AVISOS]


class ServicioAvisos:
    def __init__(self, bd: BaseDeDatos) -> None:
        self._bd = bd

    def avisos(self, persona: Persona) -> list[Aviso]:
        """Los MAX_AVISOS más recientes que puedo ver, del más nuevo al más viejo."""
        quien = _quien(persona)
        if isinstance(persona, Administrador):
            # Sin centro: los de grupo están repartidos, así que se pregunta en A y en B.
            filas = _mas_recientes(self._bd.en_todos(
                lambda cur: RepositorioAvisos(cur).avisos(quien, MAX_AVISOS), persona))
        else:
            with self._bd.transaccion(persona) as cur:
                filas = RepositorioAvisos(cur).avisos(quien, MAX_AVISOS)
        return [_aviso(f) for f in filas]

    def publicar_en_grupo(self, profesor: Profesor, grupo_id: int,
                          datos: AvisoNuevo) -> Aviso:
        """Solo en un grupo que da el profesor (su id sale del token); si no, 404."""
        with self._bd.transaccion(profesor) as cur:
            repo = RepositorioAvisos(cur)
            if not repo.es_mi_grupo(grupo_id, profesor.profesor_id):
                raise NoEncontradoError(GRUPO_AJENO)
            nuevo = repo.publicar(profesor.usuario_id, grupo_id, datos.titulo, datos.cuerpo)
            fila = repo.aviso(nuevo["aviso_id"])
        return _aviso(fila)

    def publicar_general(self, admin: Administrador, datos: AvisoNuevo) -> Aviso:
        """En A y en B o en ninguno (commit en dos fases, como usuario en el #62)."""
        with self._bd.transaccion_global(admin) as tx:
            primero, *resto = tx.todos()
            nuevo = RepositorioAvisos(primero).publicar(admin.usuario_id, None,
                                                       datos.titulo, datos.cuerpo)
            for cur in resto:
                RepositorioAvisos(cur).copiar_general(nuevo["aviso_id"], admin.usuario_id,
                                                      datos.titulo, datos.cuerpo,
                                                      nuevo["publicado_en"])
        publicado_en: datetime = nuevo["publicado_en"]
        return Aviso(aviso_id=nuevo["aviso_id"], grupo_id=None, origen=GENERAL,
                     titulo=datos.titulo, cuerpo=datos.cuerpo, publicado_en=publicado_en,
                     autor=ADMINISTRACION)
