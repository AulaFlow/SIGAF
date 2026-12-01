from __future__ import annotations

from datetime import date

import psycopg

# Solo si el alumno tiene inscripción ACTIVA en ese grupo. Si ya había registro ese
# día, se corrige (ON CONFLICT). centro_academico_id lo pone trg_asistencia_centro.
SQL_REGISTRAR = """
    INSERT INTO asistencia (inscripcion_id, fecha, estado)
    SELECT i.inscripcion_id, %s, %s
    FROM inscripcion i
    WHERE i.grupo_id = %s AND i.alumno_id = %s AND i.estado = 'activa'
    ON CONFLICT (inscripcion_id, fecha) DO UPDATE SET estado = EXCLUDED.estado
    RETURNING asistencia_id
"""

# Lista del grupo con su estado ese día. Nombres solo por fn_alumnos_de_profesor (S4).
SQL_DEL_GRUPO = """
    SELECT a.alumno_id, a.nombre, a.apellidos, s.estado
    FROM fn_alumnos_de_profesor(%s) a
    JOIN inscripcion i ON i.alumno_id = a.alumno_id AND i.grupo_id = a.grupo_id
                      AND i.estado = 'activa'
    LEFT JOIN asistencia s ON s.inscripcion_id = i.inscripcion_id AND s.fecha = %s
    WHERE a.grupo_id = %s
    ORDER BY a.apellidos, a.nombre
"""

SQL_DEL_ALUMNO = """
    SELECT m.nombre AS materia, s.fecha, s.estado,
           fn_porcentaje_asistencia(i.inscripcion_id) AS porcentaje_materia
    FROM asistencia s
    JOIN inscripcion i ON i.inscripcion_id = s.inscripcion_id
    JOIN grupo g       ON g.grupo_id = i.grupo_id
    JOIN materia m     ON m.materia_id = g.materia_id
    WHERE i.alumno_id = %s
    ORDER BY s.fecha DESC, m.nombre
"""


class RepositorioAsistencias:
    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    def registrar(self, grupo_id: int, alumno_id: int, fecha: date, estado: str) -> bool:
        self._cur.execute(SQL_REGISTRAR, (fecha, estado, grupo_id, alumno_id))
        return self._cur.fetchone() is not None

    def del_grupo(self, profesor_id: int, grupo_id: int, fecha: date) -> list[dict]:
        self._cur.execute(SQL_DEL_GRUPO, (profesor_id, fecha, grupo_id))
        return self._cur.fetchall()

    def del_alumno(self, alumno_id: int) -> list[dict]:
        self._cur.execute(SQL_DEL_ALUMNO, (alumno_id,))
        return self._cur.fetchall()
