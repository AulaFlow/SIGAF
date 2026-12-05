"""Datos del tablero de Streamlit, leídos de lo que YA llena el ETL en MongoDB.

Se separa del script de Streamlit (``tablero_app.py``) para poder probar cada
consulta con mongomock sin levantar la interfaz. Igual que las gráficas, todo
pasa por ``RepositorioAnalitico.agregar`` con pipelines fijos: el usuario solo
elige un periodo de la lista que devuelve MongoDB.

  - asistencia por materia  <- resumen_grupo.pct_asistencia, ponderado por alumnos
  - entregas tardías        <- actividad_alumno (por centro: la colección no guarda materia)
  - distribución            <- historico_calificaciones.valor, cubetas de medio punto
  - alumnos en riesgo       <- riesgo_alumno (lo llena ``python -m analitica riesgo``)

Las gráficas del tablero son las de ``graficas.py`` (matplotlib); aquí solo quedan
las tablas y los números de arriba.
"""

from __future__ import annotations

import os
from typing import Any

import pandas as pd
from pymongo import MongoClient

from .repositorio import RepositorioAnalitico, RepositorioMongo
from .riesgo import COLUMNAS_CSV, ORDEN_SEMAFORO

APROBATORIA = 6.0


def repositorio_desde_entorno() -> RepositorioMongo:
    """Mismas variables que el ETL: SIGAF_MONGO_URI y SIGAF_MONGO_DB."""
    cliente: MongoClient = MongoClient(os.environ.get("SIGAF_MONGO_URI", "mongodb://localhost:27017"),
                                       serverSelectionTimeoutMS=5000)
    return RepositorioMongo(cliente[os.environ.get("SIGAF_MONGO_DB", "sigaf_analitica")])


def _filtro(periodo: str | None) -> list[dict[str, Any]]:
    return [{"$match": {"periodo": periodo}}] if periodo else []


MESES = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")


def _orden_periodo(clave: str) -> tuple[str, int]:
    """'2026-AGO-DIC' -> ('2026', 7): por año y mes de inicio (el texto pondría ENE-JUN después de AGO-DIC)."""
    partes = clave.split("-")
    mes = MESES.index(partes[1]) if len(partes) > 1 and partes[1] in MESES else -1
    return partes[0], mes


def periodos(repo: RepositorioAnalitico) -> list[str]:
    """Periodos con datos, el más reciente primero."""
    datos = repo.agregar("resumen_grupo", [{"$group": {"_id": "$periodo"}}])
    return sorted((d["_id"] for d in datos), key=_orden_periodo, reverse=True)


def asistencia_por_materia(repo: RepositorioAnalitico, periodo: str | None = None) -> pd.DataFrame:
    """% de asistencia por materia: promedio de los grupos ponderado por sus alumnos."""
    datos = repo.agregar("resumen_grupo", [
        *_filtro(periodo),
        {"$match": {"pct_asistencia": {"$ne": None}, "alumnos": {"$gt": 0}}},
        {"$group": {"_id": "$materia_clave", "materia": {"$first": "$materia"},
                    "grupos": {"$sum": 1}, "alumnos": {"$sum": "$alumnos"},
                    "ponderado": {"$sum": {"$multiply": ["$pct_asistencia", "$alumnos"]}}}},
    ])
    columnas = ["materia_clave", "materia", "grupos", "alumnos", "pct_asistencia"]
    if not datos:
        return pd.DataFrame(columns=columnas)
    df = pd.DataFrame(datos).rename(columns={"_id": "materia_clave"})
    df["pct_asistencia"] = df["ponderado"] / df["alumnos"]
    return df[columnas].sort_values(["pct_asistencia", "materia_clave"], ignore_index=True)


def entregas_por_centro(repo: RepositorioAnalitico, periodo: str | None = None) -> pd.DataFrame:
    datos = repo.agregar("actividad_alumno", [
        *_filtro(periodo),
        {"$group": {"_id": "$centro",
                    "a_tiempo": {"$sum": "$entregas_a_tiempo"},
                    "tardias": {"$sum": "$entregas_tardias"},
                    "no_entregadas": {"$sum": "$no_entregadas"},
                    "alumnos": {"$sum": 1},
                    "alumnos_con_tardias": {"$sum": {"$cond": [{"$gt": ["$entregas_tardias", 0]}, 1, 0]}}}},
        {"$sort": {"_id": 1}},
    ])
    columnas = ["centro", "a_tiempo", "tardias", "no_entregadas", "alumnos", "alumnos_con_tardias", "pct_tardias"]
    if not datos:
        return pd.DataFrame(columns=columnas)
    df = pd.DataFrame(datos).rename(columns={"_id": "centro"})
    entregadas = (df["a_tiempo"] + df["tardias"]).where(lambda s: s > 0)
    df["pct_tardias"] = (100.0 * df["tardias"] / entregadas).fillna(0.0)
    return df[columnas]


