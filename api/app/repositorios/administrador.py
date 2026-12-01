from __future__ import annotations

import psycopg

# Para saber en qué fragmento vive un grupo o un alumno (el admin no tiene centro).
# Regresan listas para poder usarse con BaseDistribuida.en_todos().
SQL_CENTRO_DEL_GRUPO = "SELECT centro_academico_id FROM grupo WHERE grupo_id = %s"

# alumno no tiene centro_academico_id: lo toma de su carrera (catálogo replicado).
SQL_CENTRO_DEL_ALUMNO = """
    SELECT c.centro_academico_id
    FROM alumno a JOIN carrera c ON c.carrera_id = a.carrera_id
    WHERE a.alumno_id = %s
"""

# SECURITY DEFINER (db/05): descifra nombre y apellidos con la llave de la sesión.
SQL_DATOS_ALUMNO = "SELECT alumno_id, matricula, nombre, apellidos FROM fn_datos_alumno(%s)"


class RepositorioAdministrador:
    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    def centros_del_grupo(self, grupo_id: int) -> list[int]:
        self._cur.execute(SQL_CENTRO_DEL_GRUPO, (grupo_id,))
        return [f["centro_academico_id"] for f in self._cur.fetchall()]

    def centros_del_alumno(self, alumno_id: int) -> list[int]:
        self._cur.execute(SQL_CENTRO_DEL_ALUMNO, (alumno_id,))
        return [f["centro_academico_id"] for f in self._cur.fetchall()]

    def datos_alumno(self, alumno_id: int) -> dict | None:
        self._cur.execute(SQL_DATOS_ALUMNO, (alumno_id,))
        return self._cur.fetchone()


# ------------------------------------------------- administración académica (#62, M09)
# Catálogos replicados (rol, carrera, materia, periodo, centro_academico): cualquier
# fragmento sirve. usuario también es replicado: se escribe en TODOS (2PC).
# alumno, profesor, grupo y horario: solo en el fragmento de su centro.

SQL_CENTRO_DE_CARRERA = "SELECT centro_academico_id FROM carrera WHERE carrera_id = %s"
SQL_CENTRO_EXISTE = ("SELECT centro_academico_id FROM centro_academico "
                     "WHERE centro_academico_id = %s")
SQL_CENTRO_DE_MATERIA = """
    SELECT c.centro_academico_id
    FROM materia m JOIN carrera c ON c.carrera_id = m.carrera_id
    WHERE m.materia_id = %s
"""
SQL_CENTROS_DEL_PROFESOR = "SELECT centro_academico_id FROM profesor WHERE profesor_id = %s"

SQL_CARRERAS = ("SELECT carrera_id, clave, nombre, centro_academico_id FROM carrera "
                "ORDER BY carrera_id")
SQL_PERIODOS = ("SELECT periodo_id, clave, fecha_inicio, fecha_fin FROM periodo "
                "ORDER BY fecha_inicio")
SQL_MATERIAS = """
    SELECT materia_id, carrera_id, clave, nombre, creditos, semestre_sugerido FROM materia
    WHERE (%(carrera)s::int IS NULL OR carrera_id = %(carrera)s)
    ORDER BY materia_id
"""

# El rol se busca por nombre: los ids de rol no se escriben a mano en el código.
SQL_INSERTAR_USUARIO = """
    INSERT INTO usuario (correo, hash_contrasena, rol_id)
    SELECT %s, %s, rol_id FROM rol WHERE nombre = %s
    RETURNING usuario_id
"""
# La copia en los otros fragmentos lleva el MISMO usuario_id (los rangos de id de A y
# B no se enciman, datos/reparto), así el login lo encuentra igual en cualquiera.
SQL_COPIAR_USUARIO = """
    INSERT INTO usuario (usuario_id, correo, hash_contrasena, rol_id)
    SELECT %s, %s, %s, rol_id FROM rol WHERE nombre = %s
"""
# COALESCE: lo que llega en None se queda como estaba. RETURNING para saber que el
# usuario sí está en ese fragmento (si falta, los fragmentos no cuadran).
SQL_ACTUALIZAR_USUARIO = """
    UPDATE usuario
    SET correo = COALESCE(%s, correo),
        hash_contrasena = COALESCE(%s, hash_contrasena),
        activo = COALESCE(%s, activo)
    WHERE usuario_id = %s
    RETURNING usuario_id
"""

