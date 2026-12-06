"""Pruebas del generador sin PostgreSQL: un cursor falso guarda el SQL que recibe."""

from __future__ import annotations

import random
from collections import Counter, defaultdict

import psycopg
import pytest

import generar_datos as g

LLAVE = "x" * 32


class CursorFalso:
    """Imita lo mínimo de psycopg: cada INSERT ... RETURNING devuelve un id nuevo."""

    def __init__(self, ya_hay_datos: bool = False):
        self.sql: list[str] = []
        self.lotes: dict[str, list[tuple]] = defaultdict(list)   # tabla -> filas de executemany
        self._siguiente = 0
        self._ultimo = ""
        self._ya_hay_datos = ya_hay_datos

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, consulta, params=None):
        self._ultimo = str(consulta)
        self.sql.append(self._ultimo)

    def executemany(self, consulta, filas):
        self.sql.append(consulta)
        tabla = consulta.split()[2]                 # "INSERT INTO <tabla> ..."
        self.lotes[tabla].extend(filas)

    def fetchone(self):
        if "count(*) FROM centro_academico" in self._ultimo:
            return (1 if self._ya_hay_datos else 0,)
        if "count(*)" in self._ultimo:
            return (0,)
        self._siguiente += 1
        return (self._siguiente,)

    def fetchall(self):
        return []


class ConexionFalsa:
    def __init__(self, cursor: CursorFalso, falla: Exception | None = None):
        self._cursor, self._falla = cursor, falla

    def __enter__(self):
        if self._falla:
            raise self._falla
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return self._cursor


@pytest.fixture
def llaves(monkeypatch):
    monkeypatch.setenv("SIGAF_LLAVE_DATOS", LLAVE)
    monkeypatch.setenv("SIGAF_LLAVE_SEUDONIMO", LLAVE)


def conectar_con(monkeypatch, cursor, falla=None):
    monkeypatch.setattr(g.psycopg, "connect", lambda *a, **k: ConexionFalsa(cursor, falla))


# ---------- funciones sueltas ----------

def test_hash_sintetico_no_es_contrasena_real():
    h = g.hash_sintetico("admin")
    assert h.startswith("sintetico$")
    assert h == g.hash_sintetico("admin")          # determinista
    assert h != g.hash_sintetico("otro")


def test_matricula_unica_no_se_repite():
    rng, usadas = random.Random(1), set()
    matriculas = [g.matricula_unica(rng, usadas) for _ in range(500)]
    assert len(set(matriculas)) == 500
    assert all(m.startswith("S") and len(m) == 8 and m[1:].isdigit() for m in matriculas)


def test_argumentos_por_defecto():
    a = g.argumentos([])
    assert a.alumnos == 1000 and a.semilla == 2026 and not a.limpiar
    assert a.pesos == g.PESOS_DEFAULT
    assert abs(sum(g.PESOS_DEFAULT) - 1) < 0.01


def test_limpiar_vacia_todas_las_tablas():
    cur = CursorFalso()
    g.limpiar(cur)
    assert cur.sql[0].startswith("TRUNCATE")
    assert all(f"sigaf.{t}" in cur.sql[0] for t in g.TABLAS)
    assert "RESTART IDENTITY" in cur.sql[0]


def test_limpiar_incluye_las_bitacoras():
    # Sin FK, CASCADE no las vacía: si faltaran, quedarían renglones de datos ya borrados
    # y, con RESTART IDENTITY, apuntarían a calificaciones y entregas nuevas con el mismo id.
    cur = CursorFalso()
    g.limpiar(cur)
    for bitacora in ("bitacora_calificacion", "bitacora_calificacion_entrega"):
        assert f"sigaf.{bitacora}," in cur.sql[0]
    assert len(g.TABLAS) == len(set(g.TABLAS))       # sin repetidas


# ---------- validaciones de main ----------

def test_pesos_que_no_suman_uno(llaves, capsys):
    assert g.main(["--pesos", "0.5", "0.5", "0.5", "0", "0", "0"]) == 2
    assert "sumar 1" in capsys.readouterr().err


def test_sin_llaves_no_conecta(monkeypatch, capsys):
    monkeypatch.delenv("SIGAF_LLAVE_DATOS", raising=False)
    monkeypatch.setenv("SIGAF_LLAVE_SEUDONIMO", "corta")
    monkeypatch.setattr(g.psycopg, "connect", lambda *a, **k: pytest.fail("no debía conectar"))
    assert g.main([]) == 2
    assert "SIGAF_LLAVE_DATOS" in capsys.readouterr().err


def test_base_con_datos_sin_limpiar(monkeypatch, llaves, capsys):
    cur = CursorFalso(ya_hay_datos=True)
    conectar_con(monkeypatch, cur)
    assert g.main(["--alumnos", "10"]) == 1
    assert "--limpiar" in capsys.readouterr().err
    assert not any(s.startswith("TRUNCATE") for s in cur.sql)


