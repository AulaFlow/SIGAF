"""SQL de los avisos (#76). Todo con parámetros: nada de texto del usuario pegado en
el SQL.

"quien" son los parámetros de la persona: alumno (alumno_id o None), profesor
(profesor_id o None) y todos (True solo para el administrador). Con None, las
comparaciones dan NULL y esa parte de la condición simplemente no se cumple.
"""

from __future__ import annotations

import psycopg

# Los generales y los de mis grupos: el alumno, donde está inscrito y activo (C6 de
# db/04); el profesor, los grupos que da; el administrador, todos. El autor sale como
# nombre del profesor (None si no lo publicó un profesor).
SQL_AVISOS = """
    SELECT av.aviso_id, av.grupo_id, av.titulo, av.cuerpo, av.publicado_en,
           m.nombre AS materia, g.clave,
           p.nombre || ' ' || p.apellidos AS nombre_profesor
    FROM aviso av
    LEFT JOIN grupo g    ON g.grupo_id = av.grupo_id
    LEFT JOIN materia m  ON m.materia_id = g.materia_id
    LEFT JOIN profesor p ON p.usuario_id = av.autor_usuario_id
    WHERE av.grupo_id IS NULL
       OR %(todos)s
       OR av.grupo_id IN (SELECT i.grupo_id FROM inscripcion i
                          WHERE i.alumno_id = %(alumno)s AND i.estado = 'activa')
       OR av.grupo_id IN (SELECT gp.grupo_id FROM grupo gp
                          WHERE gp.profesor_id = %(profesor)s)
    ORDER BY av.publicado_en DESC, av.aviso_id DESC
    LIMIT %(limite)s
"""

# Un aviso recién publicado, con las mismas columnas que la lista.
SQL_AVISO = """
    SELECT av.aviso_id, av.grupo_id, av.titulo, av.cuerpo, av.publicado_en,
           m.nombre AS materia, g.clave,
           p.nombre || ' ' || p.apellidos AS nombre_profesor
    FROM aviso av
    LEFT JOIN grupo g    ON g.grupo_id = av.grupo_id
    LEFT JOIN materia m  ON m.materia_id = g.materia_id
    LEFT JOIN profesor p ON p.usuario_id = av.autor_usuario_id
    WHERE av.aviso_id = %s
"""

SQL_ES_MI_GRUPO = "SELECT 1 FROM grupo WHERE grupo_id = %s AND profesor_id = %s"

SQL_PUBLICAR = """
    INSERT INTO aviso (autor_usuario_id, grupo_id, titulo, cuerpo) VALUES (%s, %s, %s, %s)
    RETURNING aviso_id, publicado_en
"""

# La copia de un general en los otros fragmentos lleva el MISMO aviso_id y la misma
# hora (los rangos de id de A y B no se enciman, datos/reparto), como usuario (#62).
SQL_COPIAR_GENERAL = """
    INSERT INTO aviso (aviso_id, autor_usuario_id, grupo_id, titulo, cuerpo, publicado_en)
    VALUES (%s, %s, NULL, %s, %s, %s)
"""


class RepositorioAvisos:
    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    def avisos(self, quien: dict, limite: int) -> list[dict]:
        self._cur.execute(SQL_AVISOS, {**quien, "limite": limite})
        return self._cur.fetchall()

    def aviso(self, aviso_id: int) -> dict | None:
        self._cur.execute(SQL_AVISO, (aviso_id,))
        return self._cur.fetchone()

    def es_mi_grupo(self, grupo_id: int, profesor_id: int) -> bool:
        self._cur.execute(SQL_ES_MI_GRUPO, (grupo_id, profesor_id))
        return self._cur.fetchone() is not None

    def publicar(self, autor_usuario_id: int, grupo_id: int | None, titulo: str,
                 cuerpo: str) -> dict:
        self._cur.execute(SQL_PUBLICAR, (autor_usuario_id, grupo_id, titulo, cuerpo))
        return self._cur.fetchone()

    def copiar_general(self, aviso_id: int, autor_usuario_id: int, titulo: str, cuerpo: str,
                       publicado_en: object) -> None:
        self._cur.execute(SQL_COPIAR_GENERAL,
                          (aviso_id, autor_usuario_id, titulo, cuerpo, publicado_en))