SQL_INSERTAR_ALUMNO = """
    INSERT INTO alumno (usuario_id, carrera_id, matricula, semestre)
    VALUES (%s, %s, fn_seudonimizar(%s), %s)
    RETURNING alumno_id
"""
SQL_GUARDAR_DATOS_PERSONALES = "CALL sp_guardar_datos_personales(%s, %s, %s)"
SQL_ACTUALIZAR_ALUMNO = """
    UPDATE alumno SET semestre = COALESCE(%s, semestre)
    WHERE alumno_id = %s
    RETURNING usuario_id
"""
_SELECT_ALUMNO = """
    SELECT a.alumno_id, a.usuario_id, u.correo, u.activo, a.carrera_id,
           c.nombre AS carrera, c.centro_academico_id, a.semestre
    FROM alumno a
    JOIN usuario u ON u.usuario_id = a.usuario_id
    JOIN carrera c ON c.carrera_id = a.carrera_id
"""
SQL_ALUMNO = _SELECT_ALUMNO + " WHERE a.alumno_id = %s"
SQL_LISTAR_ALUMNOS = _SELECT_ALUMNO + """
    WHERE a.alumno_id > %(desde)s
      AND (%(carrera)s::int IS NULL OR a.carrera_id = %(carrera)s)
      AND (%(activo)s::bool IS NULL OR u.activo = %(activo)s)
    ORDER BY a.alumno_id
    LIMIT %(limite)s
"""

SQL_INSERTAR_PROFESOR = """
    INSERT INTO profesor (usuario_id, centro_academico_id, num_empleado, nombre, apellidos)
    VALUES (%s, %s, %s, %s, %s)
    RETURNING profesor_id
"""
SQL_ACTUALIZAR_PROFESOR = """
    UPDATE profesor
    SET num_empleado = COALESCE(%s, num_empleado),
        nombre = COALESCE(%s, nombre),
        apellidos = COALESCE(%s, apellidos)
    WHERE profesor_id = %s
    RETURNING usuario_id
"""
_SELECT_PROFESOR = """
    SELECT p.profesor_id, p.usuario_id, u.correo, u.activo, p.centro_academico_id,
           p.num_empleado, p.nombre, p.apellidos
    FROM profesor p
    JOIN usuario u ON u.usuario_id = p.usuario_id
"""
SQL_PROFESOR = _SELECT_PROFESOR + " WHERE p.profesor_id = %s"
SQL_LISTAR_PROFESORES = _SELECT_PROFESOR + """
    WHERE p.profesor_id > %(desde)s
      AND (%(centro)s::int IS NULL OR p.centro_academico_id = %(centro)s)
      AND (%(activo)s::bool IS NULL OR u.activo = %(activo)s)
    ORDER BY p.profesor_id
    LIMIT %(limite)s
"""

