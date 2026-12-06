from __future__ import annotations

from typing import TYPE_CHECKING

import psycopg

if TYPE_CHECKING:
    from ..esquemas.tareas import TareaNueva

SQL_GRUPO_ES_DEL_PROFESOR = "SELECT 1 FROM grupo WHERE grupo_id = %s AND profesor_id = %s"

SQL_TAREA_ES_DEL_PROFESOR = """
    SELECT 1 FROM tarea t JOIN grupo g ON g.grupo_id = t.grupo_id
    WHERE t.tarea_id = %s AND g.profesor_id = %s
"""

SQL_GRUPOS = """
    SELECT g.grupo_id, g.clave, m.clave AS materia_clave, m.nombre AS materia,
           p.clave AS periodo, g.cupo,
           count(i.inscripcion_id) FILTER (WHERE i.estado = 'activa') AS inscritos
    FROM grupo g
    JOIN materia m ON m.materia_id = g.materia_id
    JOIN periodo p ON p.periodo_id = g.periodo_id
    LEFT JOIN inscripcion i ON i.grupo_id = g.grupo_id
    WHERE g.profesor_id = %s
    GROUP BY g.grupo_id, m.clave, m.nombre, p.clave, p.fecha_inicio
    ORDER BY p.fecha_inicio DESC, m.nombre, g.clave
"""

# Nombres descifrados SOLO por la función autorizada (db/05), con el profesor del token.
# inscripcion_id es lo que pide POST /profesor/calificaciones; las cuatro columnas son
# lo que ya tiene capturado (None si falta), para que la app no ofrezca repetir uno
# (UNIQUE inscripcion_id, tipo -> 409).
SQL_ALUMNOS_DE_GRUPO = """
    SELECT f.alumno_id, f.nombre, f.apellidos, i.inscripcion_id,
           max(c.valor) FILTER (WHERE c.tipo = 'parcial1') AS parcial1,
           max(c.valor) FILTER (WHERE c.tipo = 'parcial2') AS parcial2,
           max(c.valor) FILTER (WHERE c.tipo = 'parcial3') AS parcial3,
           max(c.valor) FILTER (WHERE c.tipo = 'final')    AS final
    FROM fn_alumnos_de_profesor(%s) f
    JOIN inscripcion i ON i.grupo_id = f.grupo_id AND i.alumno_id = f.alumno_id
                      AND i.estado = 'activa'
    LEFT JOIN calificacion c ON c.inscripcion_id = i.inscripcion_id
    WHERE f.grupo_id = %s
    GROUP BY f.alumno_id, f.nombre, f.apellidos, i.inscripcion_id
    ORDER BY f.apellidos, f.nombre
"""

# Sin margen: la base pone su DEFAULT (48 h). Con margen: make_interval(hours => %s).
# Son dos textos SQL fijos (no se arma SQL concatenando).
SQL_CREAR_TAREA = """
    INSERT INTO tarea (grupo_id, titulo, descripcion, fecha_limite)
    VALUES (%s, %s, %s, %s)
    RETURNING tarea_id, grupo_id, titulo, descripcion, fecha_limite,
              extract(epoch FROM margen_tardia) / 3600 AS margen_tardia_horas,
              fecha_limite + margen_tardia             AS cierre_entrega
"""
SQL_CREAR_TAREA_CON_MARGEN = """
    INSERT INTO tarea (grupo_id, titulo, descripcion, fecha_limite, margen_tardia)
    VALUES (%s, %s, %s, %s, make_interval(hours => %s))
    RETURNING tarea_id, grupo_id, titulo, descripcion, fecha_limite,
              extract(epoch FROM margen_tardia) / 3600 AS margen_tardia_horas,
              fecha_limite + margen_tardia             AS cierre_entrega
"""

# Tareas de un grupo (ya se comprobó que es del profesor), con su conteo de entregas.
SQL_TAREAS_DE_GRUPO = """
    SELECT t.tarea_id, t.grupo_id, t.titulo, t.descripcion, t.fecha_limite,
           extract(epoch FROM t.margen_tardia) / 3600 AS margen_tardia_horas,
           t.fecha_limite + t.margen_tardia             AS cierre_entrega,
           count(e.entrega_id)                                         AS entregas,
           count(e.entrega_id) FILTER (WHERE e.calificacion IS NULL)   AS sin_calificar
    FROM tarea t
    LEFT JOIN entrega e ON e.tarea_id = t.tarea_id
    WHERE t.grupo_id = %s
    GROUP BY t.tarea_id
    ORDER BY t.fecha_limite DESC
"""

