"""Casos de uso de exámenes (#7): en línea (un intento, correctas solo después de
enviar, todo o nada por pregunta) y de archivo (el profe califica)."""

from __future__ import annotations

from ..datos.postgres import BaseDeDatos
from ..dominio.excepciones import DatoInvalidoError, NoEncontradoError, ReglaDeNegocioError
from ..dominio.personas import Alumno, Profesor
from ..esquemas.entregas import CalificacionDeEntrega
from ..esquemas.examenes import (
    ArchivoNuevo,
    ArchivoVisible,
    DetalleDeExamen,
    EntregaDeExamen,
    EntregaDeExamenCalificada,
    ExamenCreado,
    ExamenDelAlumno,
    ExamenDelGrupo,
    ExamenNuevo,
    IntentoNuevo,
    OpcionVisible,
    PreguntaVisible,
    ResultadoDeAlumno,
)
from ..repositorios.examenes import RepositorioExamenes
from ..repositorios.profesor import RepositorioProfesor
from .profesor import GRUPO_AJENO

EXAMEN_AJENO = "El examen no existe o no es de tus grupos"
ENTREGA_AJENA = "La entrega no existe o no es de tus grupos"
YA_CONTESTADO = "Ya contestaste este examen (solo hay un intento)"
YA_ENTREGADO = "Ya entregaste este examen"
NO_ABIERTO = "El examen no está abierto"
ES_DE_ARCHIVO = "Este examen se entrega como archivo"
ES_EN_LINEA = "Este examen se contesta en línea"

_CAMPOS_EXAMEN = ("examen_id", "tipo", "titulo", "materia", "abre_en", "cierra_en", "estado",
                  "enviado", "puntaje")


def _armar_preguntas(filas: list[dict], enviado: bool,
                     elegidas: dict[int, list[int]]) -> list[PreguntaVisible]:
    preguntas: dict[int, PreguntaVisible] = {}
    correctas: dict[int, set[int]] = {}
    for f in filas:
        p = preguntas.get(f["pregunta_id"])
        if p is None:
            p = PreguntaVisible(pregunta_id=f["pregunta_id"], enunciado=f["enunciado"],
                                puntos=f["puntos"], opciones=[],
                                elegidas=elegidas.get(f["pregunta_id"], []))
            preguntas[f["pregunta_id"]] = p
        if f["es_correcta"]:
            correctas.setdefault(f["pregunta_id"], set()).add(f["opcion_id"])
        p.opciones.append(OpcionVisible(
            opcion_id=f["opcion_id"], texto=f["texto"],
            es_correcta=f["es_correcta"] if enviado else None))
    for pid, p in preguntas.items():
        p.varias_correctas = len(correctas.get(pid, set())) > 1
        if enviado:
            p.acertada = set(p.elegidas) == correctas.get(pid, set())
    return list(preguntas.values())


def _resumen(fila: dict) -> dict:
    return {k: fila[k] for k in _CAMPOS_EXAMEN}


