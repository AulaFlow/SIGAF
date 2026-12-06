"""Pruebas de las rutas HTTP (issue #23), sin base de datos ni MongoDB.

La persona y los servicios se sustituyen con app.dependency_overrides: así se prueba
solo la capa HTTP (roles, validación, códigos y a qué servicio llama cada ruta).
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.dependencias import obtener_estadisticas
from app.dominio.excepciones import FinalValidadaError, NoEncontradoError, ReglaDeNegocioError
from app.dominio.personas import Administrador, Alumno, Persona, Profesor
from app.esquemas.alumno import (
    EntregaDelAlumno,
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
from app.esquemas.asistencias import AsistenciaDelAlumno, AsistenciaDelGrupo, ListaRegistrada
from app.esquemas.calificaciones import CalificacionRegistrada, CalificacionValidada
from app.esquemas.entregas import EntregaCalificada, EntregaDeTarea, EntregaRegistrada
from app.esquemas.estadisticas import (
    ActividadDelAlumno,
    Distribucion,
    EntregasCentro,
    PromedioMateria,
    RangoCalificaciones,
    ResumenDeGrupo,
)
from app.esquemas.examenes import (
    DetalleDeExamen,
    EntregaDeExamen,
    EntregaDeExamenCalificada,
    ExamenCreado,
    ExamenDelAlumno,
    ExamenDelGrupo,
    ResultadoDeAlumno,
)
from app.esquemas.inscripciones import InscripcionCreada
from app.esquemas.profesor import AlumnoDelGrupo, GrupoDelProfesor
from app.esquemas.tareas import Tarea, TareaDelGrupo
from app.main import crear_app
from app.rutas.servicios import (
    servicio_alumno,
    servicio_examenes,
    servicio_inscripciones,
    servicio_profesor,
)
from app.seguridad import requiere_rol, usuario_actual
from app.servicios.alumno import ServicioAlumno
from app.servicios.estadisticas import ServicioEstadisticas
from app.servicios.examenes import ServicioExamenes
from app.servicios.inscripciones import ServicioInscripciones
from app.servicios.profesor import ServicioProfesor
from tests.fakes import configuracion, mongo_falso

AHORA = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
ALUMNO = Alumno(usuario_id=10, correo="alumno@sigaf.test", alumno_id=7, centro_academico_id=2)
PROFESOR = Profesor(usuario_id=20, correo="profe@sigaf.test", profesor_id=3,
                    centro_academico_id=1)
ADMIN = Administrador(usuario_id=1, correo="admin@sigaf.test")


class Entorno:
    """La app con servicios falsos (Mock con la forma del servicio real)."""

    def __init__(self) -> None:
        self.app: FastAPI = crear_app(configuracion(), fabrica_pool=lambda config: None,
                                      fabrica_mongo=mongo_falso)
        self.alumnos = Mock(spec=ServicioAlumno)
        self.profesores = Mock(spec=ServicioProfesor)
        self.inscripciones = Mock(spec=ServicioInscripciones)
        self.estadisticas = Mock(spec=ServicioEstadisticas)
        self.examenes = Mock(spec=ServicioExamenes)
        o = self.app.dependency_overrides
        o[servicio_alumno] = lambda: self.alumnos
        o[servicio_profesor] = lambda: self.profesores
        o[servicio_inscripciones] = lambda: self.inscripciones
        o[obtener_estadisticas] = lambda: self.estadisticas
        o[servicio_examenes] = lambda: self.examenes
        # Sin "with": no corre el lifespan, así que no se abre ninguna base.
        self.cliente = TestClient(self.app)

    def como(self, persona: Persona | None) -> TestClient:
        if persona is None:
            self.app.dependency_overrides.pop(usuario_actual, None)
        else:
            self.app.dependency_overrides[usuario_actual] = lambda: persona
        return self.cliente


@pytest.fixture
def e() -> Entorno:
    return Entorno()


# ---------------------------------------------------------------- sesión y roles

RUTAS_ALUMNO = [("get", "/alumno/datos"), ("get", "/alumno/boleta"),
                ("get", "/alumno/pendientes"), ("get", "/alumno/situacion"),
                ("post", "/alumno/tareas/5/entregas"), ("post", "/alumno/inscripciones"),
                ("get", "/alumno/actividad"), ("get", "/alumno/tareas/5"),
                ("get", "/alumno/entregas"), ("get", "/alumno/asistencias"),
                ("get", "/alumno/materias"), ("get", "/alumno/profesores/3"),
                ("get", "/alumno/examenes"), ("get", "/alumno/examenes/1"),
                ("post", "/alumno/examenes/1/intento"),
                ("post", "/alumno/examenes/1/entrega"),
                ("post", "/alumno/tareas/5/entregas/archivo")]
RUTAS_PROFESOR = [("get", "/profesor/grupos"), ("get", "/profesor/grupos/4/alumnos"),
                  ("post", "/profesor/grupos/4/tareas"),
                  ("put", "/profesor/entregas/9/calificacion"),
                  ("post", "/profesor/calificaciones"), ("get", "/profesor/grupos/4/resumen"),
                  ("put", "/profesor/calificaciones/11/validar"),
                  ("put", "/profesor/calificaciones/11"),
                  ("get", "/profesor/grupos/4/tareas"), ("get", "/profesor/tareas/5/entregas"),
                  ("put", "/profesor/grupos/4/asistencias"),
                  ("get", "/profesor/grupos/4/asistencias?fecha=2026-11-30"),
                  ("post", "/profesor/grupos/4/examenes"),
                  ("get", "/profesor/grupos/4/examenes"),
                  ("get", "/profesor/examenes/1/resultados"),
                  ("put", "/profesor/entregas-examen/70/calificacion"),
                  ("get", "/profesor/entregas/9/archivo")]
RUTAS_ESTADISTICAS = [("get", "/estadisticas/distribucion?periodo=2026-AGO-DIC"),
                      ("get", "/estadisticas/promedio-por-materia?periodo=2026-AGO-DIC"),
                      ("get", "/estadisticas/entregas-por-centro?periodo=2026-AGO-DIC")]
TODAS = RUTAS_ALUMNO + RUTAS_PROFESOR + RUTAS_ESTADISTICAS


@pytest.mark.parametrize(("metodo", "ruta"), TODAS)
def test_sin_sesion_responde_401(e, metodo, ruta):
    # Sin encabezado Authorization: usuario_actual() responde 401 (#11).
    r = e.como(None).request(metodo, ruta, json={})
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS_ALUMNO)
@pytest.mark.parametrize("persona", [PROFESOR, ADMIN])
def test_rutas_de_alumno_rechazan_otros_roles(e, metodo, ruta, persona):
    assert e.como(persona).request(metodo, ruta, json={}).status_code == 403


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS_PROFESOR)
@pytest.mark.parametrize("persona", [ALUMNO, ADMIN])
def test_rutas_de_profesor_rechazan_otros_roles(e, metodo, ruta, persona):
    assert e.como(persona).request(metodo, ruta, json={}).status_code == 403


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS_ESTADISTICAS)
def test_estadisticas_rechazan_al_alumno(e, metodo, ruta):
    assert e.como(ALUMNO).request(metodo, ruta).status_code == 403


def test_el_rol_se_revisa_antes_de_llamar_al_servicio(e):
    e.como(PROFESOR).get("/alumno/boleta")
    e.alumnos.boleta.assert_not_called()


def test_requiere_rol_sin_roles_es_un_error_de_programacion():
    with pytest.raises(ValueError):
        requiere_rol()


# ---------------------------------------------------------------- alumno

def test_mis_datos(e):
    e.alumnos.mis_datos.return_value = MisDatos(alumno_id=7, nombre="Ana", apellidos="Luna")
    r = e.como(ALUMNO).get("/alumno/datos")
    assert r.status_code == 200
    assert r.json() == {"alumno_id": 7, "nombre": "Ana", "apellidos": "Luna"}
    e.alumnos.mis_datos.assert_called_once_with(ALUMNO)


def test_boleta(e):
    e.alumnos.boleta.return_value = [MateriaBoleta(
        inscripcion_id=1, materia_clave="M01", materia="Bases", parcial1=8, parcial2=None,
        parcial3=None, promedio_parciales=None, final=None, parciales_capturados=1)]
    r = e.como(ALUMNO).get("/alumno/boleta")
    assert r.status_code == 200 and r.json()[0]["materia"] == "Bases"
    e.alumnos.boleta.assert_called_once_with(ALUMNO)


def test_boleta_dice_si_el_promedio_esta_incompleto(e):
    # db/17: con un solo parcial (aunque sea 10) no hay promedio y se marca incompleto.
    e.alumnos.boleta.return_value = [
        MateriaBoleta(inscripcion_id=1, materia_clave="M01", materia="Bases", parcial1=10,
                      parcial2=None, parcial3=None, promedio_parciales=None, final=None,
                      parciales_capturados=1),
        MateriaBoleta(inscripcion_id=2, materia_clave="M02", materia="Redes", parcial1=10,
                      parcial2=6, parcial3=5, promedio_parciales=7, final=None,
                      parciales_capturados=3)]
    uno, tres = e.como(ALUMNO).get("/alumno/boleta").json()
    assert uno["promedio_parciales"] is None and uno["parciales_capturados"] == 1
    assert uno["estado_promedio"] == "incompleto"
    assert tres["promedio_parciales"] == 7 and tres["estado_promedio"] == "completo"


def test_pendientes(e):
    e.alumnos.pendientes.return_value = [Pendiente(
        tarea_id=5, titulo="Práctica", materia="Bases", fecha_limite=AHORA,
        margen_tardia_horas=48, cierre_entrega=AHORA, solo_tardia=False)]
    r = e.como(ALUMNO).get("/alumno/pendientes")
    assert r.status_code == 200 and r.json()[0]["tarea_id"] == 5


def test_situacion(e):
    e.alumnos.situacion.return_value = SituacionAcademica(
        materias_aprobadas=10, materias_reprobadas=1, creditos_aprobados=80,
        promedio_general=8.7)
    r = e.como(ALUMNO).get("/alumno/situacion")
    assert r.status_code == 200 and r.json()["promedio_general"] == 8.7


def test_entregar_llama_al_servicio_con_la_tarea_de_la_url(e):
    e.alumnos.entregar.return_value = EntregaRegistrada(
        entrega_id=40, tarea_id=5, entregada_en=AHORA, estado="a_tiempo")
    cuerpo = {"archivo_ruta": "entregas/7/tarea5.pdf", "archivo_tamano_bytes": 1200,
              "archivo_tipo": "application/pdf"}
    r = e.como(ALUMNO).post("/alumno/tareas/5/entregas", json=cuerpo)
    assert r.status_code == 201 and r.json()["estado"] == "a_tiempo"
    persona, tarea_id, datos = e.alumnos.entregar.call_args.args
    assert (persona, tarea_id, datos.archivo_ruta) == (ALUMNO, 5, "entregas/7/tarea5.pdf")


def test_entregar_no_acepta_fecha_del_cliente(e):
    r = e.como(ALUMNO).post("/alumno/tareas/5/entregas",
                            json={"entregada_en": "2020-01-01T00:00:00Z"})
    assert r.status_code == 422
    e.alumnos.entregar.assert_not_called()


@pytest.mark.parametrize("tarea_id", ["0", "-3", "abc", "99999999999999999999"])
def test_id_invalido_en_la_url_responde_422(e, tarea_id):
    r = e.como(ALUMNO).post(f"/alumno/tareas/{tarea_id}/entregas", json={})
    assert r.status_code == 422


def test_una_de_mis_tareas(e):
    e.alumnos.tarea.return_value = TareaDelAlumno(
        tarea_id=5, titulo="Práctica", descripcion="Leer el cap. 3", materia="Bases",
        fecha_limite=AHORA, margen_tardia_horas=48, cierre_entrega=AHORA, entrega_id=None,
        entregada_en=None, estado=None, calificacion=None, retroalimentacion=None)
    r = e.como(ALUMNO).get("/alumno/tareas/5")
    assert r.status_code == 200 and r.json()["descripcion"] == "Leer el cap. 3"
    e.alumnos.tarea.assert_called_once_with(ALUMNO, 5)


def test_mis_entregas(e):
    e.alumnos.mis_entregas.return_value = [EntregaDelAlumno(
        entrega_id=9, tarea_id=5, titulo="Práctica", materia="Bases", entregada_en=AHORA,
        estado="a_tiempo", archivo_ruta=None, archivo_tipo=None, calificacion=9.0,
        retroalimentacion="Bien")]
    r = e.como(ALUMNO).get("/alumno/entregas")
    assert r.status_code == 200 and r.json()[0]["calificacion"] == 9.0
    e.alumnos.mis_entregas.assert_called_once_with(ALUMNO)


def test_mis_asistencias(e):
    e.alumnos.mis_asistencias.return_value = [AsistenciaDelAlumno(
        materia="Bases", fecha=AHORA.date(), estado="retardo", porcentaje_materia=90.0)]
    r = e.como(ALUMNO).get("/alumno/asistencias")
    assert r.status_code == 200 and r.json()[0]["estado"] == "retardo"
    e.alumnos.mis_asistencias.assert_called_once_with(ALUMNO)


def test_mis_materias(e):
    e.alumnos.mis_materias.return_value = [MateriaInscrita(
        inscripcion_id=1, grupo_id=4, grupo="7A", materia_clave="ISC-701", materia="Datos",
        periodo="2026-AGO-DIC",
        profesor=ProfesorDeMateria(profesor_id=3, nombre="Laura", apellidos="Méndez",
                                   correo="profe1@sigaf.test"),
        horario=[])]
    r = e.como(ALUMNO).get("/alumno/materias")
    assert r.status_code == 200 and r.json()[0]["profesor"]["correo"] == "profe1@sigaf.test"
    e.alumnos.mis_materias.assert_called_once_with(ALUMNO)


def test_perfil_de_profesor(e):
    e.alumnos.perfil_de_profesor.return_value = PerfilDeProfesor(
        profesor_id=3, nombre="Laura", apellidos="Méndez", correo="profe1@sigaf.test",
        centro="Centro de Ciencias Básicas",
        materias_en_comun=[MateriaEnComun(materia="Datos", grupo="7A")])
    r = e.como(ALUMNO).get("/alumno/profesores/3")
    assert r.status_code == 200 and r.json()["tiene_foto"] is False
    e.alumnos.perfil_de_profesor.assert_called_once_with(ALUMNO, 3)


def test_perfil_de_profesor_ajeno_es_404(e):
    e.alumnos.perfil_de_profesor.side_effect = NoEncontradoError("No te da clases")
    assert e.como(ALUMNO).get("/alumno/profesores/3").status_code == 404


def test_inscribirme(e):
    e.inscripciones.inscribir.return_value = InscripcionCreada(
        inscripcion_id=99, alumno_id=7, grupo_id=4)
    r = e.como(ALUMNO).post("/alumno/inscripciones", json={"grupo_id": 4})
    assert r.status_code == 201 and r.json()["alumno_id"] == 7
    e.inscripciones.inscribir.assert_called_once_with(ALUMNO, 4)


@pytest.mark.parametrize("mensaje", ["El periodo no está vigente", "La materia ya está aprobada"])
def test_inscribirme_rechazado_por_regla_es_409(e, mensaje):
    # db/16: el procedimiento rechaza y la API responde 409 con el mensaje tal cual.
    e.inscripciones.inscribir.side_effect = ReglaDeNegocioError(mensaje)
    r = e.como(ALUMNO).post("/alumno/inscripciones", json={"grupo_id": 4})
    assert r.status_code == 409
    assert r.json() == {"error": "regla_de_negocio", "mensaje": mensaje}


# db/18: mensajes de choque de horario (tal cual los da la base)
MSG_ALUMNO = ("El horario del grupo choca con el grupo G1 de ISC-701 del alumno "
              "(lunes de 09:00 a 11:00)")


def test_inscribirme_con_choque_de_horario_es_409(e):
    # db/18: el trigger de inscripcion rechaza y la API responde 409 con el mensaje.
    e.inscripciones.inscribir.side_effect = ReglaDeNegocioError(MSG_ALUMNO)
    r = e.como(ALUMNO).post("/alumno/inscripciones", json={"grupo_id": 4})
    assert r.status_code == 409
    assert r.json() == {"error": "regla_de_negocio", "mensaje": MSG_ALUMNO}


def test_inscribirme_no_deja_colar_otro_alumno(e):
    r = e.como(ALUMNO).post("/alumno/inscripciones", json={"grupo_id": 4, "alumno_id": 8})
    assert r.status_code == 422
    e.inscripciones.inscribir.assert_not_called()


def test_mi_actividad(e):
    e.estadisticas.mi_actividad.return_value = [ActividadDelAlumno(
        periodo="2026-AGO-DIC", centro="CCEA", entregas_a_tiempo=8, entregas_tardias=1,
        no_entregadas=1, faltas=2)]
    r = e.como(ALUMNO).get("/alumno/actividad")
    assert r.status_code == 200 and r.json()[0]["centro"] == "CCEA"
    e.estadisticas.mi_actividad.assert_called_once_with(ALUMNO)


def test_error_de_negocio_sale_del_servicio_sin_tocarlo(e):
    # La ruta no traduce errores: lo hace el manejador de Ricardo (#7) -> 404.
    e.alumnos.situacion.side_effect = NoEncontradoError("No se encontró")
    r = e.como(ALUMNO).get("/alumno/situacion")
    assert r.status_code == 404
    assert r.json() == {"error": "no_encontrado", "mensaje": "No se encontró"}


# ---------------------------------------------------------------- profesor

def test_mis_grupos(e):
    e.profesores.grupos.return_value = [GrupoDelProfesor(
        grupo_id=4, clave="A1", materia_clave="M01", materia="Bases", periodo="2026-AGO-DIC",
        cupo=30, inscritos=25)]
    r = e.como(PROFESOR).get("/profesor/grupos")
    assert r.status_code == 200 and r.json()[0]["inscritos"] == 25
    e.profesores.grupos.assert_called_once_with(PROFESOR)


def test_alumnos_de_grupo(e):
    e.profesores.alumnos_de_grupo.return_value = [AlumnoDelGrupo(
        alumno_id=7, nombre="Ana", apellidos="Luna", inscripcion_id=70, parcial1=8.5)]
    r = e.como(PROFESOR).get("/profesor/grupos/4/alumnos")
    assert r.status_code == 200
    assert r.json()[0] == {"alumno_id": 7, "nombre": "Ana", "apellidos": "Luna",
                                "inscripcion_id": 70, "parcial1": 8.5, "parcial2": None,
                                "parcial3": None, "final": None}
    e.profesores.alumnos_de_grupo.assert_called_once_with(PROFESOR, 4)


def test_crear_tarea(e):
    e.profesores.crear_tarea.return_value = Tarea(
        tarea_id=5, grupo_id=4, titulo="Práctica", descripcion=None, fecha_limite=AHORA,
        margen_tardia_horas=48, cierre_entrega=AHORA)
    r = e.como(PROFESOR).post("/profesor/grupos/4/tareas", json={
        "titulo": "Práctica", "fecha_limite": "2026-11-30T23:59:00-06:00"})
    assert r.status_code == 201 and r.json()["tarea_id"] == 5
    persona, grupo_id, datos = e.profesores.crear_tarea.call_args.args
    assert (persona, grupo_id, datos.titulo) == (PROFESOR, 4, "Práctica")


def test_tareas_de_grupo(e):
    e.profesores.tareas_de_grupo.return_value = [TareaDelGrupo(
        tarea_id=5, grupo_id=4, titulo="Práctica", descripcion="Leer el cap. 3",
        fecha_limite=AHORA, margen_tardia_horas=48, cierre_entrega=AHORA, entregas=20,
        sin_calificar=3)]
    r = e.como(PROFESOR).get("/profesor/grupos/4/tareas")
    assert r.status_code == 200 and r.json()[0]["sin_calificar"] == 3
    e.profesores.tareas_de_grupo.assert_called_once_with(PROFESOR, 4)


def test_entregas_de_tarea(e):
    e.profesores.entregas_de_tarea.return_value = [EntregaDeTarea(
        entrega_id=9, alumno_id=7, nombre="Ana", apellidos="Luna", entregada_en=AHORA,
        estado="tardia", archivo_ruta="entregas/7/t5.pdf", archivo_tipo="application/pdf",
        calificacion=None, retroalimentacion=None)]
    r = e.como(PROFESOR).get("/profesor/tareas/5/entregas")
    assert r.status_code == 200
    assert r.json()[0]["entrega_id"] == 9 and r.json()[0]["estado"] == "tardia"
    e.profesores.entregas_de_tarea.assert_called_once_with(PROFESOR, 5)


def test_entregas_de_tarea_ajena_es_404(e):
    e.profesores.entregas_de_tarea.side_effect = NoEncontradoError("La tarea no existe")
    assert e.como(PROFESOR).get("/profesor/tareas/5/entregas").status_code == 404


def test_pasar_lista(e):
    e.profesores.pasar_lista.return_value = ListaRegistrada(
        grupo_id=4, fecha=AHORA.date(), registradas=2)
    r = e.como(PROFESOR).put("/profesor/grupos/4/asistencias", json={
        "fecha": "2026-11-25", "registros": [{"alumno_id": 7, "estado": "presente"},
                                             {"alumno_id": 8, "estado": "falta"}]})
    assert r.status_code == 200 and r.json()["registradas"] == 2
    persona, grupo_id, lista = e.profesores.pasar_lista.call_args.args
    assert (persona, grupo_id, len(lista.registros)) == (PROFESOR, 4, 2)


@pytest.mark.parametrize("cuerpo", [
    {"fecha": "2026-11-25", "registros": []},
    {"fecha": "2026-11-25", "registros": [{"alumno_id": 7, "estado": "dormido"}]},
    {"fecha": "2026-11-25", "registros": [{"alumno_id": 7, "estado": "presente"},
                                          {"alumno_id": 7, "estado": "falta"}]},
    {"registros": [{"alumno_id": 7, "estado": "presente"}]},
    {"fecha": "2999-01-01", "registros": [{"alumno_id": 7, "estado": "presente"}]},
], ids=["vacia", "estado-invalido", "alumno-repetido", "sin-fecha", "fecha-futura"])
def test_lista_invalida_es_422_sin_llamar_al_servicio(e, cuerpo):
    r = e.como(PROFESOR).put("/profesor/grupos/4/asistencias", json=cuerpo)
    assert r.status_code == 422
    e.profesores.pasar_lista.assert_not_called()


def test_asistencia_de_grupo(e):
    e.profesores.asistencia_de_grupo.return_value = [AsistenciaDelGrupo(
        alumno_id=7, nombre="Ana", apellidos="Luna", estado=None)]
    r = e.como(PROFESOR).get("/profesor/grupos/4/asistencias?fecha=2026-11-25")
    assert r.status_code == 200 and r.json()[0]["estado"] is None
    persona, grupo_id, fecha = e.profesores.asistencia_de_grupo.call_args.args
    assert (persona, grupo_id, fecha.isoformat()) == (PROFESOR, 4, "2026-11-25")


def test_asistencia_de_grupo_exige_fecha(e):
    assert e.como(PROFESOR).get("/profesor/grupos/4/asistencias").status_code == 422


def test_crear_tarea_exige_zona_horaria(e):
    r = e.como(PROFESOR).post("/profesor/grupos/4/tareas", json={
        "titulo": "Práctica", "fecha_limite": "2026-11-30T23:59:00"})
    assert r.status_code == 422


def test_calificar_entrega(e):
    e.profesores.calificar_entrega.return_value = EntregaCalificada(
        entrega_id=9, calificacion=9.5, retroalimentacion="Bien")
    r = e.como(PROFESOR).put("/profesor/entregas/9/calificacion",
                             json={"calificacion": "9.5", "retroalimentacion": "Bien"})
    assert r.status_code == 200 and r.json()["calificacion"] == 9.5
    persona, entrega_id, _ = e.profesores.calificar_entrega.call_args.args
    assert (persona, entrega_id) == (PROFESOR, 9)


@pytest.mark.parametrize("valor", ["10.5", "-1"])
def test_calificacion_fuera_de_0_a_10_responde_422(e, valor):
    r = e.como(PROFESOR).put("/profesor/entregas/9/calificacion", json={"calificacion": valor})
    assert r.status_code == 422
    e.profesores.calificar_entrega.assert_not_called()


def test_registrar_calificacion(e):
    e.profesores.registrar_calificacion.return_value = CalificacionRegistrada(
        calificacion_id=1, inscripcion_id=3, tipo="parcial1", valor=8.0, validada=False)
    r = e.como(PROFESOR).post("/profesor/calificaciones", json={
        "inscripcion_id": 3, "tipo": "parcial1", "valor": "8"})
    assert r.status_code == 201 and r.json()["tipo"] == "parcial1"


def test_validar_calificacion_final(e):
    e.profesores.validar_calificacion_final.return_value = CalificacionValidada(
        calificacion_id=11, inscripcion_id=3, tipo="final", valor=8.5, validada=True)
    r = e.como(PROFESOR).put("/profesor/calificaciones/11/validar")
    assert r.status_code == 200
    assert r.json() == {"calificacion_id": 11, "inscripcion_id": 3, "tipo": "final",
                        "valor": 8.5, "validada": True}
    assert e.profesores.validar_calificacion_final.call_args.args == (PROFESOR, 11)


def test_validar_calificacion_ajena_responde_404(e):
    e.profesores.validar_calificacion_final.side_effect = NoEncontradoError("no es de tus grupos")
    r = e.como(PROFESOR).put("/profesor/calificaciones/11/validar")
    assert r.status_code == 404


@pytest.mark.parametrize("calificacion_id", ["0", "-3", "abc"])
def test_validar_con_id_invalido_responde_422(e, calificacion_id):
    r = e.como(PROFESOR).put(f"/profesor/calificaciones/{calificacion_id}/validar")
    assert r.status_code == 422
    e.profesores.validar_calificacion_final.assert_not_called()


def test_corregir_calificacion(e):
    e.profesores.corregir_calificacion.return_value = CalificacionRegistrada(
        calificacion_id=11, inscripcion_id=3, tipo="parcial2", valor=9.0, validada=False)
    r = e.como(PROFESOR).put("/profesor/calificaciones/11", json={"valor": "9"})
    assert r.status_code == 200
    assert r.json() == {"calificacion_id": 11, "inscripcion_id": 3, "tipo": "parcial2",
                        "valor": 9.0, "validada": False}
    profesor, calificacion_id, datos = e.profesores.corregir_calificacion.call_args.args
    assert (profesor, calificacion_id, str(datos.valor)) == (PROFESOR, 11, "9")


def test_corregir_final_validada_responde_409(e):
    e.profesores.corregir_calificacion.side_effect = FinalValidadaError("La final ya está validada")
    r = e.como(PROFESOR).put("/profesor/calificaciones/11", json={"valor": "9"})
    assert r.status_code == 409
    assert r.json()["error"] == "final_validada"
    assert r.json()["mensaje"] == "La final ya está validada"


def test_corregir_calificacion_ajena_responde_404(e):
    e.profesores.corregir_calificacion.side_effect = NoEncontradoError("no es de tus grupos")
    assert e.como(PROFESOR).put("/profesor/calificaciones/11",
                                json={"valor": "9"}).status_code == 404


@pytest.mark.parametrize("cuerpo", [{}, {"valor": "11"}, {"valor": "-1"}, {"valor": "x"},
                                    {"valor": "9", "tipo": "final"}])
def test_corregir_con_cuerpo_invalido_responde_422(e, cuerpo):
    # "tipo" no se acepta: corregir no cambia el tipo (Entrada prohíbe campos de más).
    r = e.como(PROFESOR).put("/profesor/calificaciones/11", json=cuerpo)
    assert r.status_code == 422
    e.profesores.corregir_calificacion.assert_not_called()


def test_registrar_calificacion_tipo_invalido(e):
    r = e.como(PROFESOR).post("/profesor/calificaciones", json={
        "inscripcion_id": 3, "tipo": "parcial9", "valor": "8"})
    assert r.status_code == 422


def test_resumen_de_grupo(e):
    e.estadisticas.resumen_de_grupo.return_value = [ResumenDeGrupo(
        periodo="2026-AGO-DIC", materia_clave="M01", materia="Bases", alumnos=25,
        promedio=7.8, pct_aprobados=88.0, pct_asistencia=91.5)]
    r = e.como(PROFESOR).get("/profesor/grupos/4/resumen")
    assert r.status_code == 200
    e.estadisticas.resumen_de_grupo.assert_called_once_with(PROFESOR, 4)


# ---------------------------------------------------------------- estadísticas

@pytest.mark.parametrize("persona", [PROFESOR, ADMIN])
def test_distribucion(e, persona):
    e.estadisticas.distribucion.return_value = Distribucion(
        periodo="2026-AGO-DIC", tipo="final", total=3,
        rangos=[RangoCalificaciones(desde=8, total=3)])
    r = e.como(persona).get("/estadisticas/distribucion?periodo=2026-AGO-DIC&tipo=final")
    assert r.status_code == 200 and r.json()["total"] == 3
    e.estadisticas.distribucion.assert_called_once_with(persona, "2026-AGO-DIC", "final")


@pytest.mark.parametrize("consulta", ["", "?periodo=agosto", "?periodo=2026-AGO-DIC&tipo=x"])
def test_distribucion_valida_el_periodo_y_el_tipo(e, consulta):
    assert e.como(PROFESOR).get(f"/estadisticas/distribucion{consulta}").status_code == 422


def test_promedio_por_materia(e):
    e.estadisticas.promedio_por_materia.return_value = [PromedioMateria(
        materia_clave="M01", materia="Bases", promedio=6.9, alumnos=120)]
    r = e.como(ADMIN).get("/estadisticas/promedio-por-materia?periodo=2026-AGO-DIC&cuantas=5")
    assert r.status_code == 200
    e.estadisticas.promedio_por_materia.assert_called_once_with(ADMIN, "2026-AGO-DIC", 5)


@pytest.mark.parametrize("cuantas", ["0", "51"])
def test_promedio_por_materia_limita_cuantas(e, cuantas):
    url = f"/estadisticas/promedio-por-materia?periodo=2026-AGO-DIC&cuantas={cuantas}"
    assert e.como(ADMIN).get(url).status_code == 422


def test_entregas_por_centro(e):
    e.estadisticas.entregas_por_centro.return_value = [EntregasCentro(
        centro="CCB", a_tiempo=900, tardias=200, no_entregadas=100)]
    r = e.como(PROFESOR).get("/estadisticas/entregas-por-centro?periodo=2026-AGO-DIC")
    assert r.status_code == 200 and r.json()[0]["centro"] == "CCB"


# ---------------------------------------------------------------- exámenes

EXAMEN = {"titulo": "Parcial", "abre_en": "2026-12-01T08:00:00-06:00",
          "cierra_en": "2026-12-01T09:00:00-06:00",
          "preguntas": [{"enunciado": "2+2", "opciones": [
              {"texto": "4", "es_correcta": True}, {"texto": "5"}]}]}


def detalle_de_examen(**cambios) -> DetalleDeExamen:
    datos = {"examen_id": 1, "tipo": "en_linea", "titulo": "Parcial", "materia": "Datos",
             "abre_en": AHORA, "cierra_en": AHORA, "estado": "abierto", "enviado": False,
             "puntaje": None, "instrucciones": None}
    return DetalleDeExamen(**{**datos, **cambios})


def test_crear_examen(e):
    e.examenes.crear.return_value = ExamenCreado(examen_id=1, grupo_id=4, tipo="en_linea",
                                                 titulo="Parcial", abre_en=AHORA,
                                                 cierra_en=AHORA, preguntas=1)
    r = e.como(PROFESOR).post("/profesor/grupos/4/examenes", json=EXAMEN)
    assert r.status_code == 201 and r.json()["preguntas"] == 1
    persona, grupo_id, datos = e.examenes.crear.call_args.args
    assert (persona, grupo_id, len(datos.preguntas)) == (PROFESOR, 4, 1)


def test_crear_examen_de_archivo(e):
    e.examenes.crear.return_value = ExamenCreado(examen_id=2, grupo_id=4, tipo="archivo",
                                                 titulo="Parcial", abre_en=AHORA,
                                                 cierra_en=AHORA, preguntas=0)
    cuerpo = {**EXAMEN, "tipo": "archivo", "preguntas": [],
              "archivo": {"archivo_ruta": "examenes/u1.pdf", "archivo_tamano_bytes": 2048}}
    r = e.como(PROFESOR).post("/profesor/grupos/4/examenes", json=cuerpo)
    assert r.status_code == 201 and r.json()["tipo"] == "archivo"


def test_crear_examen_sin_correcta_es_422(e):
    malo = {**EXAMEN, "preguntas": [{"enunciado": "x", "opciones": [{"texto": "a"},
                                                                    {"texto": "b"}]}]}
    assert e.como(PROFESOR).post("/profesor/grupos/4/examenes", json=malo).status_code == 422
    e.examenes.crear.assert_not_called()


def test_examenes_de_grupo(e):
    e.examenes.de_grupo.return_value = [ExamenDelGrupo(
        examen_id=1, tipo="en_linea", titulo="P", abre_en=AHORA, cierra_en=AHORA, preguntas=3,
        enviados=1, sin_calificar=0, promedio=8)]
    r = e.como(PROFESOR).get("/profesor/grupos/4/examenes")
    assert r.status_code == 200 and r.json()[0]["enviados"] == 1


def test_resultados_de_examen(e):
    e.examenes.resultados.return_value = [ResultadoDeAlumno(
        alumno_id=7, nombre="Ana", apellidos="Luna", enviado_en=None, puntaje=None)]
    r = e.como(PROFESOR).get("/profesor/examenes/1/resultados")
    assert r.status_code == 200 and r.json()[0]["puntaje"] is None
    e.examenes.resultados.assert_called_once_with(PROFESOR, 1)


def test_mis_examenes(e):
    e.examenes.mis_examenes.return_value = [ExamenDelAlumno(
        examen_id=1, tipo="en_linea", titulo="P", materia="Datos", abre_en=AHORA,
        cierra_en=AHORA, estado="proximo", enviado=False, puntaje=None)]
    r = e.como(ALUMNO).get("/alumno/examenes")
    assert r.status_code == 200 and r.json()[0]["estado"] == "proximo"


def test_ver_examen(e):
    e.examenes.detalle.return_value = detalle_de_examen()
    assert e.como(ALUMNO).get("/alumno/examenes/1").json()["preguntas"] == []
    e.examenes.detalle.assert_called_once_with(ALUMNO, 1)


def test_contestar_examen(e):
    e.examenes.contestar.return_value = detalle_de_examen(enviado=True, puntaje=10)
    r = e.como(ALUMNO).post("/alumno/examenes/1/intento",
                            json={"respuestas": [{"pregunta_id": 100, "opciones": [1000, 1001]}]})
    assert r.status_code == 201 and r.json()["puntaje"] == 10


def test_contestar_examen_dos_veces_es_409(e):
    from app.dominio.excepciones import ReglaDeNegocioError

    e.examenes.contestar.side_effect = ReglaDeNegocioError("Ya contestaste este examen")
    r = e.como(ALUMNO).post("/alumno/examenes/1/intento", json={"respuestas": []})
    assert r.status_code == 409


def test_entregar_examen_de_archivo(e):
    e.examenes.entregar.return_value = EntregaDeExamen(
        entrega_examen_id=70, examen_id=1, entregada_en=AHORA, archivo_ruta="r/u1.pdf",
        archivo_tamano_bytes=10, archivo_tipo=None, calificacion=None, retroalimentacion=None)
    r = e.como(ALUMNO).post("/alumno/examenes/1/entrega",
                            json={"archivo_ruta": "r/u1.pdf", "archivo_tamano_bytes": 10})
    assert r.status_code == 201 and r.json()["entrega_examen_id"] == 70


def test_entregar_examen_sin_archivo_es_422(e):
    assert e.como(ALUMNO).post("/alumno/examenes/1/entrega", json={}).status_code == 422
    e.examenes.entregar.assert_not_called()


def test_calificar_examen_de_archivo(e):
    e.examenes.calificar_entrega.return_value = EntregaDeExamenCalificada(
        entrega_examen_id=70, examen_id=1, calificacion=9, retroalimentacion="Bien")
    r = e.como(PROFESOR).put("/profesor/entregas-examen/70/calificacion",
                             json={"calificacion": 9, "retroalimentacion": "Bien"})
    assert r.status_code == 200 and r.json()["calificacion"] == 9
    persona, entrega_id, datos = e.examenes.calificar_entrega.call_args.args
    assert (persona, entrega_id, datos.calificacion) == (PROFESOR, 70, 9)


def test_calificar_examen_fuera_de_escala_es_422(e):
    r = e.como(PROFESOR).put("/profesor/entregas-examen/70/calificacion",
                             json={"calificacion": 11})
    assert r.status_code == 422


# ---------------------------------------------------------------- OpenAPI (para Kevin)

def test_openapi_documenta_las_47_rutas_con_tag_resumen_y_bearer(e):
    esquema = e.app.openapi()
    operaciones = [(ruta, op) for ruta, metodos in esquema["paths"].items()
                   if ruta not in ("/health", "/auth/login")    # sin token: #11
                   and not ruta.startswith("/admin")                # admin: #7
                   for op in metodos.values()]
    assert len(operaciones) == 47
    for ruta, op in operaciones:
        assert op["tags"] and op["summary"], ruta
        assert op["security"] == [{"HTTPBearer": []}], ruta
        assert {"401", "403"} <= set(op["responses"]), ruta


def test_openapi_login_no_pide_token(e):
    op = e.app.openapi()["paths"]["/auth/login"]["post"]
    assert "security" not in op                     # es la ruta para conseguir el token
    assert {"200", "401", "422"} <= set(op["responses"])


def test_exportar_openapi_escribe_el_json(tmp_path):
    import json

    from scripts.exportar_openapi import exportar

    destino = exportar(tmp_path / "openapi.json")
    esquema = json.loads(destino.read_text(encoding="utf-8"))
    assert esquema["info"]["title"] == "SIGAF API"
    assert "/alumno/boleta" in esquema["paths"]


def test_las_fabricas_arman_cada_servicio_con_la_base():
    from types import SimpleNamespace

    from app.rutas.servicios import (
        servicio_alumno,
        servicio_inscripciones,
        servicio_profesor,
    )

    bd, almacen = object(), object()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(almacen=almacen)))
    for fabrica, clase in [(servicio_alumno, ServicioAlumno),
                           (servicio_profesor, ServicioProfesor)]:
        servicio = fabrica(bd, request)
        assert isinstance(servicio, clase) and servicio._bd is bd
        assert servicio._almacen is almacen                 # archivos de entregas (#29)
    servicio = servicio_inscripciones(bd)
    assert isinstance(servicio, ServicioInscripciones) and servicio._bd is bd


# ------------------------------------------------------- archivos de entregas (#29)

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


def test_entregar_con_archivo_pasa_el_archivo_al_servicio(e):
    e.alumnos.entregar_archivo.return_value = EntregaRegistrada(
        entrega_id=1, tarea_id=5, entregada_en=AHORA, estado="a_tiempo")
    recibido = {}

    def entregar_archivo(persona, tarea_id, archivo):
        recibido.update(persona=persona, tarea_id=tarea_id, contenido=archivo.read())
        return e.alumnos.entregar_archivo.return_value

    e.alumnos.entregar_archivo.side_effect = entregar_archivo
    r = e.como(ALUMNO).post("/alumno/tareas/5/entregas/archivo",
                            files={"archivo": ("../../foto.png", PNG, "image/png")})
    assert r.status_code == 201 and r.json()["entrega_id"] == 1
    assert recibido == {"persona": ALUMNO, "tarea_id": 5, "contenido": PNG}


def test_entregar_con_archivo_sin_el_campo_es_422(e):
    r = e.como(ALUMNO).post("/alumno/tareas/5/entregas/archivo", files={"otro": ("a", b"x")})
    assert r.status_code == 422 and r.json()["campos"][0]["campo"] == "archivo"
    e.alumnos.entregar_archivo.assert_not_called()


@pytest.mark.parametrize(("error", "estado", "codigo"), [
    ("TipoDeArchivoNoPermitidoError", 415, "tipo_de_archivo_no_permitido"),
    ("ArchivoMuyGrandeError", 413, "archivo_muy_grande")])
def test_entregar_con_archivo_errores_del_archivo(e, error, estado, codigo):
    from app.dominio import excepciones

    e.alumnos.entregar_archivo.side_effect = getattr(excepciones, error)("no")
    r = e.como(ALUMNO).post("/alumno/tareas/5/entregas/archivo",
                            files={"archivo": ("a.exe", b"MZ", "image/png")})
    assert r.status_code == estado and r.json()["error"] == codigo


def test_un_cuerpo_enorme_se_rechaza_sin_leerlo(e):
    from app.main import LIMITE_CUERPO_BYTES

    r = e.como(ALUMNO).post("/alumno/tareas/5/entregas/archivo", content=b"x",
                            headers={"Content-Length": str(LIMITE_CUERPO_BYTES + 1),
                                     "Content-Type": "multipart/form-data; boundary=x"})
    assert r.status_code == 413 and r.json()["error"] == "archivo_muy_grande"
    e.alumnos.entregar_archivo.assert_not_called()


def test_profesor_descarga_el_archivo(e, tmp_path):
    from app.datos.archivos import ArchivoParaDescargar

    (tmp_path / "f.png").write_bytes(PNG)
    e.profesores.archivo_de_entrega.return_value = ArchivoParaDescargar(
        tmp_path / "f.png", "image/png", "entrega_9.png")
    r = e.como(PROFESOR).get("/profesor/entregas/9/archivo")
    assert r.status_code == 200 and r.content == PNG
    assert r.headers["content-type"] == "image/png"
    assert r.headers["content-disposition"].startswith("inline")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert e.profesores.archivo_de_entrega.call_args.args == (PROFESOR, 9)


def test_profesor_archivo_ajeno_es_404(e):
    e.profesores.archivo_de_entrega.side_effect = NoEncontradoError("no")
    assert e.como(PROFESOR).get("/profesor/entregas/9/archivo").status_code == 404
