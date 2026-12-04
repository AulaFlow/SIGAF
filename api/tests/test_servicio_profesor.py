from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.dominio.excepciones import NoEncontradoError
from app.dominio.personas import Profesor
from app.esquemas.asistencias import ListaDeAsistencia, hoy_escolar
from app.esquemas.calificaciones import CalificacionNueva
from app.esquemas.entregas import CalificacionDeEntrega
from app.esquemas.tareas import TareaNueva
from app.repositorios.profesor import (
    SQL_CREAR_TAREA,
    SQL_CREAR_TAREA_CON_MARGEN,
    SQL_VALIDAR_CALIFICACION_FINAL,
)
from app.servicios.profesor import ServicioProfesor
from tests.fakes import bd_falsa

PROFE = Profesor(20, "p@sigaf.test", profesor_id=5)
LIMITE = datetime.now(UTC) + timedelta(days=3)
FILA_TAREA = {"tarea_id": 1, "grupo_id": 4, "titulo": "P1", "descripcion": None,
              "fecha_limite": LIMITE, "margen_tardia_horas": Decimal("48"),
              "cierre_entrega": LIMITE + timedelta(hours=48)}


def servicio(*respuestas):
    bd, cur = bd_falsa(*respuestas)
    return ServicioProfesor(bd), cur


def test_grupos_del_profesor_del_token():
    srv, cur = servicio([{"grupo_id": 4, "clave": "7A", "materia_clave": "ISC701",
                          "materia": "Datos", "periodo": "2026-AGO-DIC", "cupo": 40,
                          "inscritos": 32}])
    assert srv.grupos(PROFE)[0].inscritos == 32
    assert cur.sql_de_negocio()[0][1] == (5,)


def test_alumnos_de_grupo_propio():
    srv, cur = servicio({"?column?": 1}, [
        {"alumno_id": 7, "nombre": "Ana", "apellidos": "Ruiz", "inscripcion_id": 70,
         "parcial1": Decimal("8.50"), "parcial2": None, "parcial3": None, "final": None}])
    alumnos = srv.alumnos_de_grupo(PROFE, 4)
    assert alumnos[0].nombre == "Ana"
    assert (alumnos[0].inscripcion_id, alumnos[0].parcial1, alumnos[0].final) == (70, 8.5, None)
    assert cur.sql_de_negocio()[1][1] == (5, 4)  # fn_alumnos_de_profesor(profesor del token)


def test_alumnos_de_grupo_ajeno():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es tuyo"):
        srv.alumnos_de_grupo(PROFE, 4)
    assert len(cur.sql_de_negocio()) == 1


def test_crear_tarea_sin_margen_usa_default_de_la_base():
    srv, cur = servicio({"?column?": 1}, FILA_TAREA)
    tarea = srv.crear_tarea(PROFE, 4, TareaNueva(titulo="P1", fecha_limite=LIMITE))
    assert tarea.margen_tardia_horas == 48.0
    sql, params = cur.sql_de_negocio()[1]
    assert sql == SQL_CREAR_TAREA and len(params) == 4


def test_crear_tarea_con_margen():
    srv, cur = servicio({"?column?": 1}, {**FILA_TAREA, "margen_tardia_horas": Decimal("0")})
    srv.crear_tarea(PROFE, 4, TareaNueva(titulo="P1", fecha_limite=LIMITE, margen_tardia_horas=0))
    sql, params = cur.sql_de_negocio()[1]
    assert sql == SQL_CREAR_TAREA_CON_MARGEN and params[-1] == 0


def test_crear_tarea_en_grupo_ajeno():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.crear_tarea(PROFE, 4, TareaNueva(titulo="P1", fecha_limite=LIMITE))
    assert len(cur.sql_de_negocio()) == 1
    assert cur.ejecutadas  # hubo rollback, no commit (lo cubre test_postgres)


def test_calificar_entrega_propia():
    srv, cur = servicio(
        {"entrega_id": 9, "calificacion": Decimal("9.5"), "retroalimentacion": "Bien"}
    )
    r = srv.calificar_entrega(PROFE, 9, CalificacionDeEntrega(calificacion="9.5",
                                                               retroalimentacion="Bien"))
    assert r.calificacion == 9.5
    assert cur.sql_de_negocio()[0][1] == (Decimal("9.5"), "Bien", 9, 5)


def test_calificar_entrega_ajena():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.calificar_entrega(PROFE, 9, CalificacionDeEntrega(calificacion="9"))


def test_registrar_calificacion_propia():
    srv, cur = servicio({"calificacion_id": 1, "inscripcion_id": 3, "tipo": "parcial1",
                         "valor": Decimal("8"), "validada": False})
    r = srv.registrar_calificacion(PROFE, CalificacionNueva(inscripcion_id=3, tipo="parcial1",
                                                            valor="8"))
    assert r.valor == 8.0 and r.validada is False
    assert cur.sql_de_negocio()[0][1] == ("parcial1", Decimal("8"), 3, 5)


def test_registrar_calificacion_ajena():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es de tus grupos"):
        srv.registrar_calificacion(PROFE, CalificacionNueva(inscripcion_id=3, tipo="final",
                                                            valor="8"))