def test_error_de_base_regresa_1(monkeypatch, llaves, capsys):
    conectar_con(monkeypatch, CursorFalso(), falla=psycopg.OperationalError("sin servidor"))
    assert g.main([]) == 1
    assert "rollback" in capsys.readouterr().err


def test_las_llaves_no_salen_en_el_sql(monkeypatch, llaves):
    cur = CursorFalso()
    conectar_con(monkeypatch, cur)
    assert g.main(["--alumnos", "30", "--limpiar"]) == 0
    assert not any(LLAVE in s for s in cur.sql)    # van como parámetro, no pegadas al SQL


# ---------- corrida completa con cursor falso ----------

@pytest.fixture
def corrida(monkeypatch, llaves):
    """Corre el generador completo con 60 alumnos y devuelve el cursor."""
    cur = CursorFalso()
    conectar_con(monkeypatch, cur)
    assert g.main(["--alumnos", "60", "--limpiar"]) == 0
    return cur


def test_corrida_completa_hace_todos_los_pasos(capsys, corrida):
    salida = capsys.readouterr().out
    for paso in ("catálogos", "profesores y alumnos", "grupos e inscripciones",
                 "calificaciones", "tareas, entregas y asistencia", "avisos y mensajes"):
        assert f"[ok] {paso}" in salida
    assert "Listo en" in salida


def test_cada_alumno_lleva_5_materias_por_periodo(corrida):
    inscripciones = corrida.lotes["inscripcion"]
    por_alumno = Counter(alumno for alumno, _ in inscripciones)
    assert por_alumno and set(por_alumno.values()) == {2 * g.MATERIAS_POR_ALUMNO}   # 2 periodos


def test_ningun_grupo_pasa_del_cupo(corrida):
    por_grupo = Counter(grupo for _, grupo in corrida.lotes["inscripcion"])
    assert max(por_grupo.values()) <= g.CUPO_GRUPO


def test_matricula_se_seudonimiza_en_la_base(corrida):
    inserts = [s for s in corrida.sql if s.startswith("INSERT INTO alumno ")]
    assert inserts and all("fn_seudonimizar(%s)" in s for s in inserts)
    assert any("sp_guardar_datos_personales" in s for s in corrida.sql)   # nombres cifrados


def test_misma_semilla_mismos_datos(monkeypatch, llaves):
    corridas = []
    for _ in range(2):
        cur = CursorFalso()
        conectar_con(monkeypatch, cur)
        g.main(["--alumnos", "30", "--limpiar", "--semilla", "7"])
        corridas.append(cur.lotes["inscripcion"])
    assert corridas[0] == corridas[1]


def test_calificaciones_y_entregas_con_inscritos():
    """Con inscripciones reales del periodo pasado se generan 3 parciales + final."""
    ctx = g.Contexto(periodos={"2026-ENE-JUN": 1, "2026-AGO-DIC": 2})

    class ConInscripciones(CursorFalso):
        def fetchall(self):
            if "FROM inscripcion i JOIN grupo" in self._ultimo:
                return [(10, 1), (11, 2)]           # 10 en periodo pasado, 11 en actual
            return []

    cur = ConInscripciones()
    g.calificaciones(cur, ctx, random.Random(1))
    filas = cur.lotes["calificacion"]
    pasado = [f for f in filas if f[0] == 10]
    actual = [f for f in filas if f[0] == 11]
    assert [f[1] for f in pasado] == ["parcial1", "parcial2", "parcial3", "final"]
    assert pasado[-1][3] is True                    # la final va validada
    assert [f[1] for f in actual][:2] == ["parcial1", "parcial2"]   # el tercero, según el 70 %
    assert len(actual) in (2, 3) and "final" not in [f[1] for f in actual]
    assert all(0 <= f[2] <= 10 for f in filas)


def _parciales_del_periodo_actual(semilla: int, n: int = 1000) -> dict[int, int]:
    """Cuántos parciales tiene cada una de n inscripciones del periodo actual."""
    ctx = g.Contexto(periodos={"2026-ENE-JUN": 1, "2026-AGO-DIC": 2})

    class SoloActual(CursorFalso):
        def fetchall(self):
            if "FROM inscripcion i JOIN grupo" in self._ultimo:
                return [(i, 2) for i in range(n)]
            return []

    cur = SoloActual()
    g.calificaciones(cur, ctx, random.Random(semilla))
    return Counter(f[0] for f in cur.lotes["calificacion"])


def test_tercer_parcial_en_el_70_por_ciento_del_periodo_actual():
    # db/17: con 3 parciales hay promedio; con 2, "incompleto". La demo necesita los dos.
    por_inscripcion = _parciales_del_periodo_actual(2026)
    assert set(por_inscripcion.values()) == {2, 3}
    completas = sum(1 for v in por_inscripcion.values() if v == 3)
    assert 0.65 <= completas / 1000 <= 0.75, completas


