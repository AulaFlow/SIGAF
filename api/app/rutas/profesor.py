"""Rutas del profesor. Todo se limita a SUS grupos (profesor_id del token)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import FileResponse

from ..dominio.personas import Profesor, Rol
from ..esquemas.asistencias import AsistenciaDelGrupo, ListaDeAsistencia, ListaRegistrada
from ..esquemas.calificaciones import (
    CalificacionCorregida,
    CalificacionNueva,
    CalificacionRegistrada,
    CalificacionValidada,
)
from ..esquemas.entregas import CalificacionDeEntrega, EntregaCalificada, EntregaDeTarea
from ..esquemas.estadisticas import ResumenDeGrupo
from ..esquemas.examenes import (
    EntregaDeExamenCalificada,
    ExamenCreado,
    ExamenDelGrupo,
    ExamenNuevo,
    ResultadoDeAlumno,
)
from ..esquemas.profesor import AlumnoDelGrupo, GrupoDelProfesor
from ..esquemas.tareas import Tarea, TareaDelGrupo, TareaNueva
from ..seguridad import requiere_rol
from .respuestas import CONFLICTO, FINAL_YA_VALIDADA, NO_ENCONTRADO, SIN_ANALITICA, errores
from .servicios import Estadisticas, Examenes, IdRuta, Profesores

router = APIRouter(prefix="/profesor", tags=["profesor"], responses=errores())

ProfesorActual = Annotated[Profesor, Depends(requiere_rol(Rol.PROFESOR))]


@router.get("/grupos", response_model=list[GrupoDelProfesor], summary="Mis grupos")
def grupos(profesor: ProfesorActual, servicio: Profesores) -> list[GrupoDelProfesor]:
    """Grupos que imparte el profesor, con cupo e inscritos."""
    return servicio.grupos(profesor)


@router.get("/grupos/{grupo_id}/alumnos", response_model=list[AlumnoDelGrupo],
            summary="Alumnos de mi grupo", responses=errores(NO_ENCONTRADO))
def alumnos_de_grupo(grupo_id: IdRuta, profesor: ProfesorActual,
                     servicio: Profesores) -> list[AlumnoDelGrupo]:
    """Lista del grupo con nombre (descifrado solo para sus grupos), inscripcion_id (para
    calificar) y los parciales y la final que ya tiene capturados."""
    return servicio.alumnos_de_grupo(profesor, grupo_id)


@router.get("/grupos/{grupo_id}/tareas", response_model=list[TareaDelGrupo],
            summary="Tareas de mi grupo", responses=errores(NO_ENCONTRADO))
def tareas_de_grupo(grupo_id: IdRuta, profesor: ProfesorActual,
                    servicio: Profesores) -> list[TareaDelGrupo]:
    """Tareas del grupo, de la más reciente a la más vieja, con entregas y sin calificar."""
    return servicio.tareas_de_grupo(profesor, grupo_id)


@router.get("/tareas/{tarea_id}/entregas", response_model=list[EntregaDeTarea],
            summary="Entregas de una tarea", responses=errores(NO_ENCONTRADO))
def entregas_de_tarea(tarea_id: IdRuta, profesor: ProfesorActual,
                      servicio: Profesores) -> list[EntregaDeTarea]:
    """Quién entregó, cuándo, si fue tardía y su calificación. El entrega_id es el
    que se usa para calificar."""
    return servicio.entregas_de_tarea(profesor, tarea_id)


@router.put("/grupos/{grupo_id}/asistencias", response_model=ListaRegistrada,
            summary="Pasar lista", responses=errores(NO_ENCONTRADO))
def pasar_lista(grupo_id: IdRuta, lista: ListaDeAsistencia, profesor: ProfesorActual,
                servicio: Profesores) -> ListaRegistrada:
    """Estado de cada alumno ese día. Si ya había lista ese día, se corrige.
    Todo o nada: si un alumno no está inscrito en el grupo, no se guarda nada (404)."""
    return servicio.pasar_lista(profesor, grupo_id, lista)


@router.get("/grupos/{grupo_id}/asistencias", response_model=list[AsistenciaDelGrupo],
            summary="Lista de asistencia de un día", responses=errores(NO_ENCONTRADO))
def asistencia_de_grupo(grupo_id: IdRuta, fecha: date, profesor: ProfesorActual,
                        servicio: Profesores) -> list[AsistenciaDelGrupo]:
    """Los alumnos del grupo con su estado en esa fecha (?fecha=AAAA-MM-DD); null si falta."""
    return servicio.asistencia_de_grupo(profesor, grupo_id, fecha)


@router.post("/grupos/{grupo_id}/tareas", response_model=Tarea,
             status_code=status.HTTP_201_CREATED, summary="Crear una tarea",
             responses=errores(NO_ENCONTRADO))
def crear_tarea(grupo_id: IdRuta, datos: TareaNueva, profesor: ProfesorActual,
                servicio: Profesores) -> Tarea:
    """El profesor fija la fecha límite y el margen de entrega tardía (48 h si no lo da)."""
    return servicio.crear_tarea(profesor, grupo_id, datos)


@router.put("/entregas/{entrega_id}/calificacion", response_model=EntregaCalificada,
            summary="Calificar una entrega", responses=errores(NO_ENCONTRADO))
def calificar_entrega(entrega_id: IdRuta, datos: CalificacionDeEntrega,
                      profesor: ProfesorActual, servicio: Profesores) -> EntregaCalificada:
    """Calificación de 0 a 10 y retroalimentación opcional."""
    return servicio.calificar_entrega(profesor, entrega_id, datos)


@router.get("/entregas/{entrega_id}/archivo", response_class=FileResponse,
            summary="Ver el archivo de una entrega",
            responses={**errores(NO_ENCONTRADO),
                       200: {"description": "El archivo que subió el alumno",
                             "content": {"image/jpeg": {}, "image/png": {},
                                         "application/pdf": {}}}})
def archivo_de_entrega(entrega_id: IdRuta, profesor: ProfesorActual,
                       servicio: Profesores) -> FileResponse:
    """Solo el profesor del grupo (#29). 404 igual si no existe, si es de otro grupo o si
    la entrega no tiene archivo. "inline" para que la app o el navegador lo muestren."""
    archivo = servicio.archivo_de_entrega(profesor, entrega_id)
    return FileResponse(archivo.ruta, media_type=archivo.tipo, filename=archivo.nombre,
                        content_disposition_type="inline",
                        headers={"X-Content-Type-Options": "nosniff",
                                 "Cache-Control": "private, no-store"})


@router.post("/calificaciones", response_model=CalificacionRegistrada,
             status_code=status.HTTP_201_CREATED, summary="Registrar una calificación",
             responses=errores(NO_ENCONTRADO, CONFLICTO))
def registrar_calificacion(datos: CalificacionNueva, profesor: ProfesorActual,
                           servicio: Profesores) -> CalificacionRegistrada:
    """Parcial o final de una inscripción de sus grupos."""
    return servicio.registrar_calificacion(profesor, datos)


@router.put("/calificaciones/{calificacion_id}", response_model=CalificacionRegistrada,
            summary="Corregir una calificación",
            responses=errores(NO_ENCONTRADO, FINAL_YA_VALIDADA))
def corregir_calificacion(calificacion_id: IdRuta, datos: CalificacionCorregida,
                          profesor: ProfesorActual,
                          servicio: Profesores) -> CalificacionRegistrada:
    """Nuevo valor (0 a 10) de un parcial o de una final de sus grupos. Una final ya validada no
    se puede corregir (409). El cambio queda en la bitácora de calificaciones."""
    return servicio.corregir_calificacion(profesor, calificacion_id, datos)


@router.put("/calificaciones/{calificacion_id}/validar", response_model=CalificacionValidada,
            summary="Validar una calificación final", responses=errores(NO_ENCONTRADO))
def validar_calificacion_final(calificacion_id: IdRuta, profesor: ProfesorActual,
                               servicio: Profesores) -> CalificacionValidada:
    """Solo finales de inscripciones activas de sus grupos. Desde que se valida, cuenta en
    la boleta y la situación académica del alumno. 404 si no existe, no es final o no es suya."""
    return servicio.validar_calificacion_final(profesor, calificacion_id)


@router.get("/grupos/{grupo_id}/resumen", response_model=list[ResumenDeGrupo],
            summary="Resumen de mi grupo", responses=errores(NO_ENCONTRADO, SIN_ANALITICA))
def resumen_de_grupo(grupo_id: IdRuta, profesor: ProfesorActual,
                     servicio: Estadisticas) -> list[ResumenDeGrupo]:
    """Promedio, % de aprobados y % de asistencia del grupo (desde MongoDB)."""
    return servicio.resumen_de_grupo(profesor, grupo_id)


@router.post("/grupos/{grupo_id}/examenes", response_model=ExamenCreado,
             status_code=status.HTTP_201_CREATED, summary="Crear un examen",
             responses=errores(NO_ENCONTRADO))
def crear_examen(grupo_id: IdRuta, datos: ExamenNuevo, profesor: ProfesorActual,
                 servicio: Examenes) -> ExamenCreado:
    """tipo en_linea: preguntas con 2 a 6 opciones y al menos una correcta (si hay varias,
    el alumno tiene que marcar exactamente esas). tipo archivo: el archivo ya subido y sin
    preguntas. Un solo intento o entrega por alumno. Se guarda todo o nada."""
    return servicio.crear(profesor, grupo_id, datos)


@router.get("/grupos/{grupo_id}/examenes", response_model=list[ExamenDelGrupo],
            summary="Exámenes de mi grupo", responses=errores(NO_ENCONTRADO))
def examenes_de_grupo(grupo_id: IdRuta, profesor: ProfesorActual,
                      servicio: Examenes) -> list[ExamenDelGrupo]:
    """Del más reciente al más viejo, con cuántos lo enviaron, cuántas entregas de archivo
    faltan por calificar y el promedio."""
    return servicio.de_grupo(profesor, grupo_id)


@router.get("/examenes/{examen_id}/resultados", response_model=list[ResultadoDeAlumno],
            summary="Resultados de un examen", responses=errores(NO_ENCONTRADO))
def resultados_de_examen(examen_id: IdRuta, profesor: ProfesorActual,
                         servicio: Examenes) -> list[ResultadoDeAlumno]:
    """Todos los inscritos; enviado_en y puntaje en null si no lo contestó. En los de
    archivo trae entrega_examen_id (para calificar) y el archivo del alumno."""
    return servicio.resultados(profesor, examen_id)


@router.put("/entregas-examen/{entrega_examen_id}/calificacion",
            response_model=EntregaDeExamenCalificada,
            summary="Calificar un examen de archivo", responses=errores(NO_ENCONTRADO))
def calificar_examen(entrega_examen_id: IdRuta, datos: CalificacionDeEntrega,
                     profesor: ProfesorActual,
                     servicio: Examenes) -> EntregaDeExamenCalificada:
    """Calificación 0-10 y retroalimentación. Se puede corregir después."""
    return servicio.calificar_entrega(profesor, entrega_examen_id, datos)
