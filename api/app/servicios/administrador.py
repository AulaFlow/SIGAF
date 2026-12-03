from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

import bcrypt
import psycopg

from ..datos.enrutador import BaseDistribuida
from ..datos.postgres import BaseDeDatos
from ..dominio.excepciones import NoEncontradoError, ReglaDeNegocioError
from ..dominio.personas import Administrador
from ..esquemas.administrador import (
    AlumnoAdmin,
    AlumnoCambios,
    AlumnoCreado,
    AlumnoNuevo,
    Carrera,
    DatosDeAlumno,
    GrupoAdmin,
    GrupoCambios,
    GrupoNuevo,
    HorarioDeGrupo,
    HorarioNuevo,
    Materia,
    Periodo,
    ProfesorAdmin,
    ProfesorCambios,
    ProfesorCreado,
    ProfesorNuevo,
)
from ..esquemas.inscripciones import InscripcionCreada, InscripcionPorAdmin
from ..repositorios.administrador import RepositorioAdministracion, RepositorioAdministrador
from .inscripciones import ServicioInscripciones

T = TypeVar("T")
COSTO_BCRYPT = 12          # el mismo que las cuentas de prueba (db/README.md)


def hashear(contrasena: str) -> str:
    """bcrypt con sal nueva. Tarda ~200 ms a propósito: se llama FUERA de la transacción."""
    return bcrypt.hashpw(contrasena.encode(), bcrypt.gensalt(COSTO_BCRYPT)).decode()


def _juntar(filas: list[dict], clave: str, limite: int) -> list[dict]:
    """Junta lo de A y B ordenado por id y respeta el límite (paginación por id)."""
    return sorted(filas, key=lambda f: f[clave])[:limite]

Consulta = Callable[[psycopg.Cursor], list[int]]


