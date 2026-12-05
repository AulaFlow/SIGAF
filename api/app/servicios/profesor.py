from __future__ import annotations

from datetime import date

from ..datos.archivos import EXTENSIONES, AlmacenDeArchivos, ArchivoParaDescargar
from ..datos.postgres import BaseDeDatos
from ..dominio.excepciones import FinalValidadaError, NoEncontradoError
from ..dominio.personas import Profesor
from ..esquemas.asistencias import AsistenciaDelGrupo, ListaDeAsistencia, ListaRegistrada
from ..esquemas.calificaciones import (
    CalificacionCorregida,
    CalificacionNueva,
    CalificacionRegistrada,
    CalificacionValidada,
)
from ..esquemas.entregas import CalificacionDeEntrega, EntregaCalificada, EntregaDeTarea
from ..esquemas.profesor import AlumnoDelGrupo, GrupoDelProfesor
from ..esquemas.tareas import Tarea, TareaDelGrupo, TareaNueva
from ..repositorios.asistencias import RepositorioAsistencias
from ..repositorios.profesor import RepositorioProfesor

GRUPO_AJENO = "El grupo no existe o no es tuyo"
INSCRIPCION_AJENA = "La inscripción no existe, no está activa o no es de tus grupos"
TAREA_AJENA = "La tarea no existe o no es de tus grupos"
ENTREGA_AJENA = "La entrega no existe o no es de tus grupos"
CALIFICACION_AJENA = ("La calificación no existe, su inscripción no está activa "
                      "o no es de tus grupos")
FINAL_VALIDADA = "La final ya está validada"
FINAL_AJENA = ("La calificación final no existe, su inscripción no está activa "
               "o no es de tus grupos")


