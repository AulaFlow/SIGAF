from __future__ import annotations

import psycopg

# El procedimiento valida cupo, carrera y duplicados (db/03), periodo vigente y
# materia no aprobada (db/16), y bloquea el grupo. Si falla, la API responde 409.
SQL_INSCRIBIR = "CALL sp_inscribir_alumno(%s, %s, NULL)"


class RepositorioInscripciones:
    def __init__(self, cur: psycopg.Cursor) -> None:
        self._cur = cur

    def inscribir(self, alumno_id: int, grupo_id: int) -> int:
        self._cur.execute(SQL_INSCRIBIR, (alumno_id, grupo_id))
        return self._cur.fetchone()["p_inscripcion"]
