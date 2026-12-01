from __future__ import annotations

from typing import TYPE_CHECKING

import psycopg

if TYPE_CHECKING:
    from ..esquemas.entregas import EntregaNueva
    from ..esquemas.examenes import ExamenNuevo

# ---- profesor -------------------------------------------------------------------
SQL_EXAMEN_ES_DEL_PROFESOR = """
    SELECT 1 FROM examen e JOIN grupo g ON g.grupo_id = e.grupo_id
    WHERE e.examen_id = %s AND g.profesor_id = %s
"""

# intentos_max = 1: decisión de Ricardo (ver el docstring de esquemas/examenes.py).
SQL_CREAR_EXAMEN = """
    INSERT INTO examen (grupo_id, tipo, titulo, instrucciones, abre_en, cierra_en,
                        archivo_ruta, archivo_tamano_bytes, archivo_tipo, intentos_max)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 1)
    RETURNING examen_id, grupo_id, tipo, titulo, abre_en, cierra_en
"""
SQL_CREAR_PREGUNTA = """
    INSERT INTO pregunta (examen_id, enunciado, puntos) VALUES (%s, %s, %s)
    RETURNING pregunta_id
"""
SQL_CREAR_OPCION = "INSERT INTO opcion (pregunta_id, texto, es_correcta) VALUES (%s, %s, %s)"

SQL_EXAMENES_DE_GRUPO = """
    SELECT e.examen_id, e.tipo, e.titulo, e.abre_en, e.cierra_en,
           (SELECT count(*) FROM pregunta p WHERE p.examen_id = e.examen_id) AS preguntas,
           CASE WHEN e.tipo = 'archivo'
                THEN (SELECT count(*) FROM entrega_examen x WHERE x.examen_id = e.examen_id)
                ELSE (SELECT count(*) FROM intento_examen ie
                      WHERE ie.examen_id = e.examen_id AND ie.enviado_en IS NOT NULL)
           END AS enviados,
           (SELECT count(*) FROM entrega_examen x
            WHERE x.examen_id = e.examen_id AND x.calificacion IS NULL) AS sin_calificar,
           CASE WHEN e.tipo = 'archivo'
                THEN (SELECT round(avg(x.calificacion), 2) FROM entrega_examen x
                      WHERE x.examen_id = e.examen_id)
                ELSE (SELECT round(avg(ie.puntaje), 2) FROM intento_examen ie
                      WHERE ie.examen_id = e.examen_id)
           END AS promedio
    FROM examen e
    WHERE e.grupo_id = %s
    ORDER BY e.abre_en DESC
"""

# Todos los inscritos del grupo, hayan contestado o no. Nombres por fn_alumnos_de_profesor.
SQL_RESULTADOS = """
    SELECT a.alumno_id, a.nombre, a.apellidos,
           coalesce(ie.enviado_en, x.entregada_en) AS enviado_en,
           coalesce(ie.puntaje, x.calificacion)    AS puntaje,
           x.entrega_examen_id, x.archivo_ruta, x.archivo_tipo, x.retroalimentacion
    FROM examen e
    JOIN fn_alumnos_de_profesor(%s) a ON a.grupo_id = e.grupo_id
    JOIN inscripcion i ON i.alumno_id = a.alumno_id AND i.grupo_id = e.grupo_id
                      AND i.estado = 'activa'
    LEFT JOIN intento_examen ie ON ie.examen_id = e.examen_id
                               AND ie.inscripcion_id = i.inscripcion_id
    LEFT JOIN entrega_examen x ON x.examen_id = e.examen_id
                              AND x.inscripcion_id = i.inscripcion_id
    WHERE e.examen_id = %s
    ORDER BY a.apellidos, a.nombre
"""

# Solo si la entrega es de un examen de un grupo del profesor.
SQL_CALIFICAR_ENTREGA = """
    UPDATE entrega_examen x
       SET calificacion = %s, retroalimentacion = %s
      FROM examen e
      JOIN grupo g ON g.grupo_id = e.grupo_id
     WHERE x.entrega_examen_id = %s AND e.examen_id = x.examen_id AND g.profesor_id = %s
    RETURNING x.entrega_examen_id, x.examen_id, x.calificacion, x.retroalimentacion
"""