# centro_academico_id del grupo lo pone el trigger trg_grupo_centro (db/03).
SQL_INSERTAR_GRUPO = """
    INSERT INTO grupo (materia_id, profesor_id, periodo_id, clave, cupo)
    VALUES (%s, %s, %s, %s, %s)
    RETURNING grupo_id
"""
SQL_INSERTAR_HORARIO = """
    INSERT INTO horario (grupo_id, dia_semana, hora_inicio, hora_fin, aula)
    VALUES (%s, %s, %s, %s, %s)
    RETURNING horario_id
"""
SQL_ACTUALIZAR_GRUPO = """
    UPDATE grupo
    SET profesor_id = COALESCE(%s, profesor_id),
        clave = COALESCE(%s, clave),
        cupo = COALESCE(%s, cupo)
    WHERE grupo_id = %s
    RETURNING grupo_id
"""
_SELECT_GRUPO = """
    SELECT g.grupo_id, g.materia_id, m.nombre AS materia, g.periodo_id,
           pe.clave AS periodo, g.profesor_id, p.nombre || ' ' || p.apellidos AS profesor,
           g.centro_academico_id, g.clave, g.cupo,
           (SELECT count(*) FROM inscripcion i
            WHERE i.grupo_id = g.grupo_id AND i.estado = 'activa') AS inscritos
    FROM grupo g
    JOIN materia m ON m.materia_id = g.materia_id
    JOIN periodo pe ON pe.periodo_id = g.periodo_id
    JOIN profesor p ON p.profesor_id = g.profesor_id
"""
SQL_GRUPO = _SELECT_GRUPO + " WHERE g.grupo_id = %s"
SQL_LISTAR_GRUPOS = _SELECT_GRUPO + """
    WHERE g.grupo_id > %(desde)s
      AND (%(periodo)s::int IS NULL OR g.periodo_id = %(periodo)s)
      AND (%(materia)s::int IS NULL OR g.materia_id = %(materia)s)
      AND (%(profesor)s::bigint IS NULL OR g.profesor_id = %(profesor)s)
    ORDER BY g.grupo_id
    LIMIT %(limite)s
"""
SQL_HORARIOS_DEL_GRUPO = """
    SELECT horario_id, dia_semana, hora_inicio, hora_fin, aula FROM horario
    WHERE grupo_id = %s ORDER BY dia_semana, hora_inicio
"""