class ServicioProfesor:
    """Casos de uso del profesor. Todo se limita a SUS grupos (profesor_id del token)."""

    def __init__(self, bd: BaseDeDatos, almacen: AlmacenDeArchivos | None = None) -> None:
        self._bd = bd
        self._almacen = almacen   # archivos de las entregas (#29)

    def grupos(self, profesor: Profesor) -> list[GrupoDelProfesor]:
        with self._bd.transaccion(profesor) as cur:
            filas = RepositorioProfesor(cur).grupos(profesor.profesor_id)
        return [GrupoDelProfesor(**f) for f in filas]

    def alumnos_de_grupo(self, profesor: Profesor, grupo_id: int) -> list[AlumnoDelGrupo]:
        with self._bd.transaccion(profesor) as cur:
            repo = RepositorioProfesor(cur)
            if not repo.grupo_es_suyo(grupo_id, profesor.profesor_id):
                raise NoEncontradoError(GRUPO_AJENO)
            filas = repo.alumnos_de_grupo(profesor.profesor_id, grupo_id)
        return [AlumnoDelGrupo(**f) for f in filas]

    def tareas_de_grupo(self, profesor: Profesor, grupo_id: int) -> list[TareaDelGrupo]:
        with self._bd.transaccion(profesor) as cur:
            repo = RepositorioProfesor(cur)
            if not repo.grupo_es_suyo(grupo_id, profesor.profesor_id):
                raise NoEncontradoError(GRUPO_AJENO)
            filas = repo.tareas_de_grupo(grupo_id)
        return [TareaDelGrupo(**f) for f in filas]

    def entregas_de_tarea(self, profesor: Profesor, tarea_id: int) -> list[EntregaDeTarea]:
        with self._bd.transaccion(profesor) as cur:
            repo = RepositorioProfesor(cur)
            if not repo.tarea_es_suya(tarea_id, profesor.profesor_id):
                raise NoEncontradoError(TAREA_AJENA)
            filas = repo.entregas_de_tarea(profesor.profesor_id, tarea_id)
        return [EntregaDeTarea(**f) for f in filas]

    def pasar_lista(self, profesor: Profesor, grupo_id: int,
                    lista: ListaDeAsistencia) -> ListaRegistrada:
        """Todo o nada: si un alumno no está inscrito, no se guarda ningún registro."""
        with self._bd.transaccion(profesor) as cur:
            if not RepositorioProfesor(cur).grupo_es_suyo(grupo_id, profesor.profesor_id):
                raise NoEncontradoError(GRUPO_AJENO)
            repo = RepositorioAsistencias(cur)
            for r in lista.registros:
                if not repo.registrar(grupo_id, r.alumno_id, lista.fecha, r.estado):
                    raise NoEncontradoError(
                        f"El alumno {r.alumno_id} no tiene inscripción activa en el grupo")
        return ListaRegistrada(grupo_id=grupo_id, fecha=lista.fecha,
                               registradas=len(lista.registros))

    def asistencia_de_grupo(self, profesor: Profesor, grupo_id: int,
                            fecha: date) -> list[AsistenciaDelGrupo]:
        with self._bd.transaccion(profesor) as cur:
            if not RepositorioProfesor(cur).grupo_es_suyo(grupo_id, profesor.profesor_id):
                raise NoEncontradoError(GRUPO_AJENO)
            filas = RepositorioAsistencias(cur).del_grupo(profesor.profesor_id, grupo_id, fecha)
        return [AsistenciaDelGrupo(**f) for f in filas]

    def crear_tarea(self, profesor: Profesor, grupo_id: int, datos: TareaNueva) -> Tarea:
        with self._bd.transaccion(profesor) as cur:
            repo = RepositorioProfesor(cur)
            if not repo.grupo_es_suyo(grupo_id, profesor.profesor_id):
                raise NoEncontradoError(GRUPO_AJENO)
            fila = repo.crear_tarea(grupo_id, datos)
        return Tarea(**fila)

    def calificar_entrega(self, profesor: Profesor, entrega_id: int,
                          datos: CalificacionDeEntrega) -> EntregaCalificada:
        with self._bd.transaccion(profesor) as cur:
            fila = RepositorioProfesor(cur).calificar_entrega(
                profesor.profesor_id, entrega_id, datos.calificacion, datos.retroalimentacion
            )
        if fila is None:
            raise NoEncontradoError("La entrega no existe o no es de tus grupos")
        return EntregaCalificada(**fila)

    def archivo_de_entrega(self, profesor: Profesor, entrega_id: int) -> ArchivoParaDescargar:
        """El archivo que subió el alumno (#29). Mismo 404 si la entrega no existe, si es
        de otro profesor o si no tiene archivo en el servidor: no se revela cuál."""
        with self._bd.transaccion(profesor) as cur:
            fila = RepositorioProfesor(cur).archivo_de_entrega(profesor.profesor_id, entrega_id)
        if fila is None:
            raise NoEncontradoError(ENTREGA_AJENA)
        ruta = self._almacen.abrir(fila["archivo_ruta"]) if fila["archivo_ruta"] else None
        if ruta is None:
            # Sin archivo, o entrega de antes del #29 (solo metadatos que mandó la app).
            raise NoEncontradoError("La entrega no tiene un archivo subido")
        tipo = fila["archivo_tipo"]
        return ArchivoParaDescargar(ruta, tipo, f"entrega_{entrega_id}.{EXTENSIONES[tipo]}")

    def registrar_calificacion(self, profesor: Profesor,
                               datos: CalificacionNueva) -> CalificacionRegistrada:
        with self._bd.transaccion(profesor) as cur:
            fila = RepositorioProfesor(cur).registrar_calificacion(
                profesor.profesor_id, datos.inscripcion_id, datos.tipo, datos.valor
            )
        if fila is None:
            raise NoEncontradoError(INSCRIPCION_AJENA)
        return CalificacionRegistrada(**fila)

    def corregir_calificacion(self, profesor: Profesor, calificacion_id: int,
                              datos: CalificacionCorregida) -> CalificacionRegistrada:
        """Cambia el valor de un parcial o de una final que todavía no está validada.

        404 si no es suya (o la inscripción no está activa); 409 si es una final validada."""
        with self._bd.transaccion(profesor) as cur:
            repo = RepositorioProfesor(cur)
            actual = repo.calificacion_del_profesor(profesor.profesor_id, calificacion_id)
            if actual is None:
                raise NoEncontradoError(CALIFICACION_AJENA)
            if actual["tipo"] == "final" and actual["validada"]:
                raise FinalValidadaError(FINAL_VALIDADA)
            fila = repo.corregir_calificacion(calificacion_id, datos.valor)
        if fila is None:      # no debería pasar: la fila está bloqueada desde el paso 1
            raise FinalValidadaError(FINAL_VALIDADA)
        return CalificacionRegistrada(**fila)

    def validar_calificacion_final(self, profesor: Profesor,
                                   calificacion_id: int) -> CalificacionValidada:
        """Marca la final como validada; desde ahí cuenta en la boleta y la situación académica.

        Validar dos veces no es un error: la fila ya validada se devuelve igual."""
        with self._bd.transaccion(profesor) as cur:
            fila = RepositorioProfesor(cur).validar_calificacion_final(
                profesor.profesor_id, calificacion_id
            )
        if fila is None:
            raise NoEncontradoError(FINAL_AJENA)
        return CalificacionValidada(**fila)