# ---- alumno ---------------------------------------------------------------------
# El estado se calcula con la hora de la BASE (now()), no la del cliente.
_SQL_EXAMEN_ALUMNO = """
    SELECT e.examen_id, e.tipo, e.titulo, e.instrucciones, m.nombre AS materia,
           e.abre_en, e.cierra_en,
           CASE WHEN now() < e.abre_en  THEN 'proximo'
                WHEN now() > e.cierra_en THEN 'cerrado'
                ELSE 'abierto' END AS estado,
           e.archivo_ruta, e.archivo_tamano_bytes, e.archivo_tipo,
           i.inscripcion_id, ie.intento_id,
           (ie.enviado_en IS NOT NULL OR x.entrega_examen_id IS NOT NULL) AS enviado,
           coalesce(ie.puntaje, x.calificacion) AS puntaje,
           x.entrega_examen_id, x.entregada_en,
           x.archivo_ruta         AS entrega_archivo_ruta,
           x.archivo_tamano_bytes AS entrega_archivo_tamano_bytes,
           x.archivo_tipo         AS entrega_archivo_tipo,
           x.calificacion, x.retroalimentacion
    FROM examen e
    JOIN inscripcion i ON i.grupo_id = e.grupo_id AND i.alumno_id = %s AND i.estado = 'activa'
    JOIN grupo g       ON g.grupo_id = e.grupo_id
    JOIN materia m     ON m.materia_id = g.materia_id
    LEFT JOIN intento_examen ie ON ie.examen_id = e.examen_id
                               AND ie.inscripcion_id = i.inscripcion_id
    LEFT JOIN entrega_examen x  ON x.examen_id = e.examen_id
                               AND x.inscripcion_id = i.inscripcion_id
"""
SQL_MIS_EXAMENES = _SQL_EXAMEN_ALUMNO + " ORDER BY e.abre_en DESC"
SQL_UN_EXAMEN = _SQL_EXAMEN_ALUMNO + " WHERE e.examen_id = %s"

SQL_PREGUNTAS = """
    SELECT p.pregunta_id, p.enunciado, p.puntos, o.opcion_id, o.texto, o.es_correcta
    FROM pregunta p
    JOIN opcion o ON o.pregunta_id = p.pregunta_id
    WHERE p.examen_id = %s
    ORDER BY p.pregunta_id, o.opcion_id
"""
SQL_ELEGIDAS = """
    SELECT pregunta_id, opcion_id FROM respuesta WHERE intento_id = %s ORDER BY opcion_id
"""

# trg_intento_validar (db/03 y db/10) rechaza fuera de la ventana, si ya hay intento o
# si el examen es de archivo (P0001).
SQL_NUEVO_INTENTO = """
    INSERT INTO intento_examen (examen_id, inscripcion_id, numero) VALUES (%s, %s, 1)
    RETURNING intento_id
"""
# Solo si la opción es de esa pregunta y la pregunta es de ese examen (la FK compuesta
# de db/10 también lo exige).
SQL_GUARDAR_RESPUESTA = """
    INSERT INTO respuesta (intento_id, pregunta_id, opcion_id)
    SELECT %s, o.pregunta_id, o.opcion_id
    FROM opcion o
    JOIN pregunta p ON p.pregunta_id = o.pregunta_id
    WHERE o.opcion_id = %s AND o.pregunta_id = %s AND p.examen_id = %s
    RETURNING respuesta_id
"""
SQL_ENVIAR = "CALL sp_enviar_intento(%s, NULL)"

# trg_entrega_examen_validar (db/10) rechaza fuera de la ventana o si no es de archivo.
SQL_ENTREGAR = """
    INSERT INTO entrega_examen (examen_id, inscripcion_id, archivo_ruta,
                                archivo_tamano_bytes, archivo_tipo)
    VALUES (%s, %s, %s, %s, %s)
    RETURNING entrega_examen_id, examen_id, entregada_en, archivo_ruta,
              archivo_tamano_bytes, archivo_tipo, calificacion, retroalimentacion
"""