class ServicioExamenes:
    def __init__(self, bd: BaseDeDatos) -> None:
        self._bd = bd

    # ---- profesor ---------------------------------------------------------------
    def crear(self, profesor: Profesor, grupo_id: int, datos: ExamenNuevo) -> ExamenCreado:
        """Examen, preguntas y opciones en una sola transacción (todo o nada)."""
        with self._bd.transaccion(profesor) as cur:
            if not RepositorioProfesor(cur).grupo_es_suyo(grupo_id, profesor.profesor_id):
                raise NoEncontradoError(GRUPO_AJENO)
            fila = RepositorioExamenes(cur).crear(grupo_id, datos)
        return ExamenCreado(**fila)

    def de_grupo(self, profesor: Profesor, grupo_id: int) -> list[ExamenDelGrupo]:
        with self._bd.transaccion(profesor) as cur:
            if not RepositorioProfesor(cur).grupo_es_suyo(grupo_id, profesor.profesor_id):
                raise NoEncontradoError(GRUPO_AJENO)
            filas = RepositorioExamenes(cur).de_grupo(grupo_id)
        return [ExamenDelGrupo(**f) for f in filas]

    def resultados(self, profesor: Profesor, examen_id: int) -> list[ResultadoDeAlumno]:
        with self._bd.transaccion(profesor) as cur:
            repo = RepositorioExamenes(cur)
            if not repo.es_del_profesor(examen_id, profesor.profesor_id):
                raise NoEncontradoError(EXAMEN_AJENO)
            filas = repo.resultados(profesor.profesor_id, examen_id)
        return [ResultadoDeAlumno(**f) for f in filas]

    def calificar_entrega(self, profesor: Profesor, entrega_examen_id: int,
                          datos: CalificacionDeEntrega) -> EntregaDeExamenCalificada:
        with self._bd.transaccion(profesor) as cur:
            fila = RepositorioExamenes(cur).calificar_entrega(
                profesor.profesor_id, entrega_examen_id, datos.calificacion,
                datos.retroalimentacion)
        if fila is None:
            raise NoEncontradoError(ENTREGA_AJENA)
        return EntregaDeExamenCalificada(**fila)

    # ---- alumno -----------------------------------------------------------------
    def mis_examenes(self, alumno: Alumno) -> list[ExamenDelAlumno]:
        with self._bd.transaccion(alumno) as cur:
            filas = RepositorioExamenes(cur).mis_examenes(alumno.alumno_id)
        return [ExamenDelAlumno(**_resumen(f)) for f in filas]

    def detalle(self, alumno: Alumno, examen_id: int) -> DetalleDeExamen:
        with self._bd.transaccion(alumno) as cur:
            return self._detalle(RepositorioExamenes(cur), alumno, examen_id)

    def contestar(self, alumno: Alumno, examen_id: int, datos: IntentoNuevo) -> DetalleDeExamen:
        """Crea el intento, guarda las casillas y lo envía, todo en una transacción.
        Devuelve el puntaje y las respuestas correctas."""
        with self._bd.transaccion(alumno) as cur:
            repo = RepositorioExamenes(cur)
            fila = self._abierto(repo, alumno, examen_id, "en_linea")
            if fila["intento_id"] is not None:
                raise ReglaDeNegocioError(YA_CONTESTADO)
            intento_id = repo.nuevo_intento(examen_id, fila["inscripcion_id"])
            for r in datos.respuestas:
                for opcion_id in r.opciones:
                    if not repo.guardar_respuesta(intento_id, examen_id, r.pregunta_id,
                                                  opcion_id):
                        raise DatoInvalidoError(
                            f"La opción {opcion_id} no es de la pregunta {r.pregunta_id} "
                            "de este examen")
            repo.enviar(intento_id)
            return self._detalle(repo, alumno, examen_id)

    def entregar(self, alumno: Alumno, examen_id: int, datos: ArchivoNuevo) -> EntregaDeExamen:
        """Examen de archivo: una sola entrega, dentro de la ventana; la fecha la pone
        la base."""
        with self._bd.transaccion(alumno) as cur:
            repo = RepositorioExamenes(cur)
            fila = self._abierto(repo, alumno, examen_id, "archivo")
            if fila["entrega_examen_id"] is not None:
                raise ReglaDeNegocioError(YA_ENTREGADO)
            entrega = repo.entregar(examen_id, fila["inscripcion_id"], datos)
        return EntregaDeExamen(**entrega)

    @staticmethod
    def _abierto(repo: RepositorioExamenes, alumno: Alumno, examen_id: int,
                 tipo: str) -> dict:
        fila = repo.uno(alumno.alumno_id, examen_id)
        if fila is None:
            raise NoEncontradoError(EXAMEN_AJENO)
        if fila["tipo"] != tipo:
            raise ReglaDeNegocioError(ES_DE_ARCHIVO if tipo == "en_linea" else ES_EN_LINEA)
        if fila["estado"] != "abierto" and not fila["enviado"]:
            raise ReglaDeNegocioError(NO_ABIERTO)
        return fila

    @staticmethod
    def _detalle(repo: RepositorioExamenes, alumno: Alumno, examen_id: int) -> DetalleDeExamen:
        fila = repo.uno(alumno.alumno_id, examen_id)
        if fila is None:
            raise NoEncontradoError(EXAMEN_AJENO)
        detalle = DetalleDeExamen(**_resumen(fila), instrucciones=fila["instrucciones"])
        if fila["tipo"] == "archivo":
            if fila["estado"] != "proximo":
                detalle.archivo = ArchivoVisible(
                    archivo_ruta=fila["archivo_ruta"],
                    archivo_tamano_bytes=fila["archivo_tamano_bytes"],
                    archivo_tipo=fila["archivo_tipo"])
            if fila["entrega_examen_id"] is not None:
                detalle.mi_entrega = EntregaDeExamen(
                    entrega_examen_id=fila["entrega_examen_id"], examen_id=examen_id,
                    entregada_en=fila["entregada_en"],
                    archivo_ruta=fila["entrega_archivo_ruta"],
                    archivo_tamano_bytes=fila["entrega_archivo_tamano_bytes"],
                    archivo_tipo=fila["entrega_archivo_tipo"],
                    calificacion=fila["calificacion"],
                    retroalimentacion=fila["retroalimentacion"])
        elif fila["enviado"]:
            detalle.preguntas = _armar_preguntas(repo.preguntas(examen_id), True,
                                                 repo.elegidas(fila["intento_id"]))
        elif fila["estado"] == "abierto":
            detalle.preguntas = _armar_preguntas(repo.preguntas(examen_id), False, {})
        return detalle
