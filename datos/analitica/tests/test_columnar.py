"""DuckDB y pandas dan los mismos indicadores; el script de comparación arma su reporte.

Sin PostgreSQL: el catálogo ``pg.sigaf`` se crea en memoria con DuckDB a partir
de DataFrames, así se prueban exactamente las mismas consultas SQL que se
mandan por ATTACH. La prueba contra PostgreSQL real se salta si no hay base.
"""

import os
from decimal import Decimal

import pandas as pd
import pytest

from analitica import comparar
from analitica.columnar import CONSULTAS, TABLAS, AnaliticaDuckDB, diferencias, todas_pandas


@pytest.fixture
def tablas() -> dict[str, pd.DataFrame]:
    # 2 materias en 2026-AGO-DIC (grupos 1 y 2) y 1 en 2026-ENE-JUN (grupo 3)
    t = {
        "periodo": pd.DataFrame({"periodo_id": [1, 2], "clave": ["2026-AGO-DIC", "2026-ENE-JUN"]}),
        "materia": pd.DataFrame({"materia_id": [10, 20], "clave": ["BD", "RED"], "nombre": ["Bases", "Redes"]}),
        "grupo": pd.DataFrame({"grupo_id": [1, 2, 3], "materia_id": [10, 20, 10], "periodo_id": [1, 1, 2]}),
        "inscripcion": pd.DataFrame({"inscripcion_id": [100, 101, 102, 103], "grupo_id": [1, 1, 2, 3]}),
        "asistencia": pd.DataFrame({
            "inscripcion_id": [100, 100, 100, 100, 101, 102, 102, 103],
            "estado": ["presente", "falta", "retardo", "justificada", "falta", "presente", "presente", "falta"]}),
        "tarea": pd.DataFrame({"tarea_id": [1, 2, 3], "grupo_id": [1, 2, 3]}),
        "entrega": pd.DataFrame({"tarea_id": [1, 1, 2, 3], "estado": ["a_tiempo", "tardia", "tardia", "a_tiempo"]}),
        "calificacion": pd.DataFrame({"inscripcion_id": [100, 101, 102, 103, 100],
                                      "valor": [10.0, 9.5, 5.99, 0.0, 6.0]}),
    }
    assert set(t) == set(TABLAS)
    return t


@pytest.fixture
def duck(tablas):
    with AnaliticaDuckDB.desde_dataframes(tablas) as d:
        yield d


def test_asistencia_por_materia(duck):
    df = duck.consultar("asistencia_por_materia")
    fila = df[(df.periodo == "2026-AGO-DIC") & (df.materia_clave == "BD")].iloc[0]
    assert fila.registros == 5 and fila.pct_asistencia == pytest.approx(60.0)   # 3 de 5 no son falta
    assert df[df.materia_clave == "RED"].iloc[0].pct_asistencia == 100.0
    assert len(df) == 3


def test_entregas_por_materia(duck):
    df = duck.consultar("entregas_por_materia")
    bd = df[(df.periodo == "2026-AGO-DIC") & (df.materia_clave == "BD")].iloc[0]
    assert (bd.a_tiempo, bd.tardias, bd.pct_tardias) == (1, 1, 50.0)


def test_distribucion_pone_el_10_en_la_ultima_cubeta(duck):
    df = duck.consultar("distribucion_calificaciones")
    ago = df[df.periodo == "2026-AGO-DIC"].set_index("cubeta")["calificaciones"].to_dict()
    assert ago == {9: 2, 5: 1, 6: 1}           # 10.0 y 9.5 -> 9; 5.99 -> 5; 6.0 -> 6
    assert df[df.periodo == "2026-ENE-JUN"].cubeta.tolist() == [0]


def test_duckdb_y_pandas_dan_lo_mismo(duck, tablas):
    assert diferencias(duck.todas(), todas_pandas(tablas)) == []


def test_diferencias_detecta_resultados_distintos(duck, tablas):
    pandas = todas_pandas(tablas)
    pandas["entregas_por_materia"].loc[0, "tardias"] += 1
    assert diferencias(duck.todas(), pandas) == ["entregas_por_materia"]