class RepositorioExamenes:
    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    # profesor
    def es_del_profesor(self, examen_id: int, profesor_id: int) -> bool:
        self._cur.execute(SQL_EXAMEN_ES_DEL_PROFESOR, (examen_id, profesor_id))
        return self._cur.fetchone() is not None

    def crear(self, grupo_id: int, datos: ExamenNuevo) -> dict:
        a = datos.archivo
        self._cur.execute(SQL_CREAR_EXAMEN, (
            grupo_id, datos.tipo, datos.titulo, datos.instrucciones, datos.abre_en,
            datos.cierra_en, a and a.archivo_ruta, a and a.archivo_tamano_bytes,
            a and a.archivo_tipo))
        examen = self._cur.fetchone()
        for p in datos.preguntas:
            self._cur.execute(SQL_CREAR_PREGUNTA, (examen["examen_id"], p.enunciado, p.puntos))
            pregunta_id = self._cur.fetchone()["pregunta_id"]
            for o in p.opciones:
                self._cur.execute(SQL_CREAR_OPCION, (pregunta_id, o.texto, o.es_correcta))
        return {**examen, "preguntas": len(datos.preguntas)}

    def de_grupo(self, grupo_id: int) -> list[dict]:
        self._cur.execute(SQL_EXAMENES_DE_GRUPO, (grupo_id,))
        return self._cur.fetchall()

    def resultados(self, profesor_id: int, examen_id: int) -> list[dict]:
        self._cur.execute(SQL_RESULTADOS, (profesor_id, examen_id))
        return self._cur.fetchall()

    def calificar_entrega(self, profesor_id: int, entrega_examen_id: int, calificacion: object,
                          retroalimentacion: str | None) -> dict | None:
        self._cur.execute(SQL_CALIFICAR_ENTREGA,
                          (calificacion, retroalimentacion, entrega_examen_id, profesor_id))
        return self._cur.fetchone()

    # alumno
    def mis_examenes(self, alumno_id: int) -> list[dict]:
        self._cur.execute(SQL_MIS_EXAMENES, (alumno_id,))
        return self._cur.fetchall()

    def uno(self, alumno_id: int, examen_id: int) -> dict | None:
        self._cur.execute(SQL_UN_EXAMEN, (alumno_id, examen_id))
        return self._cur.fetchone()

    def preguntas(self, examen_id: int) -> list[dict]:
        self._cur.execute(SQL_PREGUNTAS, (examen_id,))
        return self._cur.fetchall()

    def elegidas(self, intento_id: int) -> dict[int, list[int]]:
        self._cur.execute(SQL_ELEGIDAS, (intento_id,))
        elegidas: dict[int, list[int]] = {}
        for f in self._cur.fetchall():
            elegidas.setdefault(f["pregunta_id"], []).append(f["opcion_id"])
        return elegidas

    def nuevo_intento(self, examen_id: int, inscripcion_id: int) -> int:
        self._cur.execute(SQL_NUEVO_INTENTO, (examen_id, inscripcion_id))
        return self._cur.fetchone()["intento_id"]

    def guardar_respuesta(self, intento_id: int, examen_id: int, pregunta_id: int,
                          opcion_id: int) -> bool:
        self._cur.execute(SQL_GUARDAR_RESPUESTA, (intento_id, opcion_id, pregunta_id, examen_id))
        return self._cur.fetchone() is not None

    def enviar(self, intento_id: int) -> None:
        self._cur.execute(SQL_ENVIAR, (intento_id,))

    def entregar(self, examen_id: int, inscripcion_id: int, datos: EntregaNueva) -> dict:
        self._cur.execute(SQL_ENTREGAR, (examen_id, inscripcion_id, datos.archivo_ruta,
                                         datos.archivo_tamano_bytes, datos.archivo_tipo))
        return self._cur.fetchone()
