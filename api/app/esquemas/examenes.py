"""Exámenes (#7, aula virtual). Dos tipos (decisión de Ricardo, db/10):

* en_linea: el profe arma preguntas de opción múltiple; una pregunta puede tener
  varias correctas. El alumno marca casillas y gana los puntos de la pregunta solo
  si marca exactamente las correctas (todo o nada). Un solo intento; al enviar ve su
  puntaje y las correctas. Mientras contesta, la API nunca manda es_correcta.
  Califica la base (sp_enviar_intento / fn_calificar_intento, escala 0-10).
* archivo: el profe sube el examen como archivo, el alumno sube su respuesta dentro
  de la ventana y el profe la califica (0-10).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from .base import Entrada, Id, Salida
from .entregas import EntregaNueva

MAX_PREGUNTAS = 50
MAX_OPCIONES = 6
EstadoExamen = Literal["proximo", "abierto", "cerrado"]
TipoExamen = Literal["en_linea", "archivo"]


class ArchivoNuevo(EntregaNueva):
    """Metadatos de un archivo ya subido (mismas reglas que una entrega), obligatorio."""

    @model_validator(mode="after")
    def _con_archivo(self) -> ArchivoNuevo:
        if self.archivo_ruta is None:
            raise ValueError("Falta el archivo (archivo_ruta y archivo_tamano_bytes)")
        return self


class OpcionNueva(Entrada):
    texto: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    es_correcta: bool = False


class PreguntaNueva(Entrada):
    enunciado: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    puntos: Decimal = Field(default=Decimal(1), gt=0, le=100)
    opciones: list[OpcionNueva] = Field(min_length=2, max_length=MAX_OPCIONES)

    @model_validator(mode="after")
    def _alguna_correcta(self) -> PreguntaNueva:
        if not any(o.es_correcta for o in self.opciones):
            raise ValueError("Cada pregunta lleva al menos una opción correcta")
        return self


class ExamenNuevo(Entrada):
    tipo: TipoExamen = "en_linea"
    titulo: Annotated[str, StringConstraints(min_length=1, max_length=150)]
    instrucciones: Annotated[str, StringConstraints(max_length=4000)] | None = None
    abre_en: AwareDatetime
    cierra_en: AwareDatetime
    preguntas: list[PreguntaNueva] = Field(default_factory=list, max_length=MAX_PREGUNTAS)
    archivo: ArchivoNuevo | None = None    # solo el de tipo archivo

    @model_validator(mode="after")
    def _segun_tipo(self) -> ExamenNuevo:
        if self.cierra_en <= self.abre_en:
            raise ValueError("cierra_en debe ser posterior a abre_en")
        if self.tipo == "en_linea" and (not self.preguntas or self.archivo is not None):
            raise ValueError("El examen en línea lleva preguntas y no lleva archivo")
        if self.tipo == "archivo" and (self.preguntas or self.archivo is None):
            raise ValueError("El examen de archivo lleva su archivo y no lleva preguntas")
        return self


class ExamenCreado(Salida):
    examen_id: int
    grupo_id: int
    tipo: TipoExamen
    titulo: str
    abre_en: datetime
    cierra_en: datetime
    preguntas: int


class ExamenDelGrupo(Salida):
    examen_id: int
    tipo: TipoExamen
    titulo: str
    abre_en: datetime
    cierra_en: datetime
    preguntas: int
    enviados: int
    sin_calificar: int         # solo cuenta en los de archivo
    promedio: float | None


class ResultadoDeAlumno(Salida):
    alumno_id: int
    nombre: str
    apellidos: str
    enviado_en: datetime | None        # None: no lo ha contestado / entregado
    puntaje: float | None              # en los de archivo: None hasta que lo califiques
    entrega_examen_id: int | None = None   # el id para calificar (solo archivo)
    archivo_ruta: str | None = None
    archivo_tipo: str | None = None
    retroalimentacion: str | None = None


class ExamenDelAlumno(Salida):
    examen_id: int
    tipo: TipoExamen
    titulo: str
    materia: str
    abre_en: datetime
    cierra_en: datetime
    estado: EstadoExamen
    enviado: bool
    puntaje: float | None


class OpcionVisible(Salida):
    opcion_id: int
    texto: str
    es_correcta: bool | None = None    # None mientras no ha enviado


class PreguntaVisible(Salida):
    pregunta_id: int
    enunciado: str
    puntos: float
    opciones: list[OpcionVisible]
    # Para que la app muestre casillas (varias) o una sola opción. Dice si hay más de
    # una correcta, pero no cuáles ni cuántas.
    varias_correctas: bool = False
    elegidas: list[int] = []           # opcion_id que marcó (solo después de enviar)
    acertada: bool | None = None       # marcó exactamente las correctas (después de enviar)


class ArchivoVisible(Salida):
    archivo_ruta: str
    archivo_tamano_bytes: int
    archivo_tipo: str | None


class EntregaDeExamen(Salida):
    entrega_examen_id: int
    examen_id: int
    entregada_en: datetime
    archivo_ruta: str
    archivo_tamano_bytes: int
    archivo_tipo: str | None
    calificacion: float | None
    retroalimentacion: str | None


class DetalleDeExamen(ExamenDelAlumno):
    """En línea: preguntas sin correctas si está abierto y no ha enviado; con correctas y
    sus elecciones si ya envió; vacías si no ha abierto o cerró sin que contestara.
    Archivo: el archivo del profe desde que abre, y su entrega si ya la hizo."""

    instrucciones: str | None
    preguntas: list[PreguntaVisible] = []
    archivo: ArchivoVisible | None = None
    mi_entrega: EntregaDeExamen | None = None


class RespuestaNueva(Entrada):
    pregunta_id: Id
    opciones: list[Id] = Field(min_length=1, max_length=MAX_OPCIONES)

    @model_validator(mode="after")
    def _sin_repetir(self) -> RespuestaNueva:
        if len(self.opciones) != len(set(self.opciones)):
            raise ValueError("Una opción aparece más de una vez")
        return self


class IntentoNuevo(Entrada):
    """Las preguntas que no vengan cuentan como incorrectas."""

    respuestas: list[RespuestaNueva] = Field(max_length=MAX_PREGUNTAS)

    @model_validator(mode="after")
    def _una_por_pregunta(self) -> IntentoNuevo:
        ids = [r.pregunta_id for r in self.respuestas]
        if len(ids) != len(set(ids)):
            raise ValueError("Una pregunta aparece más de una vez")
        return self


class EntregaDeExamenCalificada(Salida):
    entrega_examen_id: int
    examen_id: int
    calificacion: float
    retroalimentacion: str | None
