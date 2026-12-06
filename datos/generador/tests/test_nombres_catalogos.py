from __future__ import annotations

import random
from pathlib import Path

import generar_datos as g
from nombres_catalogos import CARRERAS, sql_de_nombres
from tests.test_generador import CursorFalso

SCRIPT = Path(__file__).resolve().parents[3] / "db" / "19_nombres_catalogos.sql"


class CursorQueGuarda(CursorFalso):
    def __init__(self):
        super().__init__()
        self.inserts: list[tuple[str, tuple]] = []

    def execute(self, consulta, params=None):
        super().execute(consulta, params)
        if params is not None:
            self.inserts.append((str(consulta), params))


def test_una_carrera_por_clave_de_centro_y_12_materias():
    claves = [f"{c}-{n}" for c, _ in g.CENTROS for n in range(1, g.CARRERAS_POR_CENTRO + 1)]
    assert list(CARRERAS) == claves
    for nombre, materias in CARRERAS.values():
        assert len(materias) == g.MATERIAS_POR_CARRERA
        assert all(0 < len(x) <= 120 for x in (nombre, *materias))
        assert len(set(materias)) == len(materias)


def test_el_generador_usa_estos_nombres_sin_cambiar_claves():
    cur = CursorQueGuarda()
    g.catalogos(cur, g.Contexto(), random.Random(1))
    carreras = {p[1]: p[2] for s, p in cur.inserts if "INSERT INTO carrera" in s}
    assert carreras == {clave: nombre for clave, (nombre, _) in CARRERAS.items()}
    # Con el cursor falso los ids no empiezan en 1; se compara por orden de inserción, que es el
    # orden de las carreras (en una base limpia, M02-10 es la 10.ª materia de CCB-2).
    filas = [fila for s, fila in cur.inserts if "INSERT INTO materia" in s]
    assert [f[2] for f in filas] == [m for _, materias in CARRERAS.values() for m in materias]
    assert [f[4] for f in filas[:12]] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6]
    assert CARRERAS["CCB-2"][1][9] == "Bases de Datos Distribuidas"     # M02-10, grupo 269 de la demo
    assert CARRERAS["CCEA-2"][1][9] == "Administración de Operaciones"  # M05-10, grupo 57 de la demo


def test_el_script_sql_esta_al_dia_con_los_nombres():
    assert SCRIPT.read_text(encoding="utf-8") == sql_de_nombres()


def test_el_script_solo_cambia_nombres():
    s = sql_de_nombres()
    assert "UPDATE carrera c SET nombre = n.nombre" in s
    assert "UPDATE materia m SET nombre = n.nombre" in s
    assert s.count("UPDATE ") == 2 and "DELETE" not in s and "INSERT INTO carrera" not in s
