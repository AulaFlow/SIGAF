"""Alerta temprana de alumnos en riesgo, con pandas y datos de MongoDB.

Lee lo que dejó el ETL (no toca PostgreSQL):
  - ``actividad_alumno``: entregas a tiempo, tardías, no entregadas y faltas
  - ``historico_calificaciones``: cada calificación del alumno

Por alumno y periodo calcula el promedio, el % de entregas incumplidas
(tardías + no entregadas) y las faltas, y le pone un semáforo:

  rojo      promedio < PROMEDIO_ROJO y % incumplidas > INCUMPLIDAS_ROJO,
            o faltas >= FALTAS_ROJO
  amarillo  promedio < PROMEDIO_AMARILLO, o % incumplidas > INCUMPLIDAS_AMARILLO,
            o faltas >= FALTAS_AMARILLO
  verde     ninguna de las anteriores

Solo usa ``alumno_id`` (el id interno, no la matrícula ni el nombre): los
nombres están cifrados en PostgreSQL y el ETL nunca los copia a MongoDB.
El resultado va a la colección ``riesgo_alumno`` y a un CSV.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

import pandas as pd

from .errores import SinDatosError
from .modelos import Documento
from .repositorio import RepositorioAnalitico

# ---------------------------------------------------------------------------
# Umbrales del semáforo (ajustables; el equipo decide los valores finales)
# ---------------------------------------------------------------------------
PROMEDIO_ROJO = 6.0           # calificación aprobatoria (la misma de graficas.APROBATORIA)
INCUMPLIDAS_ROJO = 30.0       # % de entregas tardías o no entregadas
FALTAS_ROJO = 8               # faltas en el periodo, sumando todas sus materias

PROMEDIO_AMARILLO = 7.0
INCUMPLIDAS_AMARILLO = 15.0
FALTAS_AMARILLO = 4

ROJO, AMARILLO, VERDE = "rojo", "amarillo", "verde"
ORDEN_SEMAFORO = {ROJO: 0, AMARILLO: 1, VERDE: 2}   # para listar primero a los de rojo

COLUMNAS_CSV = ("periodo", "alumno_id", "centro_academico_id", "centro", "promedio",
                "pct_incumplidas", "faltas", "semaforo", "motivos")


@dataclass(frozen=True)
class AlertaRiesgo(Documento):
    """Semáforo de un alumno en un periodo (sin datos personales)."""

    coleccion: ClassVar[str] = "riesgo_alumno"

    alumno_id: int
    periodo: str
    centro_academico_id: int
    centro: str                     # clave del centro (CCB, CCEA...): catálogo, no dato personal
    promedio: float | None          # None: todavía no tiene calificaciones
    pct_incumplidas: float
    faltas: int
    semaforo: str
    motivos: str

    @property
    def id(self) -> str:
        return f"{self.periodo}:{self.alumno_id}"


def clasificar(promedio: float | None, pct_incumplidas: float, faltas: int) -> tuple[str, str]:
    """Devuelve (semáforo, motivos). Función pura: no lee nada, fácil de probar.

    Un promedio ``None`` (sin calificaciones) no cuenta ni a favor ni en contra:
    el alumno se clasifica solo por entregas y faltas.
    """
    hay_promedio = promedio is not None
    rojos = []
    if hay_promedio and promedio < PROMEDIO_ROJO and pct_incumplidas > INCUMPLIDAS_ROJO:
        rojos.append(f"promedio {promedio:.2f} < {PROMEDIO_ROJO} y "
                     f"{pct_incumplidas:.1f} % de entregas incumplidas > {INCUMPLIDAS_ROJO} %")
    if faltas >= FALTAS_ROJO:
        rojos.append(f"{faltas} faltas >= {FALTAS_ROJO}")
    if rojos:
        return ROJO, "; ".join(rojos)

    amarillos = []
    if hay_promedio and promedio < PROMEDIO_AMARILLO:
        amarillos.append(f"promedio {promedio:.2f} < {PROMEDIO_AMARILLO}")
    if pct_incumplidas > INCUMPLIDAS_AMARILLO:
        amarillos.append(f"{pct_incumplidas:.1f} % de entregas incumplidas > {INCUMPLIDAS_AMARILLO} %")
    if faltas >= FALTAS_AMARILLO:
        amarillos.append(f"{faltas} faltas >= {FALTAS_AMARILLO}")
    if amarillos:
        return AMARILLO, "; ".join(amarillos)
    return VERDE, ""


class AnalisisRiesgo:
    """Lee de MongoDB, calcula con pandas y guarda el semáforo de cada alumno."""

    def __init__(self, repositorio: RepositorioAnalitico, periodo: str | None = None) -> None:
        self._repo = repositorio
        self._periodo = periodo

    def _filtro_periodo(self) -> list[dict[str, Any]]:
        return [{"$match": {"periodo": self._periodo}}] if self._periodo else []

    # -- 1. Leer -----------------------------------------------------------
    def leer(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Trae de MongoDB solo los campos que se usan ($project), nunca nombres."""
        actividad = self._repo.agregar("actividad_alumno", [
            *self._filtro_periodo(),
            {"$project": {"_id": 0, "alumno_id": 1, "periodo": 1, "centro_academico_id": 1, "centro": 1,
                          "entregas_a_tiempo": 1, "entregas_tardias": 1, "no_entregadas": 1, "faltas": 1}},
        ])
        calificaciones = self._repo.agregar("historico_calificaciones", [
            *self._filtro_periodo(),
            {"$project": {"_id": 0, "alumno_id": 1, "periodo": 1, "valor": 1}},
        ])
        if not actividad:
            raise SinDatosError("No hay datos en actividad_alumno para la alerta de riesgo (¿ya corrió el ETL?)")
        return pd.DataFrame(actividad), pd.DataFrame(calificaciones, columns=["alumno_id", "periodo", "valor"])

    # -- 2. Calcular -------------------------------------------------------
    @staticmethod
    def calcular(actividad: pd.DataFrame, calificaciones: pd.DataFrame) -> pd.DataFrame:
        """Une las dos fuentes por (periodo, alumno_id) y pone el semáforo."""
        promedios = (calificaciones.groupby(["periodo", "alumno_id"], as_index=False)["valor"].mean()
                     .rename(columns={"valor": "promedio"}))
        # left: la lista de alumnos la da actividad_alumno (inscripciones activas);
        # quien no tiene calificaciones queda con promedio NaN.
        df = actividad.merge(promedios, on=["periodo", "alumno_id"], how="left")

        incumplidas = df["entregas_tardias"] + df["no_entregadas"]
        total = df["entregas_a_tiempo"] + incumplidas
        # Sin tareas vencidas no hay nada incumplido: 0 % (y no una división entre cero)
        df["pct_incumplidas"] = (incumplidas / total.where(total > 0) * 100).fillna(0.0).round(1)
        df["promedio"] = df["promedio"].round(2)

        resultado = [clasificar(None if pd.isna(p) else float(p), float(pct), int(f))
                     for p, pct, f in zip(df["promedio"], df["pct_incumplidas"], df["faltas"])]
        df["semaforo"] = [s for s, _ in resultado]
        df["motivos"] = [m for _, m in resultado]

        df = df.sort_values(["periodo", "semaforo", "promedio", "alumno_id"],
                            key=lambda c: c.map(ORDEN_SEMAFORO) if c.name == "semaforo" else c,
                            na_position="first")
        return df[list(COLUMNAS_CSV)].reset_index(drop=True)

    def ejecutar(self) -> pd.DataFrame:
        return self.calcular(*self.leer())

    # -- 3. Guardar --------------------------------------------------------
    @staticmethod
    def a_documentos(df: pd.DataFrame) -> list[AlertaRiesgo]:
        return [
            AlertaRiesgo(
                alumno_id=int(f.alumno_id), periodo=str(f.periodo),
                centro_academico_id=int(f.centro_academico_id), centro=str(f.centro),
                promedio=None if pd.isna(f.promedio) else float(f.promedio),
                pct_incumplidas=float(f.pct_incumplidas), faltas=int(f.faltas),
                semaforo=str(f.semaforo), motivos=str(f.motivos),
            )
            for f in df.itertuples(index=False)
        ]

    def guardar(self, df: pd.DataFrame) -> int:
        """Reemplaza por _id (periodo:alumno_id): volver a correrlo no duplica."""
        return self._repo.guardar_lote(self.a_documentos(df))

    @staticmethod
    def exportar_csv(df: pd.DataFrame, ruta: str | Path) -> Path:
        """CSV en UTF-8 con BOM para que Excel lea bien los acentos."""
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        # with cierra el archivo aunque falle la escritura; newline="" lo pide el módulo csv
        with open(ruta, "w", newline="", encoding="utf-8-sig") as archivo:
            df.to_csv(archivo, index=False, quoting=csv.QUOTE_MINIMAL)
        return ruta


def resumen(df: pd.DataFrame) -> dict[str, int]:
    """Cuántos alumnos hay en cada color (para imprimirlo en la terminal)."""
    conteo = df["semaforo"].value_counts()
    return {color: int(conteo.get(color, 0)) for color in ORDEN_SEMAFORO}
