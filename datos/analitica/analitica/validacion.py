"""Validación de los datos del ETL con pandera, ANTES de escribir en MongoDB.

Cada colección tiene un esquema (``DataFrameSchema``) que revisa tipos,
rangos (calificaciones de 0 a 10, porcentajes de 0 a 100), nulos y unicidad.
El ETL arma un DataFrame por colección con lo que leyó de un fragmento,
valida los tres y, si algo falla, se detiene con ``DatosInvalidosError``:
de ese fragmento no se escribe nada en MongoDB.

``lazy=True`` hace que pandera junte TODOS los errores en vez de parar en el
primero, así el reporte dice de una vez todo lo que hay que corregir.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, fields

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors

from .modelos import ActividadAlumno, Documento, RegistroCalificacion, ResumenGrupo

PATRON_PERIODO = r"^\d{4}-[A-Z]{3}-[A-Z]{3}$"          # p. ej. 2026-AGO-DIC (db/01_tablas.sql)
TIPOS_CALIFICACION = ["parcial1", "parcial2", "parcial3", "final"]   # CHECK de sigaf.calificacion
EJEMPLOS_POR_PROBLEMA = 3


def _id() -> pa.Column:
    return pa.Column("int64", pa.Check.ge(0), nullable=False)


def _periodo() -> pa.Column:
    return pa.Column(str, pa.Check.str_matches(PATRON_PERIODO), nullable=False)


def _texto() -> pa.Column:
    return pa.Column(str, pa.Check.str_length(min_value=1), nullable=False)


def _conteo() -> pa.Column:
    return pa.Column("int64", pa.Check.ge(0), nullable=False)


def _porcentaje() -> pa.Column:
    # Nulo es válido: un grupo sin calificaciones o sin asistencias todavía
    return pa.Column("float64", pa.Check.in_range(0, 100), nullable=True)


ESQUEMAS: dict[str, pa.DataFrameSchema] = {
    ResumenGrupo.coleccion: pa.DataFrameSchema(
        {
            "grupo_id": pa.Column("int64", pa.Check.ge(0), nullable=False, unique=True),
            "periodo": _periodo(),
            "centro_academico_id": _id(),
            "materia_clave": _texto(),
            "materia": _texto(),
            "alumnos": _conteo(),
            "promedio": pa.Column("float64", pa.Check.in_range(0, 10), nullable=True),
            "pct_aprobados": _porcentaje(),
            "pct_asistencia": _porcentaje(),
        },
        strict=True, coerce=True, name=ResumenGrupo.coleccion,
    ),
    ActividadAlumno.coleccion: pa.DataFrameSchema(
        {
            "alumno_id": _id(),
            "periodo": _periodo(),
            "centro_academico_id": _id(),
            "centro": _texto(),
            "entregas_a_tiempo": _conteo(),
            "entregas_tardias": _conteo(),
            "no_entregadas": _conteo(),
            "faltas": _conteo(),
        },
        unique=["alumno_id", "periodo"],     # un documento por alumno y periodo (_id del modelo)
        strict=True, coerce=True, name=ActividadAlumno.coleccion,
    ),
    RegistroCalificacion.coleccion: pa.DataFrameSchema(
        {
            "calificacion_id": pa.Column("int64", pa.Check.ge(0), nullable=False, unique=True),
            "alumno_id": _id(),
            "periodo": _periodo(),
            "centro_academico_id": _id(),
            "materia_clave": _texto(),
            "tipo": pa.Column(str, pa.Check.isin(TIPOS_CALIFICACION), nullable=False),
            "valor": pa.Column("float64", pa.Check.in_range(0, 10), nullable=False),
        },
        strict=True, coerce=True, name=RegistroCalificacion.coleccion,
    ),
}

MODELO_POR_COLECCION: dict[str, type[Documento]] = {
    ResumenGrupo.coleccion: ResumenGrupo,
    ActividadAlumno.coleccion: ActividadAlumno,
    RegistroCalificacion.coleccion: RegistroCalificacion,
}

# Traducción de los nombres de check de pandera para el reporte
_DESCRIPCIONES = (
    ("not_nullable", "valor nulo"),
    ("field_uniqueness", "valor repetido (debe ser único)"),
    ("multiple_fields_uniqueness", "combinación repetida (debe ser única)"),
    ("coerce_dtype", "tipo de dato incorrecto"),
    ("dtype", "tipo de dato incorrecto"),
    ("in_range", "fuera de rango"),
    ("greater_than_or_equal_to", "debe ser >= 0"),
    ("greater_than", "debe ser > 0"),
    ("isin", "valor no permitido"),
    ("str_matches", "formato inválido"),
    ("str_length", "texto vacío"),
    ("column_in_dataframe", "falta la columna"),
    ("column_in_schema", "columna no esperada"),
)


def describir_check(check: str) -> str:
    for prefijo, texto in _DESCRIPCIONES:
        if check.startswith(prefijo):
            return f"{texto} [{check}]"
    return check


def a_dataframe(coleccion: str, documentos: Sequence[Documento]) -> pd.DataFrame:
    """Una fila por documento y una columna por campo del modelo (aunque no haya filas)."""
    columnas = [f.name for f in fields(MODELO_POR_COLECCION[coleccion])]
    return pd.DataFrame([asdict(d) for d in documentos], columns=columnas)


@dataclass(frozen=True)
class Problema:
    coleccion: str
    columna: str
    regla: str
    filas: int
    ejemplos: tuple[str, ...]

    def __str__(self) -> str:
        ej = ", ".join(self.ejemplos)
        return f"    - {self.columna}: {self.regla} -> {self.filas} fila(s); ejemplos: {ej}"


@dataclass
class ReporteValidacion:
    fragmento: str
    filas_por_coleccion: dict[str, int] = field(default_factory=dict)
    problemas: list[Problema] = field(default_factory=list)

    @property
    def valido(self) -> bool:
        return not self.problemas

    def __str__(self) -> str:
        if self.valido:
            return f"Fragmento {self.fragmento}: datos válidos {self.filas_por_coleccion}"
        lineas = [(
            f"Validación de datos FALLÓ en el fragmento {self.fragmento}: "
            f"{len(self.problemas)} problema(s). No se escribió nada de este fragmento en MongoDB."
        )]
        for coleccion, n in self.filas_por_coleccion.items():
            propios = [p for p in self.problemas if p.coleccion == coleccion]
            if propios:
                lineas.append(f"  {coleccion} ({n} filas):")
                lineas.extend(str(p) for p in propios)
        return "\n".join(lineas)


class DatosInvalidosError(Exception):
    """Los datos de un fragmento no pasan los esquemas; trae el reporte completo."""

    def __init__(self, reporte: ReporteValidacion) -> None:
        super().__init__(str(reporte))
        self.reporte = reporte


def _problemas(coleccion: str, df: pd.DataFrame, error: SchemaErrors) -> list[Problema]:
    casos = error.failure_cases.copy()
    casos["columna"] = casos["column"].fillna(casos["schema_context"]).astype(str)
    # La unicidad compuesta llega como un caso por columna y fila: se junta en uno solo por fila
    compuesta = casos["check"] == "multiple_fields_uniqueness"
    if compuesta.any():
        llaves_unicas = ESQUEMAS[coleccion].unique or []
        unidos = casos[compuesta].drop_duplicates("index").assign(
            columna="+".join(llaves_unicas),
            failure_case=lambda d: [tuple(df.loc[i, llaves_unicas]) for i in d["index"]])
        casos = pd.concat([casos[~compuesta], unidos], ignore_index=True)
    llave = df.columns[0] if len(df.columns) else None        # grupo_id, alumno_id o calificacion_id
    resultado = []
    for (columna, check), grupo in casos.groupby(["columna", "check"], sort=True):
        ejemplos = []
        for _, caso in grupo.head(EJEMPLOS_POR_PROBLEMA).iterrows():
            texto = repr(caso["failure_case"])
            indice = caso["index"]
            if llave is not None and pd.notna(indice) and indice in df.index:
                texto += f" ({llave}={df.at[indice, llave]})"
            ejemplos.append(texto)
        resultado.append(Problema(coleccion, columna, describir_check(str(check)), len(grupo), tuple(ejemplos)))
    return resultado


def validar(fragmento: str, datos: Mapping[str, Sequence[Documento]]) -> ReporteValidacion:
    """Valida todas las colecciones de un fragmento y devuelve el reporte (no lanza)."""
    reporte = ReporteValidacion(fragmento)
    for coleccion, documentos in datos.items():
        df = a_dataframe(coleccion, documentos)
        reporte.filas_por_coleccion[coleccion] = len(df)
        try:
            ESQUEMAS[coleccion].validate(df, lazy=True)
        except SchemaErrors as e:
            reporte.problemas.extend(_problemas(coleccion, df, e))
    return reporte


def exigir_validos(fragmento: str, datos: Mapping[str, Sequence[Documento]]) -> ReporteValidacion:
    """Como ``validar`` pero lanza ``DatosInvalidosError`` si hay algún problema."""
    reporte = validar(fragmento, datos)
    if not reporte.valido:
        raise DatosInvalidosError(reporte)
    return reporte
