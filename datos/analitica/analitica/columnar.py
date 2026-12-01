"""Analítica columnar con DuckDB leyendo PostgreSQL directamente (ATTACH).

DuckDB carga la extensión ``postgres`` y "monta" un fragmento como el catálogo
``pg`` en modo solo lectura: ``pg.sigaf.calificacion`` es la tabla de PostgreSQL.
Las consultas se escriben en SQL normal; DuckDB trae solo las columnas que usa
(``COPY ... TO STDOUT`` binario) y agrega con su motor columnar y vectorizado.

Las mismas tres consultas existen también en pandas (``*_pandas``) para que
``comparar.py`` mida tiempos y verifique que ambos motores dan lo mismo.

Indicadores (los mismos del tablero):
  - asistencia por materia   (% de registros de asistencia que no son falta)
  - entregas por materia     (a tiempo, tardías y % de tardías)
  - distribución de calificaciones (cubetas de 1 punto: 0-1, ..., 9-10)
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import TracebackType
from typing import Self

import duckdb
import numpy as np
import pandas as pd

# Tablas y columnas que necesitan las consultas (todas legibles por sigaf_etl, db/05_seguridad.sql)
TABLAS: dict[str, tuple[str, ...]] = {
    "periodo": ("periodo_id", "clave"),
    "materia": ("materia_id", "clave", "nombre"),
    "grupo": ("grupo_id", "materia_id", "periodo_id"),
    "inscripcion": ("inscripcion_id", "grupo_id"),
    "asistencia": ("inscripcion_id", "estado"),
    "tarea": ("tarea_id", "grupo_id"),
    "entrega": ("tarea_id", "estado"),
    "calificacion": ("inscripcion_id", "valor"),
}


CONSULTAS: dict[str, str] = {
    "asistencia_por_materia": """
        SELECT p.clave AS periodo, m.clave AS materia_clave, m.nombre AS materia,
               count(*) AS registros,
               100.0 * count(*) FILTER (WHERE s.estado <> 'falta') / CAST(count(*) AS DOUBLE) AS pct_asistencia
        FROM pg.sigaf.asistencia s
        JOIN pg.sigaf.inscripcion i ON i.inscripcion_id = s.inscripcion_id
        JOIN pg.sigaf.grupo g ON g.grupo_id = i.grupo_id
        JOIN pg.sigaf.materia m ON m.materia_id = g.materia_id
        JOIN pg.sigaf.periodo p ON p.periodo_id = g.periodo_id
        GROUP BY p.clave, m.clave, m.nombre
        ORDER BY periodo, materia_clave
    """,
    "entregas_por_materia": """
        SELECT p.clave AS periodo, m.clave AS materia_clave, m.nombre AS materia,
               count(*) FILTER (WHERE e.estado = 'a_tiempo') AS a_tiempo,
               count(*) FILTER (WHERE e.estado = 'tardia') AS tardias,
               100.0 * count(*) FILTER (WHERE e.estado = 'tardia') / CAST(count(*) AS DOUBLE) AS pct_tardias
        FROM pg.sigaf.entrega e
        JOIN pg.sigaf.tarea t ON t.tarea_id = e.tarea_id
        JOIN pg.sigaf.grupo g ON g.grupo_id = t.grupo_id
        JOIN pg.sigaf.materia m ON m.materia_id = g.materia_id
        JOIN pg.sigaf.periodo p ON p.periodo_id = g.periodo_id
        GROUP BY p.clave, m.clave, m.nombre
        ORDER BY periodo, materia_clave
    """,
    "distribucion_calificaciones": """
        SELECT p.clave AS periodo,
               CAST(least(floor(CAST(c.valor AS DOUBLE)), 9) AS INTEGER) AS cubeta,
               count(*) AS calificaciones
        FROM pg.sigaf.calificacion c
        JOIN pg.sigaf.inscripcion i ON i.inscripcion_id = c.inscripcion_id
        JOIN pg.sigaf.grupo g ON g.grupo_id = i.grupo_id
        JOIN pg.sigaf.periodo p ON p.periodo_id = g.periodo_id
        GROUP BY p.clave, cubeta
        ORDER BY periodo, cubeta
    """,
}


class AnaliticaDuckDB:
    """Conexión DuckDB con un catálogo ``pg`` que tiene el esquema ``sigaf``.

        with AnaliticaDuckDB.desde_postgres(dsn) as duck:
            df = duck.consultar("asistencia_por_materia")
    """

    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self._con = con

    @classmethod
    def desde_postgres(cls, dsn: str) -> Self:
        """Monta un fragmento de PostgreSQL en solo lectura. La contraseña llega por PGPASSWORD.

        La primera vez descarga la extensión ``postgres`` (queda en ~/.duckdb/extensions).
        """
        con = duckdb.connect()
        try:
            con.install_extension("postgres")
            con.load_extension("postgres")
            literal = dsn.replace("'", "''")      # ATTACH no acepta parámetros: se escapa la comilla
            con.execute(f"ATTACH '{literal}' AS pg (TYPE postgres, READ_ONLY)")
        except Exception:
            con.close()
            raise
        return cls(con)

    @classmethod
    def desde_dataframes(cls, tablas: Mapping[str, pd.DataFrame]) -> Self:
        """Mismo catálogo ``pg.sigaf`` pero en memoria, a partir de DataFrames.

        Sirve para las pruebas (sin PostgreSQL) y para medir solo el cálculo.
        """
        con = duckdb.connect()
        con.execute("ATTACH ':memory:' AS pg")
        con.execute("CREATE SCHEMA pg.sigaf")
        for nombre, df in tablas.items():
            if nombre not in TABLAS:
                raise ValueError(f"Tabla desconocida: {nombre}")
            con.register("_origen", df)
            # nombre viene de TABLAS (lista fija), no del usuario
            con.execute(f"CREATE TABLE pg.sigaf.{nombre} AS SELECT * FROM _origen")  # nosec B608
            con.unregister("_origen")
        return cls(con)

    def consultar(self, nombre: str) -> pd.DataFrame:
        return self._con.sql(CONSULTAS[nombre]).df()

    def todas(self) -> dict[str, pd.DataFrame]:
        return {nombre: self.consultar(nombre) for nombre in CONSULTAS}

    def cerrar(self) -> None:
        self._con.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, tipo: type[BaseException] | None, exc: BaseException | None,
                 tb: TracebackType | None) -> None:
        self.cerrar()


# --- las mismas consultas con pandas --------------------------------------------

def _grupos(t: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """grupo_id -> periodo, materia_clave, materia."""
    materias = t["materia"].rename(columns={"clave": "materia_clave", "nombre": "materia"})
    periodos = t["periodo"].rename(columns={"clave": "periodo"})
    g = t["grupo"].merge(materias, on="materia_id").merge(periodos, on="periodo_id")
    return g[["grupo_id", "periodo", "materia_clave", "materia"]]


CLAVES = ["periodo", "materia_clave", "materia"]


def asistencia_por_materia_pandas(t: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    df = (t["asistencia"].merge(t["inscripcion"], on="inscripcion_id")
          .merge(_grupos(t), on="grupo_id")
          .assign(asistio=lambda d: d["estado"] != "falta"))
    r = df.groupby(CLAVES, as_index=False).agg(registros=("asistio", "size"), asistio=("asistio", "sum"))
    r["pct_asistencia"] = 100.0 * r["asistio"] / r["registros"]
    return r.drop(columns="asistio").sort_values(["periodo", "materia_clave"], ignore_index=True)


def entregas_por_materia_pandas(t: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    df = (t["entrega"].merge(t["tarea"], on="tarea_id").merge(_grupos(t), on="grupo_id")
          .assign(a_tiempo=lambda d: d["estado"] == "a_tiempo", tardias=lambda d: d["estado"] == "tardia"))
    r = df.groupby(CLAVES, as_index=False).agg(a_tiempo=("a_tiempo", "sum"), tardias=("tardias", "sum"),
                                               total=("estado", "size"))
    r["pct_tardias"] = 100.0 * r["tardias"] / r["total"]
    return r.drop(columns="total").sort_values(["periodo", "materia_clave"], ignore_index=True)


def distribucion_calificaciones_pandas(t: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    df = (t["calificacion"].merge(t["inscripcion"], on="inscripcion_id")
          .merge(_grupos(t)[["grupo_id", "periodo"]], on="grupo_id"))
    df["cubeta"] = np.minimum(np.floor(df["valor"].astype(float)), 9).astype(int)
    r = df.groupby(["periodo", "cubeta"], as_index=False).agg(calificaciones=("valor", "size"))
    return r.sort_values(["periodo", "cubeta"], ignore_index=True)


CONSULTAS_PANDAS: dict[str, Callable[[Mapping[str, pd.DataFrame]], pd.DataFrame]] = {
    "asistencia_por_materia": asistencia_por_materia_pandas,
    "entregas_por_materia": entregas_por_materia_pandas,
    "distribucion_calificaciones": distribucion_calificaciones_pandas,
}


def todas_pandas(tablas: Mapping[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    return {nombre: f(tablas) for nombre, f in CONSULTAS_PANDAS.items()}


def diferencias(a: Mapping[str, pd.DataFrame], b: Mapping[str, pd.DataFrame]) -> list[str]:
    """Consultas cuyo resultado no coincide entre los dos motores (lista vacía = iguales)."""
    distintas = []
    for nombre in CONSULTAS:
        try:
            pd.testing.assert_frame_equal(a[nombre].reset_index(drop=True), b[nombre].reset_index(drop=True),
                                          check_dtype=False, rtol=1e-9)
        except AssertionError:
            distintas.append(nombre)
    return distintas