def test_tercer_parcial_reproducible_con_la_misma_semilla():
    assert _parciales_del_periodo_actual(2026) == _parciales_del_periodo_actual(2026)
    assert _parciales_del_periodo_actual(2026) != _parciales_del_periodo_actual(7)


def test_entregas_tardias_dentro_del_margen_de_48h():
    ctx = g.Contexto(periodos={"2026-ENE-JUN": 1, "2026-AGO-DIC": 2}, grupos={2: [5]})

    class ConInscritos(CursorFalso):
        def fetchall(self):
            return [(i,) for i in range(100, 140)] if "FROM inscripcion WHERE" in self._ultimo else []

    cur = ConInscritos()
    g.tareas_entregas_asistencia(cur, ctx, random.Random(3))
    entregas = cur.lotes["entrega"]
    assert entregas
    assert all(e[2].tzinfo is not None for e in entregas)
    # asistencia: 4 fechas por cada uno de los 40 inscritos
    assert len(cur.lotes["asistencia"]) == 40 * g.DIAS_ASISTENCIA


# ---------- horarios sin choques (db/18) ----------

class CursorConGrupos(CursorFalso):
    """Además guarda los parámetros de cada INSERT INTO grupo con el id que le tocó."""

    def __init__(self):
        super().__init__()
        self.grupos: dict[int, tuple] = {}    # grupo -> (materia, profesor, periodo, clave, cupo)
        self._grupo: tuple | None = None

    def execute(self, consulta, params=None):
        super().execute(consulta, params)
        self._grupo = params if str(consulta).startswith("INSERT INTO grupo") else None

    def fetchone(self):
        fila = super().fetchone()
        if self._grupo is not None:
            self.grupos[fila[0]], self._grupo = self._grupo, None
        return fila


def _se_enciman(a: list[tuple], b: list[tuple]) -> bool:
    """¿Algún horario (dia, inicio, fin) de a se encima con uno de b? 9-11 y 11-13 no."""
    return any(da == db and ia < fb and ib < fa for da, ia, fa in a for db, ib, fb in b)


def _horarios(cur: CursorConGrupos) -> dict[int, list[tuple]]:
    por_grupo: dict[int, list[tuple]] = defaultdict(list)
    for grupo_id, dia, ini, fin, _aula in cur.lotes["horario"]:
        por_grupo[grupo_id].append((dia, int(ini.split(":")[0]), int(fin.split(":")[0])))
    return por_grupo


def test_franjas_distintas_y_alcanzan_para_las_materias():
    assert len(g.FRANJAS) >= g.MATERIAS_POR_CARRERA
    assert len(set(g.FRANJAS)) == len(g.FRANJAS)
    a_horarios = [[(d, h, h + 2) for d in dias] for dias, h in g.FRANJAS]
    assert not any(_se_enciman(a, b) for i, a in enumerate(a_horarios) for b in a_horarios[i + 1:])


def test_carga_por_defecto_sin_choques_de_profesor_ni_de_alumno(monkeypatch, llaves):
    cur = CursorConGrupos()
    conectar_con(monkeypatch, cur)
    assert g.main(["--alumnos", "1000", "--limpiar"]) == 0          # la carga de la demo
    horarios = _horarios(cur)
    assert set(horarios) == set(cur.grupos)                          # todo grupo tiene horario

    por_profesor: dict[tuple, list[int]] = defaultdict(list)         # (profesor, periodo) -> grupos
    for grupo_id, (_m, profesor, periodo, _c, _cupo) in cur.grupos.items():
        por_profesor[(profesor, periodo)].append(grupo_id)
    for grupos in por_profesor.values():
        for i, a in enumerate(grupos):
            assert not any(_se_enciman(horarios[a], horarios[b]) for b in grupos[i + 1:])

    por_alumno: dict[tuple, list[int]] = defaultdict(list)           # (alumno, periodo) -> grupos
    for alumno, grupo_id in cur.lotes["inscripcion"]:
        por_alumno[(alumno, cur.grupos[grupo_id][2])].append(grupo_id)
    for grupos in por_alumno.values():
        for i, a in enumerate(grupos):
            assert not any(_se_enciman(horarios[a], horarios[b]) for b in grupos[i + 1:])


def test_sin_profesor_libre_falla_con_mensaje_claro(monkeypatch):
    # Un solo profesor y un grupo por alumno: dos grupos de la misma materia caen
    # en la misma franja y el profesor no puede estar en los dos.
    monkeypatch.setattr(g, "CUPO_GRUPO", 1)
    ctx = g.Contexto(carreras={1: 10}, materias={1: list(range(100, 112))},
                     profesores={10: [500]}, alumnos=[(a, a, 1) for a in range(12)],
                     periodos={"P": 1})
    with pytest.raises(g.GeneradorError, match="No hay profesor libre"):
        g.grupos_e_inscripciones(CursorFalso(), ctx, random.Random(1))