class RepositorioAdministracion:
    """SQL del CRUD del administrador (#62). Solo SQL con parámetros %s, sin lógica."""

    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    def _uno(self, sql: str, parametros: tuple | dict) -> dict | None:
        self._cur.execute(sql, parametros)
        return self._cur.fetchone()

    def _varios(self, sql: str, parametros: tuple | dict = ()) -> list[dict]:
        self._cur.execute(sql, parametros)
        return self._cur.fetchall()

    def _centros(self, sql: str, id_: int) -> list[int]:
        return [f["centro_academico_id"] for f in self._varios(sql, (id_,))]

    # -- catálogos
    def centro_de_carrera(self, carrera_id: int) -> list[int]:
        return self._centros(SQL_CENTRO_DE_CARRERA, carrera_id)

    def centro(self, centro_academico_id: int) -> list[int]:
        return self._centros(SQL_CENTRO_EXISTE, centro_academico_id)

    def centro_de_materia(self, materia_id: int) -> list[int]:
        return self._centros(SQL_CENTRO_DE_MATERIA, materia_id)

    def centros_del_profesor(self, profesor_id: int) -> list[int]:
        return self._centros(SQL_CENTROS_DEL_PROFESOR, profesor_id)

    def carreras(self) -> list[dict]:
        return self._varios(SQL_CARRERAS)

    def periodos(self) -> list[dict]:
        return self._varios(SQL_PERIODOS)

    def materias(self, carrera_id: int | None) -> list[dict]:
        return self._varios(SQL_MATERIAS, {"carrera": carrera_id})

    # -- usuario (replicado)
    def insertar_usuario(self, correo: str, hash_contrasena: str, rol: str) -> int:
        return self._uno(SQL_INSERTAR_USUARIO, (correo, hash_contrasena, rol))["usuario_id"]

    def copiar_usuario(self, usuario_id: int, correo: str, hash_contrasena: str,
                       rol: str) -> None:
        self._cur.execute(SQL_COPIAR_USUARIO, (usuario_id, correo, hash_contrasena, rol))

    def actualizar_usuario(self, usuario_id: int, correo: str | None,
                           hash_contrasena: str | None, activo: bool | None) -> bool:
        fila = self._uno(SQL_ACTUALIZAR_USUARIO, (correo, hash_contrasena, activo, usuario_id))
        return fila is not None

    # -- alumno
    def insertar_alumno(self, usuario_id: int, carrera_id: int, matricula: str,
                        semestre: int) -> int:
        fila = self._uno(SQL_INSERTAR_ALUMNO, (usuario_id, carrera_id, matricula, semestre))
        return fila["alumno_id"]

    def guardar_datos_personales(self, alumno_id: int, nombre: str, apellidos: str) -> None:
        self._cur.execute(SQL_GUARDAR_DATOS_PERSONALES, (alumno_id, nombre, apellidos))

    def actualizar_alumno(self, alumno_id: int, semestre: int | None) -> int | None:
        fila = self._uno(SQL_ACTUALIZAR_ALUMNO, (semestre, alumno_id))
        return None if fila is None else fila["usuario_id"]

    def alumno(self, alumno_id: int) -> dict | None:
        return self._uno(SQL_ALUMNO, (alumno_id,))

    def alumnos(self, carrera_id: int | None, activo: bool | None, desde: int,
                limite: int) -> list[dict]:
        return self._varios(SQL_LISTAR_ALUMNOS, {"carrera": carrera_id, "activo": activo,
                                                 "desde": desde, "limite": limite})

    # -- profesor
    def insertar_profesor(self, usuario_id: int, centro_academico_id: int, num_empleado: str,
                          nombre: str, apellidos: str) -> int:
        fila = self._uno(SQL_INSERTAR_PROFESOR, (usuario_id, centro_academico_id, num_empleado,
                                                 nombre, apellidos))
        return fila["profesor_id"]

    def actualizar_profesor(self, profesor_id: int, num_empleado: str | None,
                            nombre: str | None, apellidos: str | None) -> int | None:
        fila = self._uno(SQL_ACTUALIZAR_PROFESOR, (num_empleado, nombre, apellidos, profesor_id))
        return None if fila is None else fila["usuario_id"]

    def profesor(self, profesor_id: int) -> dict | None:
        return self._uno(SQL_PROFESOR, (profesor_id,))

    def profesores(self, centro_academico_id: int | None, activo: bool | None, desde: int,
                   limite: int) -> list[dict]:
        return self._varios(SQL_LISTAR_PROFESORES, {"centro": centro_academico_id,
                                                    "activo": activo, "desde": desde,
                                                    "limite": limite})

    # -- grupo y horario
    def insertar_grupo(self, materia_id: int, profesor_id: int, periodo_id: int, clave: str,
                       cupo: int) -> int:
        fila = self._uno(SQL_INSERTAR_GRUPO, (materia_id, profesor_id, periodo_id, clave, cupo))
        return fila["grupo_id"]

    def insertar_horario(self, grupo_id: int, dia_semana: int, hora_inicio: object,
                         hora_fin: object, aula: str | None) -> int:
        fila = self._uno(SQL_INSERTAR_HORARIO, (grupo_id, dia_semana, hora_inicio, hora_fin,
                                                aula))
        return fila["horario_id"]

    def actualizar_grupo(self, grupo_id: int, profesor_id: int | None, clave: str | None,
                         cupo: int | None) -> bool:
        return self._uno(SQL_ACTUALIZAR_GRUPO, (profesor_id, clave, cupo, grupo_id)) is not None

    def grupo(self, grupo_id: int) -> dict | None:
        return self._uno(SQL_GRUPO, (grupo_id,))

    def grupos(self, periodo_id: int | None, materia_id: int | None, profesor_id: int | None,
               desde: int, limite: int) -> list[dict]:
        return self._varios(SQL_LISTAR_GRUPOS, {"periodo": periodo_id, "materia": materia_id,
                                                "profesor": profesor_id, "desde": desde,
                                                "limite": limite})

    def horarios(self, grupo_id: int) -> list[dict]:
        return self._varios(SQL_HORARIOS_DEL_GRUPO, (grupo_id,))
