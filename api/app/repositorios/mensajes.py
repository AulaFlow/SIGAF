"""SQL de la mensajería (#7, db/12). Todo con parámetros: nada de texto del usuario
pegado en el SQL.

"quien" son los parámetros de la persona: yo (usuario_id), alumno (alumno_id o None)
y profesor (profesor_id o None). Con None, las comparaciones dan NULL y esa parte de
la condición simplemente no se cumple.
"""

from __future__ import annotations

import psycopg

# El alumno y el profesor comparten al menos un grupo con inscripción activa.
_COMPARTEN_GRUPO = """
    EXISTS (SELECT 1 FROM grupo gc
            JOIN inscripcion ic ON ic.grupo_id = gc.grupo_id AND ic.estado = 'activa'
            WHERE gc.profesor_id = {profesor} AND ic.alumno_id = {alumno})
"""

_COMPARTEN_C = _COMPARTEN_GRUPO.format(profesor="c.profesor_id", alumno="c.alumno_id")

# Mi grupo: soy su profesor, o estoy inscrito y activo. Al profesor solo le salen
# los grupos que tienen algún alumno activo (si no, no hay con quién hablar).
_ES_MI_GRUPO = """
    ((g.profesor_id = %(profesor)s
      AND EXISTS (SELECT 1 FROM inscripcion ia
                  WHERE ia.grupo_id = g.grupo_id AND ia.estado = 'activa'))
     OR EXISTS (SELECT 1 FROM inscripcion im
                WHERE im.grupo_id = g.grupo_id AND im.alumno_id = %(alumno)s
                  AND im.estado = 'activa'))
"""

# Último mensaje y cuántos no he leído (los míos no cuentan).
_RESUMEN = """
    u.cuerpo AS ultimo_mensaje, u.enviado_en AS ultimo_enviado_en,
    (SELECT count(*) FROM mensaje x
     WHERE x.conversacion_id = c.conversacion_id AND x.remitente_id <> %(yo)s
       AND x.enviado_en > COALESCE(pc.ultimo_leido_en, '-infinity')) AS no_leidos
"""
_JOINS_RESUMEN = """
    LEFT JOIN participante_conversacion pc
           ON pc.conversacion_id = c.conversacion_id AND pc.usuario_id = %(yo)s
    LEFT JOIN LATERAL (SELECT cuerpo, enviado_en FROM mensaje
                       WHERE conversacion_id = c.conversacion_id
                       ORDER BY mensaje_id DESC LIMIT 1) u ON TRUE
"""

SQL_CHATS_DE_GRUPO = f"""
    SELECT g.grupo_id, m.nombre AS materia, g.clave, c.conversacion_id, {_RESUMEN}
    FROM grupo g
    JOIN materia m ON m.materia_id = g.materia_id
    LEFT JOIN conversacion c ON c.tipo = 'grupo' AND c.grupo_id = g.grupo_id
    {_JOINS_RESUMEN}
    WHERE {_ES_MI_GRUPO}
    ORDER BY u.enviado_en DESC NULLS LAST, m.nombre, g.clave
"""  # nosec B608: solo junta constantes de este archivo

SQL_DIRECTAS = f"""
    SELECT c.conversacion_id, c.alumno_id, c.profesor_id,
           p.nombre || ' ' || p.apellidos AS nombre_profesor, {_RESUMEN}
    FROM conversacion c
    JOIN profesor p ON p.profesor_id = c.profesor_id
    {_JOINS_RESUMEN}
    WHERE c.tipo = 'directa'
      AND (c.alumno_id = %(alumno)s OR c.profesor_id = %(profesor)s)
      AND {_COMPARTEN_C}
    ORDER BY u.enviado_en DESC NULLS LAST, c.conversacion_id
"""  # nosec B608: solo junta constantes de este archivo

# Una conversación a la que tengo acceso hoy (si no, ninguna fila: 404).
SQL_MI_CONVERSACION = f"""
    SELECT c.conversacion_id, c.tipo
    FROM conversacion c
    LEFT JOIN grupo g ON g.grupo_id = c.grupo_id
    WHERE c.conversacion_id = %(conversacion)s
      AND CASE WHEN c.tipo = 'grupo' THEN {_ES_MI_GRUPO}
               ELSE (c.alumno_id = %(alumno)s OR c.profesor_id = %(profesor)s)
                    AND {_COMPARTEN_C}
          END
"""  # nosec B608: solo junta constantes de este archivo

SQL_ES_MI_GRUPO = (
    "SELECT 1 FROM grupo g WHERE g.grupo_id = %(grupo)s AND " + _ES_MI_GRUPO  # nosec B608: constantes
)

SQL_COMPARTEN_GRUPO = (
    "SELECT "
    + _COMPARTEN_GRUPO.format(profesor="%(profesor)s", alumno="%(alumno)s")
    + " AS comparten"
)