def test_tabla_desconocida_se_rechaza():
    with pytest.raises(ValueError, match="desconocida"):
        AnaliticaDuckDB.desde_dataframes({"usuario; DROP": pd.DataFrame({"x": [1]})})


def test_las_consultas_solo_usan_tablas_permitidas_al_etl():
    for sql in CONSULTAS.values():
        usadas = {p.split()[0] for p in sql.split("pg.sigaf.")[1:]}
        assert usadas <= set(TABLAS)


# --- script de comparación ------------------------------------------------------

class CursorFalso:
    """Devuelve las tablas en el orden de TABLAS (el mismo en que leer_tablas las pide)."""

    def __init__(self, tablas):
        self._pendientes = [tablas[n] for n in TABLAS]
        self._actual = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return None

    def execute(self, consulta):
        self._actual = self._pendientes.pop(0)

    def fetchall(self):
        filas = list(self._actual.itertuples(index=False, name=None))
        if "valor" in self._actual:                      # psycopg devuelve NUMERIC como Decimal
            filas = [(i, Decimal(str(v))) for i, v in filas]
        return filas


class ConexionFalsa:
    def __init__(self, tablas):
        self.tablas = tablas
        self.read_only = False

    def cursor(self):
        return CursorFalso(self.tablas)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return None


def test_leer_tablas_convierte_decimal(tablas):
    leidas = comparar.leer_tablas(ConexionFalsa(tablas))
    assert leidas["calificacion"]["valor"].dtype == float
    assert list(leidas["materia"].columns) == list(TABLAS["materia"])


def test_cronometrar_usa_la_mediana():
    llamadas = []
    segundos, resultado = comparar.cronometrar(lambda: llamadas.append(1) or len(llamadas), 3)
    assert resultado == 3 and segundos >= 0


def test_medir_y_reporte(duck, tablas):
    mediciones, distintas, leidas = comparar.medir(duck, ConexionFalsa(tablas), repeticiones=2)
    assert distintas == [] and len(mediciones) == 5
    texto = comparar.reporte(mediciones, distintas, leidas, 2)
    assert "DuckDB + ATTACH" in texto and "Resultados iguales en DuckDB y pandas: sí" in texto
    assert "calificacion 5" in texto


def test_main_completo_sin_postgres(monkeypatch, tablas, capsys):
    monkeypatch.setattr(comparar.AnaliticaDuckDB, "desde_postgres",
                        classmethod(lambda cls, dsn: cls.desde_dataframes(tablas)))
    monkeypatch.setattr(comparar.psycopg, "connect", lambda dsn: ConexionFalsa(tablas))
    assert comparar.main(["--dsn", "postgresql://x@y/z", "--repeticiones", "1"]) == 0
    assert "pandas tarda" in capsys.readouterr().out


def test_main_reporta_error_de_conexion(monkeypatch, capsys):
    def falla(cls, dsn):
        raise comparar.duckdb.IOException("no se pudo conectar")
    monkeypatch.setattr(comparar.AnaliticaDuckDB, "desde_postgres", classmethod(falla))
    assert comparar.main(["--dsn", "postgresql://x@y/z"]) == 1
    assert "no se pudo conectar" in capsys.readouterr().err


# --- contra PostgreSQL real (se salta sin base) ---------------------------------

DSN = os.environ.get("SIGAF_DSN_ETL_PRUEBAS")


@pytest.mark.skipif(not DSN, reason="sin base de pruebas (SIGAF_DSN_ETL_PRUEBAS)")
def test_attach_real_coincide_con_pandas():
    import psycopg

    with AnaliticaDuckDB.desde_postgres(DSN) as duck_pg, psycopg.connect(DSN) as conn:
        conn.read_only = True
        _, distintas, leidas = comparar.medir(duck_pg, conn, repeticiones=1)
    assert distintas == [] and len(leidas["calificacion"]) > 0