# Entregas de una tarea con el nombre del alumno. El nombre sale SOLO de
# fn_alumnos_de_profesor (db/05) con el profesor del token: la API nunca lee
# alumno_datos_personales directo. Solo aparecen inscripciones activas.
SQL_ENTREGAS_DE_TAREA = """
    SELECT e.entrega_id, a.alumno_id, a.nombre, a.apellidos, e.entregada_en, e.estado,
           e.archivo_ruta, e.archivo_tipo, e.calificacion, e.retroalimentacion
    FROM entrega e
    JOIN tarea t       ON t.tarea_id = e.tarea_id
    JOIN inscripcion i ON i.inscripcion_id = e.inscripcion_id
    JOIN fn_alumnos_de_profesor(%s) a ON a.alumno_id = i.alumno_id AND a.grupo_id = t.grupo_id
    WHERE e.tarea_id = %s
    ORDER BY a.apellidos, a.nombre
"""

# Solo si la entrega es de una tarea de un grupo del profesor.
# (UPDATE de calificación no dispara trg_estado_entrega: ese es solo OF entregada_en.)
SQL_CALIFICAR_ENTREGA = """
    UPDATE entrega e
       SET calificacion = %s, retroalimentacion = %s
      FROM tarea t
      JOIN grupo g ON g.grupo_id = t.grupo_id
     WHERE e.entrega_id = %s AND t.tarea_id = e.tarea_id AND g.profesor_id = %s
    RETURNING e.entrega_id, e.calificacion, e.retroalimentacion
"""

# Archivo de una entrega, solo si es de una tarea de un grupo del profesor (#29).
SQL_ARCHIVO_DE_ENTREGA = """
    SELECT e.archivo_ruta, e.archivo_tipo
    FROM entrega e
    JOIN tarea t ON t.tarea_id = e.tarea_id
    JOIN grupo g ON g.grupo_id = t.grupo_id
    WHERE e.entrega_id = %s AND g.profesor_id = %s
"""

# Solo si la inscripción está activa y es de un grupo del profesor.
SQL_REGISTRAR_CALIFICACION = """
    INSERT INTO calificacion (inscripcion_id, tipo, valor)
    SELECT i.inscripcion_id, %s, %s
    FROM inscripcion i
    JOIN grupo g ON g.grupo_id = i.grupo_id
    WHERE i.inscripcion_id = %s AND i.estado = 'activa' AND g.profesor_id = %s
    RETURNING calificacion_id, inscripcion_id, tipo, valor, validada
"""

# Validar la final: solo tipo 'final', inscripción activa y grupo del profesor (mismo
# patrón que SQL_REGISTRAR_CALIFICACION). Sin fila de vuelta -> no existe, no es final,
# la inscripción no está activa o no es de sus grupos (el servicio responde 404).
# v_boleta y v_situacion_academica (db/01) solo cuentan finales con validada = true.
SQL_VALIDAR_CALIFICACION_FINAL = """
    UPDATE calificacion c
       SET validada = true
      FROM inscripcion i
      JOIN grupo g ON g.grupo_id = i.grupo_id
     WHERE c.calificacion_id = %s AND c.tipo = 'final'
       AND i.inscripcion_id = c.inscripcion_id AND i.estado = 'activa'
       AND g.profesor_id = %s
    RETURNING c.calificacion_id, c.inscripcion_id, c.tipo, c.valor, c.validada
"""


