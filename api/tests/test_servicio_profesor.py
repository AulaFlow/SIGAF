from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.dominio.excepciones import FinalValidadaError, NoEncontradoError
from app.dominio.personas import Profesor
from app.esquemas.asistencias import ListaDeAsistencia, hoy_escolar
from app.esquemas.calificaciones import CalificacionCorregida, CalificacionNueva
from app.esquemas.entregas import CalificacionDeEntrega
from app.esquemas.tareas import TareaNueva
from app.repositorios.profesor import (
    SQL_CALIFICACION_DEL_PROFESOR,
    SQL_CORREGIR_CALIFICACION,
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


def _fila(tipo="parcial2", valor="7.50", validada=False):
    return {"calificacion_id": 11, "inscripcion_id": 3, "tipo": tipo,
            "valor": Decimal(valor), "validada": validada}


@pytest.mark.parametrize(("tipo", "validada"), [("parcial2", False), ("parcial1", True),
                                                 ("final", False)])
def test_corregir_parcial_o_final_sin_validar(tipo, validada):
    # Un parcial se corrige aunque esté "validado": la regla solo protege a la final.
    srv, cur = servicio({"calificacion_id": 11, "tipo": tipo, "validada": validada},
                        _fila(tipo, "9.00", validada))
    r = srv.corregir_calificacion(PROFE, 11, CalificacionCorregida(valor="9"))
    assert (r.calificacion_id, r.tipo, r.valor) == (11, tipo, 9.0)
    (sql1, p1), (sql2, p2) = cur.sql_de_negocio()
    assert (sql1, p1) == (SQL_CALIFICACION_DEL_PROFESOR, (11, 5))   # profesor DEL TOKEN
    assert (sql2, p2) == (SQL_CORREGIR_CALIFICACION, (Decimal("9"), 11))


def test_corregir_final_validada_es_409_y_no_escribe():
    srv, cur = servicio({"calificacion_id": 11, "tipo": "final", "validada": True})
    with pytest.raises(FinalValidadaError, match="La final ya está validada"):
        srv.corregir_calificacion(PROFE, 11, CalificacionCorregida(valor="9"))
    assert len(cur.sql_de_negocio()) == 1           # solo la lectura: no hubo UPDATE


def test_corregir_ajena_o_inactiva_es_404_y_no_escribe():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es de tus grupos"):
        srv.corregir_calificacion(PROFE, 11, CalificacionCorregida(valor="9"))
    assert len(cur.sql_de_negocio()) == 1


def test_corregir_si_la_base_no_actualiza_tambien_es_409():
    # Defensa extra: el UPDATE repite la regla en su WHERE; si no toca la fila, 409.
    srv, _ = servicio({"calificacion_id": 11, "tipo": "final", "validada": False}, None)
    with pytest.raises(FinalValidadaError):
        srv.corregir_calificacion(PROFE, 11, CalificacionCorregida(valor="9"))


@pytest.mark.parametrize("valor", ["10.5", "-1", "abc"])
def test_corregir_valor_fuera_de_escala_no_se_acepta(valor):
    with pytest.raises(ValueError):
        CalificacionCorregida(valor=valor)


def test_sql_de_corregir_bloquea_y_exige_activa_del_profesor():
    leer = " ".join(SQL_CALIFICACION_DEL_PROFESOR.split())
    for condicion in ("c.calificacion_id = %s", "i.estado = 'activa'", "g.profesor_id = %s",
                      "FOR UPDATE OF c"):
        assert condicion in leer
    corregir = " ".join(SQL_CORREGIR_CALIFICACION.split())
    assert corregir.startswith("UPDATE calificacion SET valor = %s")
    assert "NOT (tipo = 'final' AND validada)" in corregir
    assert leer.count("%s") == 2 and corregir.count("%s") == 2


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


# ---------------------------------------------------- archivo de una entrega (#29)

def servicio_con_archivos(tmp_path, *respuestas):
    from app.datos.archivos import AlmacenDeArchivos

    bd, cur = bd_falsa(*respuestas)
    return ServicioProfesor(bd, AlmacenDeArchivos(tmp_path)), cur


def test_archivo_de_entrega_propia(tmp_path):
    (tmp_path / "3").mkdir()
    (tmp_path / "3" / "abc.pdf").write_bytes(b"%PDF-1.7")
    srv, cur = servicio_con_archivos(tmp_path, {"archivo_ruta": "3/abc.pdf",
                                                "archivo_tipo": "application/pdf"})
    archivo = srv.archivo_de_entrega(PROFE, 9)
    assert archivo.ruta == (tmp_path / "3" / "abc.pdf").resolve()
    assert (archivo.tipo, archivo.nombre) == ("application/pdf", "entrega_9.pdf")
    assert cur.sql_de_negocio()[0][1] == (9, 5)        # entrega de la URL, profe del token


@pytest.mark.parametrize("fila", [
    None,                                                          # no existe o es de otro
    {"archivo_ruta": None, "archivo_tipo": None},                  # entrega sin archivo
    {"archivo_ruta": "entregas/7/foto.jpg", "archivo_tipo": "image/jpeg"},   # de antes del #29
])
def test_archivo_de_entrega_sin_archivo_es_404(tmp_path, fila):
    srv, _ = servicio_con_archivos(tmp_path, fila)
    with pytest.raises(NoEncontradoError):
        srv.archivo_de_entrega(PROFE, 9)
