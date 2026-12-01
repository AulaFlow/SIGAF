"""ETL: lee los fragmentos de PostgreSQL y llena MongoDB por lotes.

Consistencia EVENTUAL (decisión CAP del equipo): MongoDB es una copia para
análisis que se actualiza cada vez que corre el ETL; nunca es la fuente de
verdad de las calificaciones.

Por fragmento: 1) extrae las tres colecciones, 2) las valida con pandera
(``validacion.py``) y 3) solo si todo es válido las escribe por lotes. Si la
validación falla, el ETL se detiene con ``ValidacionETLError`` y el reporte
(los fragmentos anteriores ya cargados se quedan: consistencia eventual).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import islice

from .fuentes import FuenteAcademica
from .modelos import Documento
from .repositorio import RepositorioAnalitico
from .validacion import DatosInvalidosError, exigir_validos

log = logging.getLogger(__name__)


class ETLError(Exception):
    """Falló la lectura de un fragmento, su validación o la escritura en MongoDB."""


class ValidacionETLError(ETLError):
    """Los datos de un fragmento no pasaron la validación; ``reporte`` trae el detalle."""

    def __init__(self, error: DatosInvalidosError) -> None:
        super().__init__(str(error))
        self.reporte = error.reporte


def en_lotes(datos: Iterable[Documento], tam: int) -> Iterator[list[Documento]]:
    it = iter(datos)
    while lote := list(islice(it, tam)):
        yield lote


@dataclass
class ResultadoETL:
    por_coleccion: dict[str, int] = field(default_factory=dict)
    fragmentos: list[str] = field(default_factory=list)

    def sumar(self, coleccion: str, n: int) -> None:
        self.por_coleccion[coleccion] = self.por_coleccion.get(coleccion, 0) + n


class ProcesoETL:
    """Corre el ETL sobre una o varias fuentes (fragmentos A y B)."""

    def __init__(self, repositorio: RepositorioAnalitico, tam_lote: int = 500, validar: bool = True) -> None:
        self._repo = repositorio
        self._tam_lote = tam_lote
        self._validar = validar

    def _cargar(self, coleccion: str, documentos: Sequence[Documento], resultado: ResultadoETL) -> None:
        for lote in en_lotes(documentos, self._tam_lote):
            resultado.sumar(coleccion, self._repo.guardar_lote(lote))

    def ejecutar(self, fuentes: Iterable[FuenteAcademica]) -> ResultadoETL:
        resultado = ResultadoETL()
        for fuente in fuentes:
            try:
                datos: dict[str, list[Documento]] = {
                    "resumen_grupo": list(fuente.resumen_grupos()),
                    "actividad_alumno": list(fuente.actividad_alumnos()),
                    "historico_calificaciones": list(fuente.calificaciones()),
                }
                if self._validar:
                    log.info("%s", exigir_validos(fuente.nombre, datos))
                for coleccion, documentos in datos.items():
                    self._cargar(coleccion, documentos, resultado)
            except DatosInvalidosError as e:
                raise ValidacionETLError(e) from e
            except Exception as e:  # cualquier error de la fuente o de Mongo
                raise ETLError(f"Falló el fragmento {fuente.nombre}: {e}") from e
            else:
                resultado.fragmentos.append(fuente.nombre)
                log.info("Fragmento %s cargado", fuente.nombre)
        return resultado