def distribucion_calificaciones(repo: RepositorioAnalitico, periodo: str | None = None,
                                tipo: str | None = None) -> pd.DataFrame:
    """Conteo por cubeta de medio punto [0, 0.5), ..., [9.5, 10]; la cubeta se calcula en MongoDB."""
    filtro: dict[str, Any] = {}
    if periodo:
        filtro["periodo"] = periodo
    if tipo:
        filtro["tipo"] = tipo
    datos = repo.agregar("historico_calificaciones", [
        *([{"$match": filtro}] if filtro else []),
        {"$project": {"_id": 0, "cubeta": {"$min": [{"$floor": {"$multiply": ["$valor", 2]}}, 19]}}},
        {"$group": {"_id": "$cubeta", "calificaciones": {"$sum": 1}}},
    ])
    conteo = {int(d["_id"]): d["calificaciones"] for d in datos}
    df = pd.DataFrame({"desde": [i / 2 for i in range(20)]})
    df["calificaciones"] = [conteo.get(i, 0) for i in range(20)]
    df["rango"] = [f"{d:.1f}–{d + 0.5:.1f}" for d in df["desde"]]
    df["aprobatoria"] = df["desde"] >= APROBATORIA
    return df


def indicadores(asistencia: pd.DataFrame, entregas: pd.DataFrame, distribucion: pd.DataFrame) -> dict[str, float]:
    """Números de la fila de arriba del tablero."""
    total = int(distribucion["calificaciones"].sum())
    reprobadas = int(distribucion.loc[~distribucion["aprobatoria"], "calificaciones"].sum())
    alumnos = asistencia["alumnos"].sum()
    entregadas = entregas["a_tiempo"].sum() + entregas["tardias"].sum()
    return {
        "calificaciones": total,
        "pct_reprobadas": 100.0 * reprobadas / total if total else 0.0,
        "pct_asistencia": float((asistencia["pct_asistencia"] * asistencia["alumnos"]).sum() / alumnos)
        if alumnos else 0.0,
        "pct_tardias": float(100.0 * entregas["tardias"].sum() / entregadas) if entregadas else 0.0,
    }


# --- Alumnos en riesgo ---------------------------------------------------------------

def centros_en_riesgo(repo: RepositorioAnalitico, periodo: str | None = None) -> list[str]:
    """Centros que tienen alumnos en riesgo_alumno (para el filtro del tablero)."""
    datos = repo.agregar("riesgo_alumno", [*_filtro(periodo), {"$group": {"_id": "$centro"}}])
    return sorted(d["_id"] for d in datos)


def alumnos_en_riesgo(repo: RepositorioAnalitico, periodo: str | None = None,
                      centro: str | None = None) -> pd.DataFrame:
    """Tabla de riesgo_alumno con las columnas del CSV, rojo primero y el promedio más bajo arriba.

    Solo alumno_id: riesgo_alumno no tiene nombres ni matrículas (ver riesgo.py)."""
    filtro: dict[str, Any] = {}
    if periodo:
        filtro["periodo"] = periodo
    if centro:
        filtro["centro"] = centro
    datos = repo.agregar("riesgo_alumno", [
        *([{"$match": filtro}] if filtro else []),
        {"$project": {"_id": 0, **{c: 1 for c in COLUMNAS_CSV}}},
    ])
    if not datos:
        return pd.DataFrame(columns=list(COLUMNAS_CSV))
    df = pd.DataFrame(datos, columns=list(COLUMNAS_CSV))
    return df.sort_values(["semaforo", "promedio", "alumno_id"], na_position="first", ignore_index=True,
                          key=lambda c: c.map(ORDEN_SEMAFORO) if c.name == "semaforo" else c)


def csv_de_riesgo(df: pd.DataFrame) -> bytes:
    """El CSV para el botón de descarga: mismo formato que ``AnalisisRiesgo.exportar_csv``
    (UTF-8 con BOM para Excel), pero en memoria: el tablero no escribe archivos en el servidor."""
    return df.to_csv(index=False).encode("utf-8-sig")