def test_validar_final_propia():
    srv, cur = servicio({"calificacion_id": 11, "inscripcion_id": 3, "tipo": "final",
                         "valor": Decimal("8.50"), "validada": True})
    r = srv.validar_calificacion_final(PROFE, 11)
    assert (r.calificacion_id, r.tipo, r.valor, r.validada) == (11, "final", 8.5, True)
    sql, params = cur.sql_de_negocio()[0]
    assert sql == SQL_VALIDAR_CALIFICACION_FINAL
    assert params == (11, 5)          # la calificación de la ruta y el profesor DEL TOKEN


def test_validar_final_ajena_parcial_o_inactiva_es_404():
    # La base no devuelve fila en los tres casos: no es suya, no es final o la inscripción
    # no está activa. El servicio no distingue cuál fue (no revela datos de otros grupos).
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es de tus grupos"):
        srv.validar_calificacion_final(PROFE, 11)
    assert len(cur.sql_de_negocio()) == 1


def test_sql_de_validar_exige_final_activa_y_del_profesor():
    sql = " ".join(SQL_VALIDAR_CALIFICACION_FINAL.split())
    assert sql.startswith("UPDATE calificacion c SET validada = true")
    for condicion in ("c.calificacion_id = %s", "c.tipo = 'final'", "i.estado = 'activa'",
                      "g.profesor_id = %s", "i.inscripcion_id = c.inscripcion_id"):
        assert condicion in sql
    assert sql.count("%s") == 2       # todo lo demás es fijo: nada se arma con texto del cliente


FILA_TAREA_GRUPO = {**FILA_TAREA, "entregas": 2, "sin_calificar": 1}
FILA_ENTREGA = {"entrega_id": 9, "alumno_id": 7, "nombre": "Ana", "apellidos": "Ruiz",
                "entregada_en": LIMITE, "estado": "a_tiempo", "archivo_ruta": None,
                "archivo_tipo": None, "calificacion": None, "retroalimentacion": None}


def test_tareas_de_grupo_propio():
    srv, cur = servicio({"?column?": 1}, [FILA_TAREA_GRUPO])
    tareas = srv.tareas_de_grupo(PROFE, 4)
    assert tareas[0].entregas == 2 and tareas[0].sin_calificar == 1
    assert cur.sql_de_negocio()[0][1] == (4, 5)        # grupo_es_suyo(grupo, profesor)
    assert cur.sql_de_negocio()[1][1] == (4,)


def test_tareas_de_grupo_ajeno():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es tuyo"):
        srv.tareas_de_grupo(PROFE, 4)
    assert len(cur.sql_de_negocio()) == 1              # no consultó las tareas


def test_entregas_de_tarea_propia():
    srv, cur = servicio({"?column?": 1}, [FILA_ENTREGA])
    entregas = srv.entregas_de_tarea(PROFE, 3)
    assert entregas[0].nombre == "Ana"
    assert cur.sql_de_negocio()[0][1] == (3, 5)        # tarea_es_suya(tarea, profesor)
    assert cur.sql_de_negocio()[1][1] == (5, 3)        # fn_alumnos_de_profesor(profesor)


def test_entregas_de_tarea_ajena():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es de tus grupos"):
        srv.entregas_de_tarea(PROFE, 3)
    assert len(cur.sql_de_negocio()) == 1


HOY = hoy_escolar()
LISTA = ListaDeAsistencia(fecha=HOY, registros=[
    {"alumno_id": 7, "estado": "presente"}, {"alumno_id": 8, "estado": "retardo"}])


def test_pasar_lista_en_grupo_propio():
    srv, cur = servicio({"?column?": 1}, {"asistencia_id": 1}, {"asistencia_id": 2})
    r = srv.pasar_lista(PROFE, 4, LISTA)
    assert r.registradas == 2
    assert cur.sql_de_negocio()[1][1] == (HOY, "presente", 4, 7)


def test_pasar_lista_en_grupo_ajeno():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es tuyo"):
        srv.pasar_lista(PROFE, 4, LISTA)
    assert len(cur.sql_de_negocio()) == 1


def test_pasar_lista_con_alumno_no_inscrito_no_guarda_nada():
    # El segundo alumno no está inscrito: excepción dentro de la transacción -> rollback.
    srv, _ = servicio({"?column?": 1}, {"asistencia_id": 1}, None)
    with pytest.raises(NoEncontradoError, match="alumno 8"):
        srv.pasar_lista(PROFE, 4, LISTA)


def test_asistencia_de_grupo_propio():
    srv, cur = servicio({"?column?": 1}, [{"alumno_id": 7, "nombre": "Ana",
                                           "apellidos": "Ruiz", "estado": "falta"}])
    filas = srv.asistencia_de_grupo(PROFE, 4, LIMITE.date())
    assert filas[0].estado == "falta"
    assert cur.sql_de_negocio()[1][1] == (5, LIMITE.date(), 4)


def test_asistencia_de_grupo_ajeno():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.asistencia_de_grupo(PROFE, 4, LIMITE.date())