class ServicioAdministrador:
    """Operaciones del administrador.

    El administrador no pertenece a ningún centro, así que su token no dice a qué
    fragmento ir. Antes de operar se averigua el centro del registro (grupo o alumno)
    y la transacción se abre en ese fragmento con centro_academico_id explícito.
    """

    def __init__(self, bd: BaseDeDatos) -> None:
        self._bd = bd

    def inscribir(self, admin: Administrador, datos: InscripcionPorAdmin) -> InscripcionCreada:
        centro = self._ubicar(
            admin, lambda cur: RepositorioAdministrador(cur).centros_del_grupo(datos.grupo_id),
            "El grupo no existe")
        # Si el alumno es de otro centro, en ese fragmento no existe: el procedimiento
        # responde P0002 ("El alumno ... no existe") y la API, 404.
        return ServicioInscripciones(self._bd).inscribir(
            admin, datos.grupo_id, datos.alumno_id, centro_academico_id=centro)

    def datos_alumno(self, admin: Administrador, alumno_id: int) -> DatosDeAlumno:
        centro = self._ubicar(
            admin, lambda cur: RepositorioAdministrador(cur).centros_del_alumno(alumno_id),
            "El alumno no existe")
        with self._bd.transaccion(admin, centro_academico_id=centro) as cur:
            fila = RepositorioAdministrador(cur).datos_alumno(alumno_id)
        if fila is None:   # existe el alumno pero no tiene datos personales registrados
            raise NoEncontradoError("El alumno no tiene datos personales registrados")
        return DatosDeAlumno(**fila)

    # ------------------------------------------------- catálogos (solo lectura, #62)

    def carreras(self, admin: Administrador) -> list[Carrera]:
        with self._bd.transaccion(admin) as cur:          # replicado: cualquier fragmento
            return [Carrera(**f) for f in RepositorioAdministracion(cur).carreras()]

    def periodos(self, admin: Administrador) -> list[Periodo]:
        with self._bd.transaccion(admin) as cur:
            return [Periodo(**f) for f in RepositorioAdministracion(cur).periodos()]

    def materias(self, admin: Administrador, carrera_id: int | None) -> list[Materia]:
        with self._bd.transaccion(admin) as cur:
            return [Materia(**f) for f in RepositorioAdministracion(cur).materias(carrera_id)]

    # ------------------------------------------------- alumnos (#62)

    def crear_alumno(self, admin: Administrador, datos: AlumnoNuevo) -> AlumnoCreado:
        centro = self._en_catalogo(
            admin, lambda r: r.centro_de_carrera(datos.carrera_id), "La carrera no existe")
        hash_ = hashear(datos.contrasena)
        # usuario va en A y en B; alumno y sus datos personales, solo en su fragmento.
        with self._bd.transaccion_global(admin) as tx:
            propio = RepositorioAdministracion(tx.en(centro))
            usuario_id = propio.insertar_usuario(datos.correo, hash_, "alumno")
            for cur in tx.otros(centro):
                RepositorioAdministracion(cur).copiar_usuario(usuario_id, datos.correo, hash_,
                                                              "alumno")
            alumno_id = propio.insertar_alumno(usuario_id, datos.carrera_id, datos.matricula,
                                               datos.semestre)
            propio.guardar_datos_personales(alumno_id, datos.nombre, datos.apellidos)
        return AlumnoCreado(alumno_id=alumno_id, usuario_id=usuario_id,
                            centro_academico_id=centro)

    def alumnos(self, admin: Administrador, carrera_id: int | None, activo: bool | None,
                desde: int, limite: int) -> list[AlumnoAdmin]:
        filas = self._bd.en_todos(lambda cur: RepositorioAdministracion(cur).alumnos(
            carrera_id, activo, desde, limite), admin)
        return [AlumnoAdmin(**f) for f in _juntar(filas, "alumno_id", limite)]

    def alumno(self, admin: Administrador, alumno_id: int) -> AlumnoAdmin:
        centro = self._ubicar(
            admin, lambda cur: RepositorioAdministrador(cur).centros_del_alumno(alumno_id),
            "El alumno no existe")
        with self._bd.transaccion(admin, centro_academico_id=centro) as cur:
            fila = RepositorioAdministracion(cur).alumno(alumno_id)
        return AlumnoAdmin(**self._existe(fila, "El alumno no existe"))

    def cambiar_alumno(self, admin: Administrador, alumno_id: int,
                       cambios: AlumnoCambios) -> AlumnoAdmin:
        centro = self._ubicar(
            admin, lambda cur: RepositorioAdministrador(cur).centros_del_alumno(alumno_id),
            "El alumno no existe")
        hash_ = hashear(cambios.contrasena) if cambios.contrasena else None
        with self._bd.transaccion_global(admin) as tx:
            propio = RepositorioAdministracion(tx.en(centro))
            usuario_id = self._existe(propio.actualizar_alumno(alumno_id, cambios.semestre),
                                      "El alumno no existe")
            if cambios.nombre is not None and cambios.apellidos is not None:
                propio.guardar_datos_personales(alumno_id, cambios.nombre, cambios.apellidos)
            self._cambiar_usuario(tx.todos(), usuario_id, cambios.correo, hash_,
                                  cambios.activo)
        return self.alumno(admin, alumno_id)

    # ------------------------------------------------- profesores (#62)

    def crear_profesor(self, admin: Administrador, datos: ProfesorNuevo) -> ProfesorCreado:
        centro = self._en_catalogo(
            admin, lambda r: r.centro(datos.centro_academico_id),
            "El centro académico no existe")
        hash_ = hashear(datos.contrasena)
        with self._bd.transaccion_global(admin) as tx:
            propio = RepositorioAdministracion(tx.en(centro))
            usuario_id = propio.insertar_usuario(datos.correo, hash_, "profesor")
            for cur in tx.otros(centro):
                RepositorioAdministracion(cur).copiar_usuario(usuario_id, datos.correo, hash_,
                                                              "profesor")
            profesor_id = propio.insertar_profesor(usuario_id, centro, datos.num_empleado,
                                                   datos.nombre, datos.apellidos)
        return ProfesorCreado(profesor_id=profesor_id, usuario_id=usuario_id,
                              centro_academico_id=centro)

    def profesores(self, admin: Administrador, centro_academico_id: int | None,
                   activo: bool | None, desde: int, limite: int) -> list[ProfesorAdmin]:
        filas = self._bd.en_todos(lambda cur: RepositorioAdministracion(cur).profesores(
            centro_academico_id, activo, desde, limite), admin)
        return [ProfesorAdmin(**f) for f in _juntar(filas, "profesor_id", limite)]

    def profesor(self, admin: Administrador, profesor_id: int) -> ProfesorAdmin:
        centro = self._centro_del_profesor(admin, profesor_id)
        with self._bd.transaccion(admin, centro_academico_id=centro) as cur:
            fila = RepositorioAdministracion(cur).profesor(profesor_id)
        return ProfesorAdmin(**self._existe(fila, "El profesor no existe"))

    def cambiar_profesor(self, admin: Administrador, profesor_id: int,
                         cambios: ProfesorCambios) -> ProfesorAdmin:
        centro = self._centro_del_profesor(admin, profesor_id)
        hash_ = hashear(cambios.contrasena) if cambios.contrasena else None
        with self._bd.transaccion_global(admin) as tx:
            usuario_id = self._existe(
                RepositorioAdministracion(tx.en(centro)).actualizar_profesor(
                    profesor_id, cambios.num_empleado, cambios.nombre, cambios.apellidos),
                "El profesor no existe")
            self._cambiar_usuario(tx.todos(), usuario_id, cambios.correo, hash_,
                                  cambios.activo)
        return self.profesor(admin, profesor_id)

    # ------------------------------------------------- grupos y horarios (#62)

    def crear_grupo(self, admin: Administrador, datos: GrupoNuevo) -> GrupoAdmin:
        # El grupo va al fragmento de su materia. Si el profesor vive en el otro
        # fragmento, la llave foránea lo rechaza (404): no puede dar clases ahí.
        centro = self._en_catalogo(
            admin, lambda r: r.centro_de_materia(datos.materia_id), "La materia no existe")
        with self._bd.transaccion(admin, centro_academico_id=centro) as cur:
            repo = RepositorioAdministracion(cur)
            grupo_id = repo.insertar_grupo(datos.materia_id, datos.profesor_id,
                                           datos.periodo_id, datos.clave, datos.cupo)
            for h in datos.horarios:
                repo.insertar_horario(grupo_id, h.dia_semana, h.hora_inicio, h.hora_fin, h.aula)
        return self.grupo(admin, grupo_id)

    def grupos(self, admin: Administrador, periodo_id: int | None, materia_id: int | None,
               profesor_id: int | None, desde: int, limite: int) -> list[GrupoAdmin]:
        filas = self._bd.en_todos(lambda cur: RepositorioAdministracion(cur).grupos(
            periodo_id, materia_id, profesor_id, desde, limite), admin)
        return [GrupoAdmin(**f) for f in _juntar(filas, "grupo_id", limite)]

    def grupo(self, admin: Administrador, grupo_id: int) -> GrupoAdmin:
        centro = self._centro_del_grupo(admin, grupo_id)
        with self._bd.transaccion(admin, centro_academico_id=centro) as cur:
            repo = RepositorioAdministracion(cur)
            fila = self._existe(repo.grupo(grupo_id), "El grupo no existe")
            horarios = [HorarioDeGrupo(**h) for h in repo.horarios(grupo_id)]
        return GrupoAdmin(**fila, horarios=horarios)

    def cambiar_grupo(self, admin: Administrador, grupo_id: int,
                      cambios: GrupoCambios) -> GrupoAdmin:
        centro = self._centro_del_grupo(admin, grupo_id)
        with self._bd.transaccion(admin, centro_academico_id=centro) as cur:
            repo = RepositorioAdministracion(cur)
            actual = self._existe(repo.grupo(grupo_id), "El grupo no existe")
            if cambios.cupo is not None and cambios.cupo < actual["inscritos"]:
                raise ReglaDeNegocioError(
                    f"El cupo no puede ser menor que los {actual['inscritos']} inscritos")
            repo.actualizar_grupo(grupo_id, cambios.profesor_id, cambios.clave, cambios.cupo)
        return self.grupo(admin, grupo_id)

    def agregar_horario(self, admin: Administrador, grupo_id: int,
                        horario: HorarioNuevo) -> HorarioDeGrupo:
        centro = self._centro_del_grupo(admin, grupo_id)
        with self._bd.transaccion(admin, centro_academico_id=centro) as cur:
            horario_id = RepositorioAdministracion(cur).insertar_horario(
                grupo_id, horario.dia_semana, horario.hora_inicio, horario.hora_fin,
                horario.aula)
        return HorarioDeGrupo(horario_id=horario_id, **horario.model_dump())

    # ------------------------------------------------- ayudantes

    def _en_catalogo(self, admin: Administrador,
                     consulta: Callable[[RepositorioAdministracion], list[T]],
                     si_no_existe: str) -> T:
        """Un dato de un catálogo replicado (cualquier fragmento sirve)."""
        with self._bd.transaccion(admin) as cur:
            filas = consulta(RepositorioAdministracion(cur))
        if not filas:
            raise NoEncontradoError(si_no_existe)
        return filas[0]

    def _centro_del_grupo(self, admin: Administrador, grupo_id: int) -> int:
        return self._ubicar(
            admin, lambda cur: RepositorioAdministrador(cur).centros_del_grupo(grupo_id),
            "El grupo no existe")

    def _centro_del_profesor(self, admin: Administrador, profesor_id: int) -> int:
        return self._ubicar(
            admin, lambda cur: RepositorioAdministracion(cur).centros_del_profesor(profesor_id),
            "El profesor no existe")

    @staticmethod
    def _existe(valor: T | None, si_no_existe: str) -> T:
        if valor is None:
            raise NoEncontradoError(si_no_existe)
        return valor

    @staticmethod
    def _cambiar_usuario(cursores: list[psycopg.Cursor], usuario_id: int, correo: str | None,
                         hash_: str | None, activo: bool | None) -> None:
        """usuario es replicado: el mismo cambio en cada fragmento (dentro del 2PC)."""
        if correo is None and hash_ is None and activo is None:
            return
        for cur in cursores:
            if not RepositorioAdministracion(cur).actualizar_usuario(usuario_id, correo, hash_,
                                                                     activo):
                # Si falta en un fragmento, A y B no cuadran: mejor un 500 visible
                # (y el 2PC revierte todo) que dejarlos más distintos.
                raise RuntimeError(f"El usuario {usuario_id} no está en todos los fragmentos")

    def _ubicar(self, admin: Administrador, consulta: Consulta, si_no_existe: str) -> int:
        """Centro del registro.

        PROVISIONAL, pendiente de decisión del equipo (fragmentación): se pregunta en
        cada fragmento con en_todos(). Las otras opciones solo cambian este método.
        Con una sola base (desarrollo sin directorio) se pregunta en esa.
        """
        if isinstance(self._bd, BaseDistribuida):
            centros = set(self._bd.en_todos(consulta, admin))
        else:
            with self._bd.transaccion(admin) as cur:
                centros = set(consulta(cur))
        if not centros:
            raise NoEncontradoError(si_no_existe)
        if len(centros) > 1:
            # Los ids de A y B no se repiten (reparto, #8); si pasa, es un error de datos.
            raise RuntimeError("El mismo id aparece en más de un centro")
        return centros.pop()