# ON CONFLICT con los índices únicos de db/12: si ya existe, no crea otra.
SQL_ABRIR_GRUPO = """
    INSERT INTO conversacion (tipo, grupo_id) VALUES ('grupo', %s)
    ON CONFLICT (grupo_id) WHERE tipo = 'grupo' DO NOTHING
"""
SQL_CONVERSACION_DE_GRUPO = """
    SELECT conversacion_id FROM conversacion WHERE tipo = 'grupo' AND grupo_id = %s
"""
SQL_ABRIR_DIRECTA = """
    INSERT INTO conversacion (tipo, alumno_id, profesor_id) VALUES ('directa', %s, %s)
    ON CONFLICT (alumno_id, profesor_id) WHERE tipo = 'directa' DO NOTHING
"""
SQL_CONVERSACION_DIRECTA = """
    SELECT conversacion_id FROM conversacion
    WHERE tipo = 'directa' AND alumno_id = %s AND profesor_id = %s
"""

# Los más recientes primero (para el LIMIT); el servicio los voltea.
SQL_MENSAJES = """
    SELECT m.mensaje_id, m.cuerpo, m.enviado_en, m.remitente_id = %(yo)s AS es_mio,
           p.profesor_id IS NOT NULL AS de_profesor,
           p.nombre || ' ' || p.apellidos AS nombre_profesor,
           a.alumno_id AS alumno_remitente
    FROM mensaje m
    LEFT JOIN profesor p ON p.usuario_id = m.remitente_id
    LEFT JOIN alumno a   ON a.usuario_id = m.remitente_id
    WHERE m.conversacion_id = %(conversacion)s AND m.mensaje_id > %(despues_de)s
    ORDER BY m.mensaje_id DESC
    LIMIT %(limite)s
"""

SQL_ENVIAR = """
    INSERT INTO mensaje (conversacion_id, remitente_id, cuerpo) VALUES (%s, %s, %s)
    RETURNING mensaje_id, cuerpo, enviado_en
"""

SQL_MARCAR_LEIDO = """
    INSERT INTO participante_conversacion (conversacion_id, usuario_id, ultimo_leido_en)
    VALUES (%s, %s, now())
    ON CONFLICT (conversacion_id, usuario_id) DO UPDATE SET ultimo_leido_en = now()
"""

# Nombres de los alumnos de los grupos del profesor (descifrados solo para él, #6).
SQL_NOMBRES_DE_MIS_ALUMNOS = """
    SELECT DISTINCT alumno_id, nombre || ' ' || apellidos AS nombre
    FROM fn_alumnos_de_profesor(%s)
"""


class RepositorioMensajes:
    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    def chats_de_grupo(self, quien: dict) -> list[dict]:
        self._cur.execute(SQL_CHATS_DE_GRUPO, quien)
        return self._cur.fetchall()

    def directas(self, quien: dict) -> list[dict]:
        self._cur.execute(SQL_DIRECTAS, quien)
        return self._cur.fetchall()

    def mi_conversacion(self, quien: dict, conversacion_id: int) -> dict | None:
        self._cur.execute(SQL_MI_CONVERSACION, {**quien, "conversacion": conversacion_id})
        return self._cur.fetchone()

    def es_mi_grupo(self, quien: dict, grupo_id: int) -> bool:
        self._cur.execute(SQL_ES_MI_GRUPO, {**quien, "grupo": grupo_id})
        return self._cur.fetchone() is not None

    def comparten_grupo(self, alumno_id: int, profesor_id: int) -> bool:
        self._cur.execute(SQL_COMPARTEN_GRUPO, {"alumno": alumno_id, "profesor": profesor_id})
        return bool(self._cur.fetchone()["comparten"])

    def abrir_grupo(self, grupo_id: int) -> int:
        self._cur.execute(SQL_ABRIR_GRUPO, (grupo_id,))
        self._cur.execute(SQL_CONVERSACION_DE_GRUPO, (grupo_id,))
        return self._cur.fetchone()["conversacion_id"]

    def abrir_directa(self, alumno_id: int, profesor_id: int) -> int:
        self._cur.execute(SQL_ABRIR_DIRECTA, (alumno_id, profesor_id))
        self._cur.execute(SQL_CONVERSACION_DIRECTA, (alumno_id, profesor_id))
        return self._cur.fetchone()["conversacion_id"]

    def mensajes(self, quien: dict, conversacion_id: int, despues_de: int,
                 limite: int) -> list[dict]:
        self._cur.execute(SQL_MENSAJES, {**quien, "conversacion": conversacion_id,
                                         "despues_de": despues_de, "limite": limite})
        return self._cur.fetchall()

    def enviar(self, conversacion_id: int, usuario_id: int, cuerpo: str) -> dict:
        self._cur.execute(SQL_ENVIAR, (conversacion_id, usuario_id, cuerpo))
        return self._cur.fetchone()

    def marcar_leido(self, conversacion_id: int, usuario_id: int) -> None:
        self._cur.execute(SQL_MARCAR_LEIDO, (conversacion_id, usuario_id))

    def nombres_de_mis_alumnos(self, profesor_id: int) -> dict[int, str]:
        self._cur.execute(SQL_NOMBRES_DE_MIS_ALUMNOS, (profesor_id,))
        return {f["alumno_id"]: f["nombre"] for f in self._cur.fetchall()}
