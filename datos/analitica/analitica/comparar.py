"""Compara tiempos: DuckDB leyendo PostgreSQL (ATTACH) contra pandas.

Uso:
    export SIGAF_DSN="postgresql://sigaf_etl_svc@localhost:5432/postgres"
    export PGPASSWORD=<contraseña de sigaf_etl_svc>
    python -m analitica.comparar [--repeticiones 5] [--dsn ...]

Corre las mismas 3 consultas (asistencia y entregas por materia, distribución
de calificaciones) de cuatro formas y reporta la MEDIANA de N corridas:

  1. DuckDB + ATTACH      lee de PostgreSQL y calcula (todo junto)
  2. pandas               lee las tablas con psycopg y calcula con merge/groupby
     2a. solo leer        cuánto de (2) es traer los datos por la red
     2b. solo calcular    cuánto de (2) es el cálculo en memoria
  3. DuckDB en memoria    calcula sobre los MISMOS DataFrames de (2a)

(2b) contra (3) compara los motores con los mismos datos ya en memoria;
(1) contra (2) compara el flujo completo. Al final revisa que los resultados
de DuckDB y pandas sean iguales.
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TypeVar

import duckdb
import pandas as pd
import psycopg
from psycopg import sql

from .columnar import TABLAS, AnaliticaDuckDB, diferencias, todas_pandas

T = TypeVar("T")


@dataclass(frozen=True)
class Medicion:
    motor: str
    segundos: float


def cronometrar(funcion: Callable[[], T], repeticiones: int) -> tuple[float, T]:
    """Mediana de ``repeticiones`` corridas y el resultado de la última."""
    tiempos, resultado = [], None
    for _ in range(max(1, repeticiones)):
        inicio = time.perf_counter()
        resultado = funcion()
        tiempos.append(time.perf_counter() - inicio)
    return statistics.median(tiempos), resultado  # type: ignore[return-value]


def leer_tablas(conn: psycopg.Connection) -> dict[str, pd.DataFrame]:
    """Lee solo las columnas necesarias de cada tabla a un DataFrame."""
    tablas = {}
    with conn.cursor() as cur:
        for tabla, columnas in TABLAS.items():
            consulta = sql.SQL("SELECT {} FROM sigaf.{}").format(
                sql.SQL(", ").join(map(sql.Identifier, columnas)), sql.Identifier(tabla))
            cur.execute(consulta)
            tablas[tabla] = pd.DataFrame(cur.fetchall(), columns=list(columnas))
    tablas["calificacion"]["valor"] = tablas["calificacion"]["valor"].astype(float)   # Decimal -> float
    return tablas


def medir(duck_pg: AnaliticaDuckDB, conn: psycopg.Connection, repeticiones: int
          ) -> tuple[list[Medicion], list[str], Mapping[str, pd.DataFrame]]:
    t_duck, res_duck = cronometrar(duck_pg.todas, repeticiones)
    t_leer, tablas = cronometrar(lambda: leer_tablas(conn), repeticiones)
    t_calc, res_pandas = cronometrar(lambda: todas_pandas(tablas), repeticiones)
    with AnaliticaDuckDB.desde_dataframes(tablas) as duck_mem:
        t_mem, _ = cronometrar(duck_mem.todas, repeticiones)
    mediciones = [
        Medicion("1. DuckDB + ATTACH (lee PostgreSQL y calcula)", t_duck),
        Medicion("2. pandas (lee con psycopg y calcula)", t_leer + t_calc),
        Medicion("   2a. solo leer las tablas", t_leer),
        Medicion("   2b. solo calcular (merge/groupby)", t_calc),
        Medicion("3. DuckDB sobre los mismos DataFrames", t_mem),
    ]
    return mediciones, diferencias(res_duck, res_pandas), tablas


def reporte(mediciones: list[Medicion], distintas: list[str], tablas: Mapping[str, pd.DataFrame],
            repeticiones: int) -> str:
    filas = ", ".join(f"{n} {len(df):,}" for n, df in tablas.items())
    ancho = max(len(m.motor) for m in mediciones)
    lineas = [f"Filas leídas: {filas}", f"Mediana de {repeticiones} corrida(s), 3 consultas:", ""]
    lineas += [f"{m.motor:<{ancho}}  {m.segundos:8.3f} s" for m in mediciones]
    flujo = {m.motor[:2]: m.segundos for m in mediciones}
    if flujo["1."] > 0:
        lineas.append(f"\nFlujo completo: pandas tarda {flujo['2.'] / flujo['1.']:.1f}x lo que DuckDB + ATTACH")
    lineas.append("Resultados iguales en DuckDB y pandas: "
                  + ("sí" if not distintas else f"NO ({', '.join(distintas)})"))
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m analitica.comparar", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dsn", default=os.environ.get("SIGAF_DSN", "postgresql://sigaf_etl_svc@localhost:5432/postgres"))
    p.add_argument("--repeticiones", type=int, default=3)
    args = p.parse_args(argv)
    try:
        with AnaliticaDuckDB.desde_postgres(args.dsn) as duck, psycopg.connect(args.dsn) as conn:
            conn.read_only = True
            mediciones, distintas, tablas = medir(duck, conn, args.repeticiones)
    except (psycopg.Error, duckdb.Error) as e:       # no conecta, sin extensión, sin permisos
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(reporte(mediciones, distintas, tablas, args.repeticiones))
    return 0 if not distintas else 2


if __name__ == "__main__":
    sys.exit(main())
