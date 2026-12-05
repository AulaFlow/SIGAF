from __future__ import annotations

from typing import BinaryIO

from ..datos.archivos import AlmacenDeArchivos, ArchivoGuardado
from ..datos.postgres import BaseDeDatos
from ..dominio.excepciones import NoEncontradoError
from ..dominio.personas import Alumno
from ..esquemas.alumno import (
    EntregaDelAlumno,
    Horario,
    MateriaBoleta,
    MateriaEnComun,
    MateriaInscrita,
    MisDatos,
    Pendiente,
    PerfilDeProfesor,
    ProfesorDeMateria,
    SituacionAcademica,
    TareaDelAlumno,
)
from ..esquemas.asistencias import AsistenciaDelAlumno
from ..esquemas.entregas import EntregaNueva, EntregaRegistrada
from ..repositorios.alumno import RepositorioAlumno
from ..repositorios.asistencias import RepositorioAsistencias
from ..repositorios.entregas import RepositorioEntregas


class ServicioAlumno:
    """Todo lo que hace un alumno sobre SUS datos. El alumno_id sale siempre del
    objeto Alumno (construido a partir del token), nunca de la petición."""

    def __init__(self, bd: BaseDeDatos, almacen: AlmacenDeArchivos | None = None) -> None:
        self._bd = bd
        self._almacen = almacen   # archivos de las entregas (#29)

    def mis_datos(self, alumno: Alumno) -> MisDatos:
        with self._bd.transaccion(alumno) as cur:
            fila = RepositorioAlumno(cur).mis_datos()
        if fila is None:
            raise NoEncontradoError("No hay datos personales registrados")
        return MisDatos(**fila)

    def boleta(self, alumno: Alumno) -> list[MateriaBoleta]:
        with self._bd.transaccion(alumno) as cur:
            filas = RepositorioAlumno(cur).boleta(alumno.alumno_id)
        return [MateriaBoleta(**f) for f in filas]

    def pendientes(self, alumno: Alumno) -> list[Pendiente]:
        with self._bd.transaccion(alumno) as cur:
            filas = RepositorioAlumno(cur).pendientes(alumno.alumno_id)
        return [Pendiente(**f) for f in filas]

    def tarea(self, alumno: Alumno, tarea_id: int) -> TareaDelAlumno:
        with self._bd.transaccion(alumno) as cur:
            fila = RepositorioAlumno(cur).tarea(alumno.alumno_id, tarea_id)
        if fila is None:
            # Mismo mensaje si no existe o si no es suya: no revela tareas ajenas.
            raise NoEncontradoError("La tarea no existe o no es de tus grupos")
        return TareaDelAlumno(**fila)

    def mis_entregas(self, alumno: Alumno) -> list[EntregaDelAlumno]:
        with self._bd.transaccion(alumno) as cur:
            filas = RepositorioAlumno(cur).mis_entregas(alumno.alumno_id)
        return [EntregaDelAlumno(**f) for f in filas]

    def mis_asistencias(self, alumno: Alumno) -> list[AsistenciaDelAlumno]:
        with self._bd.transaccion(alumno) as cur:
            filas = RepositorioAsistencias(cur).del_alumno(alumno.alumno_id)
        return [AsistenciaDelAlumno(**f) for f in filas]

    def mis_materias(self, alumno: Alumno) -> list[MateriaInscrita]:
        with self._bd.transaccion(alumno) as cur:
            repo = RepositorioAlumno(cur)
            filas = repo.mis_materias(alumno.alumno_id)
            horarios = repo.mis_horarios(alumno.alumno_id)
        por_grupo: dict[int, list[Horario]] = {}
        for h in horarios:
            por_grupo.setdefault(h["grupo_id"], []).append(Horario(**h))
        return [
            MateriaInscrita(
                inscripcion_id=f["inscripcion_id"], grupo_id=f["grupo_id"], grupo=f["grupo"],
                materia_clave=f["materia_clave"], materia=f["materia"], periodo=f["periodo"],
                profesor=ProfesorDeMateria(
                    profesor_id=f["profesor_id"], nombre=f["profesor_nombre"],
                    apellidos=f["profesor_apellidos"], correo=f["profesor_correo"]),
                horario=por_grupo.get(f["grupo_id"], []),
            )
            for f in filas
        ]

    def perfil_de_profesor(self, alumno: Alumno, profesor_id: int) -> PerfilDeProfesor:
        with self._bd.transaccion(alumno) as cur:
            repo = RepositorioAlumno(cur)
            fila = repo.perfil_de_profesor(alumno.alumno_id, profesor_id)
            if fila is None:
                # Mismo mensaje si no existe o si no le da clases: no revela otros profes.
                raise NoEncontradoError("El profesor no existe o no te da clases")
            materias = repo.materias_en_comun(alumno.alumno_id, profesor_id)
        return PerfilDeProfesor(**fila, materias_en_comun=[MateriaEnComun(**m) for m in materias])

    def situacion(self, alumno: Alumno) -> SituacionAcademica:
        with self._bd.transaccion(alumno) as cur:
            fila = RepositorioAlumno(cur).situacion(alumno.alumno_id)
        if fila is None:
            raise NoEncontradoError("No se encontró la situación académica")
        return SituacionAcademica(**fila)

    def entregar(self, alumno: Alumno, tarea_id: int, datos: EntregaNueva) -> EntregaRegistrada:
        with self._bd.transaccion(alumno) as cur:
            repo = RepositorioEntregas(cur)
            inscripcion_id = repo.inscripcion_para_tarea(tarea_id, alumno.alumno_id)
            if inscripcion_id is None:
                # Mismo mensaje si no existe o si no es suya: no revela tareas ajenas.
                raise NoEncontradoError("La tarea no existe o no es de tus grupos")
            fila = repo.registrar(tarea_id, inscripcion_id, datos)
        # Si pasó el margen, la base lanzó SG001 y aquí ya llegó EntregaFueraDeTiempoError.
        return EntregaRegistrada(**fila)

    def entregar_archivo(self, alumno: Alumno, tarea_id: int,
                         archivo: BinaryIO) -> EntregaRegistrada:
        """Guarda el archivo en disco y registra la entrega con su ruta (#29).

        Orden: 1) que la tarea sea suya (si no, ni se toca el disco), 2) guardar el
        archivo, 3) INSERT. Si el INSERT o el commit fallan (fuera de tiempo, ya la
        había entregado, base caída), se borra el archivo: no quedan archivos huérfanos.
        """
        guardado: ArchivoGuardado | None = None
        try:
            with self._bd.transaccion(alumno) as cur:
                repo = RepositorioEntregas(cur)
                inscripcion_id = repo.inscripcion_para_tarea(tarea_id, alumno.alumno_id)
                if inscripcion_id is None:
                    raise NoEncontradoError("La tarea no existe o no es de tus grupos")
                guardado = self._almacen.guardar(str(tarea_id), archivo)
                datos = EntregaNueva(archivo_ruta=guardado.ruta,
                                     archivo_tamano_bytes=guardado.tamano_bytes,
                                     archivo_tipo=guardado.tipo)
                fila = repo.registrar(tarea_id, inscripcion_id, datos)
        except BaseException:
            if guardado is not None:
                self._almacen.borrar(guardado.ruta)
            raise
        return EntregaRegistrada(**fila)
