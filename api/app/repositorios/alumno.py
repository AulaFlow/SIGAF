from __future__ import annotations

import psycopg

SQL_MIS_DATOS = "SELECT alumno_id, nombre, apellidos FROM fn_mis_datos()"

SQL_BOLETA = """
    SELECT inscripcion_id, materia_clave, materia, parcial1, parcial2, parcial3,
           promedio_parciales, final, parciales_capturados
    FROM v_boleta
    WHERE alumno_id = %s
    ORDER BY materia
"""

# Pendiente = se puede entregar todavía (antes de fecha_limite + margen, db/07).
SQL_PENDIENTES = """
    SELECT tarea_id, titulo, materia, fecha_limite, cierre_entrega,
           extract(epoch FROM margen_tardia) / 3600 AS margen_tardia_horas,
           fecha_limite < now()                     AS solo_tardia
    FROM v_pendientes_alumno
    WHERE alumno_id = %s AND cierre_entrega > now()
    ORDER BY cierre_entrega
"""

# Una tarea de un grupo donde el alumno está inscrito (activo), con su entrega si ya la hizo.
SQL_TAREA = """
    SELECT t.tarea_id, t.titulo, t.descripcion, m.nombre AS materia, t.fecha_limite,
           extract(epoch FROM t.margen_tardia) / 3600 AS margen_tardia_horas,
           t.fecha_limite + t.margen_tardia             AS cierre_entrega,
           e.entrega_id, e.entregada_en, e.estado, e.calificacion, e.retroalimentacion
    FROM tarea t
    JOIN inscripcion i ON i.grupo_id = t.grupo_id AND i.alumno_id = %s AND i.estado = 'activa'
    JOIN grupo g       ON g.grupo_id = t.grupo_id
    JOIN materia m     ON m.materia_id = g.materia_id
    LEFT JOIN entrega e ON e.tarea_id = t.tarea_id AND e.inscripcion_id = i.inscripcion_id
    WHERE t.tarea_id = %s
"""

# Tareas que el alumno ya entregó (en sus inscripciones), de la más reciente a la más vieja.
SQL_MIS_ENTREGAS = """
    SELECT e.entrega_id, t.tarea_id, t.titulo, m.nombre AS materia, e.entregada_en, e.estado,
           e.archivo_ruta, e.archivo_tipo, e.calificacion, e.retroalimentacion
    FROM entrega e
    JOIN inscripcion i ON i.inscripcion_id = e.inscripcion_id
    JOIN tarea t       ON t.tarea_id = e.tarea_id
    JOIN grupo g       ON g.grupo_id = t.grupo_id
    JOIN materia m     ON m.materia_id = g.materia_id
    WHERE i.alumno_id = %s
    ORDER BY e.entregada_en DESC
"""

# Materias inscritas (activas) con su profe. El correo del profe es institucional.
SQL_MIS_MATERIAS = """
    SELECT i.inscripcion_id, g.grupo_id, g.clave AS grupo, m.clave AS materia_clave,
           m.nombre AS materia, pe.clave AS periodo, p.profesor_id,
           p.nombre AS profesor_nombre, p.apellidos AS profesor_apellidos,
           u.correo AS profesor_correo
    FROM inscripcion i
    JOIN grupo g    ON g.grupo_id = i.grupo_id
    JOIN materia m  ON m.materia_id = g.materia_id
    JOIN periodo pe ON pe.periodo_id = g.periodo_id
    JOIN profesor p ON p.profesor_id = g.profesor_id
    JOIN usuario u  ON u.usuario_id = p.usuario_id
    WHERE i.alumno_id = %s AND i.estado = 'activa'
    ORDER BY m.nombre
"""

SQL_MIS_HORARIOS = """
    SELECT h.grupo_id, h.dia_semana, h.hora_inicio, h.hora_fin, h.aula
    FROM horario h
    JOIN inscripcion i ON i.grupo_id = h.grupo_id
    WHERE i.alumno_id = %s AND i.estado = 'activa'
    ORDER BY h.dia_semana, h.hora_inicio
"""

# Solo si el profe imparte al menos un grupo donde el alumno está inscrito (activo):
# un alumno no puede consultar a cualquier profesor.
SQL_PERFIL_PROFESOR = """
    SELECT p.profesor_id, p.nombre, p.apellidos, u.correo, c.nombre AS centro
    FROM profesor p
    JOIN usuario u          ON u.usuario_id = p.usuario_id
    JOIN centro_academico c ON c.centro_academico_id = p.centro_academico_id
    WHERE p.profesor_id = %s
      AND EXISTS (SELECT 1 FROM grupo g
                  JOIN inscripcion i ON i.grupo_id = g.grupo_id
                  WHERE g.profesor_id = p.profesor_id AND i.alumno_id = %s
                    AND i.estado = 'activa')
"""

SQL_MATERIAS_EN_COMUN = """
    SELECT m.nombre AS materia, g.clave AS grupo
    FROM grupo g
    JOIN inscripcion i ON i.grupo_id = g.grupo_id
    JOIN materia m     ON m.materia_id = g.materia_id
    WHERE g.profesor_id = %s AND i.alumno_id = %s AND i.estado = 'activa'
    ORDER BY m.nombre
"""

SQL_SITUACION = """
    SELECT materias_aprobadas, materias_reprobadas, creditos_aprobados, promedio_general
    FROM v_situacion_academica
    WHERE alumno_id = %s
"""


class RepositorioAlumno:
    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    def mis_datos(self) -> dict | None:
        # Sin parámetro: fn_mis_datos() usa sigaf.alumno_sesion de la transacción.
        self._cur.execute(SQL_MIS_DATOS)
        return self._cur.fetchone()

    def boleta(self, alumno_id: int) -> list[dict]:
        self._cur.execute(SQL_BOLETA, (alumno_id,))
        return self._cur.fetchall()

    def pendientes(self, alumno_id: int) -> list[dict]:
        self._cur.execute(SQL_PENDIENTES, (alumno_id,))
        return self._cur.fetchall()

    def tarea(self, alumno_id: int, tarea_id: int) -> dict | None:
        self._cur.execute(SQL_TAREA, (alumno_id, tarea_id))
        return self._cur.fetchone()

    def mis_entregas(self, alumno_id: int) -> list[dict]:
        self._cur.execute(SQL_MIS_ENTREGAS, (alumno_id,))
        return self._cur.fetchall()

    def mis_materias(self, alumno_id: int) -> list[dict]:
        self._cur.execute(SQL_MIS_MATERIAS, (alumno_id,))
        return self._cur.fetchall()

    def mis_horarios(self, alumno_id: int) -> list[dict]:
        self._cur.execute(SQL_MIS_HORARIOS, (alumno_id,))
        return self._cur.fetchall()

    def perfil_de_profesor(self, alumno_id: int, profesor_id: int) -> dict | None:
        self._cur.execute(SQL_PERFIL_PROFESOR, (profesor_id, alumno_id))
        return self._cur.fetchone()

    def materias_en_comun(self, alumno_id: int, profesor_id: int) -> list[dict]:
        self._cur.execute(SQL_MATERIAS_EN_COMUN, (profesor_id, alumno_id))
        return self._cur.fetchall()

    def situacion(self, alumno_id: int) -> dict | None:
        self._cur.execute(SQL_SITUACION, (alumno_id,))
        return self._cur.fetchone()
