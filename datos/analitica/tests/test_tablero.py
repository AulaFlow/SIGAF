"""Tablero: consultas a MongoDB (mongomock) y la app de Streamlit con AppTest."""

from pathlib import Path

import mongomock
import pytest
from streamlit.testing.v1 import AppTest

from analitica import ActividadAlumno, ProcesoETL, RegistroCalificacion, ResumenGrupo, tablero
from tests.test_analitica import FuenteFalsa, RepositorioEnMemoria

APP = str(Path(__file__).resolve().parent.parent / "tablero_app.py")
P = "2026-AGO-DIC"


class FuenteTablero(FuenteFalsa):
    def resumen_grupos(self):
        yield ResumenGrupo(1, P, 1, "BD", "Bases", 10, 8.0, 90.0, 90.0)
        yield ResumenGrupo(2, P, 1, "BD", "Bases", 30, 7.0, 80.0, 70.0)
        yield ResumenGrupo(3, P, 1, "RED", "Redes", 0, None, None, None)      # sin alumnos: se ignora
        yield ResumenGrupo(4, "2026-ENE-JUN", 1, "RED", "Redes", 20, 9.0, 100.0, 95.0)

    def actividad_alumnos(self):
        yield ActividadAlumno(1, P, 1, "CCB", 8, 2, 0, 1)
        yield ActividadAlumno(2, P, 1, "CCB", 10, 0, 0, 0)
        yield ActividadAlumno(3, P, 2, "CCEA", 0, 0, 5, 0)                    # nada entregado

    def calificaciones(self):
        for i, v in enumerate([0.0, 5.99, 6.0, 9.5, 10.0]):
            yield RegistroCalificacion(i + 1, i, P, 1, "BD", "parcial1", v)
        yield RegistroCalificacion(99, 1, "2026-ENE-JUN", 1, "RED", "final", 8.0)


@pytest.fixture
def repo():
    r = RepositorioEnMemoria(mongomock.MongoClient()["tablero"])
    ProcesoETL(r).ejecutar([FuenteTablero("A", 1, "CCB")])
    return r


def test_periodos_mas_reciente_primero(repo):
    assert tablero.periodos(repo) == [P, "2026-ENE-JUN"]


def test_asistencia_ponderada_por_alumnos(repo):
    df = tablero.asistencia_por_materia(repo, P)
    [bd] = df.to_dict("records")                    # RED en P no tiene alumnos
    assert bd["materia_clave"] == "BD" and bd["alumnos"] == 40 and bd["grupos"] == 2
    assert bd["pct_asistencia"] == pytest.approx((90 * 10 + 70 * 30) / 40)   # 75, no el promedio simple 80


def test_asistencia_todos_los_periodos_ordena_de_menor_a_mayor(repo):
    assert tablero.asistencia_por_materia(repo).materia_clave.tolist() == ["BD", "RED"]


def test_entregas_por_centro(repo):
    df = tablero.entregas_por_centro(repo, P).set_index("centro")
    assert df.loc["CCB", "tardias"] == 2 and df.loc["CCB", "alumnos_con_tardias"] == 1
    assert df.loc["CCB", "pct_tardias"] == pytest.approx(10.0)      # 2 de 20 entregadas
    assert df.loc["CCEA", "pct_tardias"] == 0.0                      # sin entregas: 0, no división entre 0


def test_distribucion_cubetas_de_medio_punto(repo):
    df = tablero.distribucion_calificaciones(repo, P)
    assert len(df) == 20 and df["calificaciones"].sum() == 5
    conteo = dict(zip(df["desde"], df["calificaciones"]))
    assert conteo[0.0] == 1 and conteo[5.5] == 1 and conteo[6.0] == 1 and conteo[9.5] == 2   # el 10 va con 9.5
    assert tablero.distribucion_calificaciones(repo, tipo="final")["calificaciones"].sum() == 1


def test_indicadores(repo):
    k = tablero.indicadores(tablero.asistencia_por_materia(repo, P), tablero.entregas_por_centro(repo, P),
                            tablero.distribucion_calificaciones(repo, P))
    assert k["calificaciones"] == 5 and k["pct_reprobadas"] == pytest.approx(40.0)
    assert k["pct_asistencia"] == pytest.approx(75.0) and k["pct_tardias"] == pytest.approx(10.0)


def test_sin_datos_no_truena():
    vacio = RepositorioEnMemoria(mongomock.MongoClient()["vacio"])
    a, e, d = (tablero.asistencia_por_materia(vacio), tablero.entregas_por_centro(vacio),
               tablero.distribucion_calificaciones(vacio))
    assert a.empty and e.empty and d["calificaciones"].sum() == 0
    assert tablero.indicadores(a, e, d) == {"calificaciones": 0, "pct_reprobadas": 0.0,
                                            "pct_asistencia": 0.0, "pct_tardias": 0.0}


def test_repositorio_desde_entorno(monkeypatch):
    monkeypatch.setenv("SIGAF_MONGO_DB", "otra")
    monkeypatch.setattr(tablero, "MongoClient", lambda *a, **k: mongomock.MongoClient())
    assert tablero.repositorio_desde_entorno().contar("resumen_grupo") == 0


# --- la app de Streamlit -------------------------------------------------------------

def _app(monkeypatch, repo) -> AppTest:
    monkeypatch.setattr(tablero, "repositorio_desde_entorno", lambda: repo)
    import streamlit as st
    st.cache_resource.clear()
    st.cache_data.clear()
    return AppTest.from_file(APP, default_timeout=30)


def test_app_muestra_indicadores_y_graficas(monkeypatch, repo):
    at = _app(monkeypatch, repo).run()
    assert not at.exception
    assert [m.label for m in at.metric] == ["Calificaciones", "Por debajo de 6.0", "Asistencia", "Entregas tardías"]
    assert at.metric[0].value == "6"                                   # todos los periodos
    at.selectbox[0].select(P).run()
    assert at.metric[0].value == "5" and at.metric[3].value == "10.0 %"
    assert [s.value for s in at.subheader] == ["Asistencia por materia", "Entregas tardías por centro académico",
                                               "Distribución de calificaciones"]


def test_app_sin_datos_avisa(monkeypatch):
    at = _app(monkeypatch, RepositorioEnMemoria(mongomock.MongoClient()["nada"])).run()
    assert not at.exception and "python -m analitica etl" in at.info[0].value