# Corregir el valor de un parcial o una final. Dos pasos dentro de la misma transacción:
# 1) Leer la calificación SOLO si es de una inscripción activa de un grupo del profesor,
#    con FOR UPDATE: bloquea la fila hasta el final de la transacción, así nadie la valida
#    entre la revisión y el cambio (un PUT .../validar al mismo tiempo espera su turno).
# 2) Cambiar el valor. El WHERE repite la regla "final validada no se toca" por si acaso.
# El cambio queda en bitacora_calificacion (trg_bitacora_calificacion, db/03 y db/15).
SQL_CALIFICACION_DEL_PROFESOR = """
    SELECT c.calificacion_id, c.tipo, c.validada
    FROM calificacion c
    JOIN inscripcion i ON i.inscripcion_id = c.inscripcion_id
    JOIN grupo g       ON g.grupo_id = i.grupo_id
    WHERE c.calificacion_id = %s AND i.estado = 'activa' AND g.profesor_id = %s
    FOR UPDATE OF c
"""
SQL_CORREGIR_CALIFICACION = """
    UPDATE calificacion
       SET valor = %s
     WHERE calificacion_id = %s AND NOT (tipo = 'final' AND validada)
    RETURNING calificacion_id, inscripcion_id, tipo, valor, validada
"""


class RepositorioProfesor:
    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    def grupo_es_suyo(self, grupo_id: int, profesor_id: int) -> bool:
        self._cur.execute(SQL_GRUPO_ES_DEL_PROFESOR, (grupo_id, profesor_id))
        return self._cur.fetchone() is not None

    def tarea_es_suya(self, tarea_id: int, profesor_id: int) -> bool:
        self._cur.execute(SQL_TAREA_ES_DEL_PROFESOR, (tarea_id, profesor_id))
        return self._cur.fetchone() is not None

    def tareas_de_grupo(self, grupo_id: int) -> list[dict]:
        self._cur.execute(SQL_TAREAS_DE_GRUPO, (grupo_id,))
        return self._cur.fetchall()

    def entregas_de_tarea(self, profesor_id: int, tarea_id: int) -> list[dict]:
        self._cur.execute(SQL_ENTREGAS_DE_TAREA, (profesor_id, tarea_id))
        return self._cur.fetchall()

    def grupos(self, profesor_id: int) -> list[dict]:
        self._cur.execute(SQL_GRUPOS, (profesor_id,))
        return self._cur.fetchall()

    def alumnos_de_grupo(self, profesor_id: int, grupo_id: int) -> list[dict]:
        self._cur.execute(SQL_ALUMNOS_DE_GRUPO, (profesor_id, grupo_id))
        return self._cur.fetchall()

    def crear_tarea(self, grupo_id: int, datos: TareaNueva) -> dict:
        base = (grupo_id, datos.titulo, datos.descripcion, datos.fecha_limite)
        if datos.margen_tardia_horas is None:
            self._cur.execute(SQL_CREAR_TAREA, base)
        else:
            self._cur.execute(SQL_CREAR_TAREA_CON_MARGEN, (*base, datos.margen_tardia_horas))
        return self._cur.fetchone()

    def calificar_entrega(self, profesor_id: int, entrega_id: int, calificacion: object,
                          retroalimentacion: str | None) -> dict | None:
        self._cur.execute(
            SQL_CALIFICAR_ENTREGA, (calificacion, retroalimentacion, entrega_id, profesor_id)
        )
        return self._cur.fetchone()

    def archivo_de_entrega(self, profesor_id: int, entrega_id: int) -> dict | None:
        self._cur.execute(SQL_ARCHIVO_DE_ENTREGA, (entrega_id, profesor_id))
        return self._cur.fetchone()

    def registrar_calificacion(self, profesor_id: int, inscripcion_id: int, tipo: str,
                               valor: object) -> dict | None:
        self._cur.execute(SQL_REGISTRAR_CALIFICACION, (tipo, valor, inscripcion_id, profesor_id))
        return self._cur.fetchone()

    def calificacion_del_profesor(self, profesor_id: int, calificacion_id: int) -> dict | None:
        """La calificación (bloqueada para esta transacción) o None si no es suya."""
        self._cur.execute(SQL_CALIFICACION_DEL_PROFESOR, (calificacion_id, profesor_id))
        return self._cur.fetchone()

    def corregir_calificacion(self, calificacion_id: int, valor: object) -> dict | None:
        self._cur.execute(SQL_CORREGIR_CALIFICACION, (valor, calificacion_id))
        return self._cur.fetchone()

    def validar_calificacion_final(self, profesor_id: int, calificacion_id: int) -> dict | None:
        self._cur.execute(SQL_VALIDAR_CALIFICACION_FINAL, (calificacion_id, profesor_id))
        return self._cur.fetchone()
