from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.dominio.excepciones import EntregaFueraDeTiempoError, NoEncontradoError
from app.dominio.personas import Alumno
from app.esquemas.entregas import EntregaNueva
from app.servicios.alumno import ServicioAlumno
from tests.fakes import ErrorBD, bd_falsa

ALUMNO = Alumno(10, "a@sigaf.test", alumno_id=7)
AHORA = datetime.now(UTC)


def servicio(*respuestas):
    bd, cur = bd_falsa(*respuestas)
    return ServicioAlumno(bd), cur


def test_mis_datos_usa_la_sesion_del_alumno():
    srv, cur = servicio({"alumno_id": 7, "nombre": "Ana", "apellidos": "Ruiz"})
    datos = srv.mis_datos(ALUMNO)
    assert datos.nombre == "Ana"
    assert ("SELECT set_config(%s, %s, true)", ("sigaf.alumno_sesion", "7")) in cur.ejecutadas
    assert cur.sql_de_negocio()[0][1] == ()      # fn_mis_datos() no recibe id


def test_mis_datos_sin_registro():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.mis_datos(ALUMNO)


def test_boleta_filtra_por_el_alumno_del_token():
    fila = {"inscripcion_id": 1, "materia_clave": "ISC701", "materia": "Datos",
            "parcial1": Decimal("8.5"), "parcial2": None, "parcial3": None,
            "promedio_parciales": None, "final": None, "parciales_capturados": 1}
    srv, cur = servicio([fila])
    boleta = srv.boleta(ALUMNO)
    assert boleta[0].parcial1 == 8.5 and boleta[0].final is None
    assert boleta[0].estado_promedio == "incompleto"
    assert cur.sql_de_negocio()[0][1] == (7,)


def test_pendientes_con_cierre_y_solo_tardia():
    fila = {"tarea_id": 3, "titulo": "P1", "materia": "Datos",
            "fecha_limite": AHORA - timedelta(hours=1),
            "cierre_entrega": AHORA + timedelta(hours=47),
            "margen_tardia_horas": Decimal("48"), "solo_tardia": True}
    srv, cur = servicio([fila])
    p = srv.pendientes(ALUMNO)[0]
    assert p.solo_tardia and p.margen_tardia_horas == 48.0
    sql, params = cur.sql_de_negocio()[0]
    assert "cierre_entrega > now()" in sql and params == (7,)


def test_situacion():
    srv, _ = servicio({"materias_aprobadas": 5, "materias_reprobadas": 1,
                       "creditos_aprobados": 40, "promedio_general": Decimal("8.7")})
    assert srv.situacion(ALUMNO).promedio_general == 8.7


def test_situacion_inexistente():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.situacion(ALUMNO)


def test_entregar_usa_su_inscripcion_y_no_manda_fecha():
    srv, cur = servicio(
        {"inscripcion_id": 99},
        {"entrega_id": 1, "tarea_id": 3, "entregada_en": AHORA, "estado": "tardia"},
    )
    r = srv.entregar(ALUMNO, 3, EntregaNueva())
    assert r.estado == "tardia"
    (sql1, p1), (sql2, p2) = cur.sql_de_negocio()
    assert p1 == (3, 7)                          # tarea, alumno del token
    assert p2[:2] == (3, 99)                     # tarea, SU inscripción
    assert "entregada_en" not in sql2.split("RETURNING")[0]


def test_entregar_tarea_ajena():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es de tus grupos"):
        srv.entregar(ALUMNO, 3, EntregaNueva())
    assert len(cur.sql_de_negocio()) == 1        # no intentó insertar


def test_entregar_fuera_de_tiempo():
    bd, cur = bd_falsa({"inscripcion_id": 99})
    original = cur.execute

    def execute(sql, parametros=()):
        original(sql, parametros)
        if sql.lstrip().startswith("INSERT INTO entrega"):
            raise ErrorBD("SG001", "Entrega fuera de tiempo para la tarea 3")

    cur.execute = execute
    with pytest.raises(EntregaFueraDeTiempoError, match="tarea 3"):
        ServicioAlumno(bd).entregar(ALUMNO, 3, EntregaNueva())


def test_una_tarea_suya_con_entrega():
    srv, cur = servicio({"tarea_id": 3, "titulo": "P1", "descripcion": "Leer", "materia": "Datos",
                         "fecha_limite": AHORA, "margen_tardia_horas": Decimal("48"),
                         "cierre_entrega": AHORA + timedelta(hours=48), "entrega_id": 9,
                         "entregada_en": AHORA, "estado": "a_tiempo",
                         "calificacion": Decimal("9.5"), "retroalimentacion": "Bien"})
    tarea = srv.tarea(ALUMNO, 3)
    assert tarea.descripcion == "Leer" and tarea.calificacion == 9.5
    assert cur.sql_de_negocio()[0][1] == (7, 3)        # alumno del token, tarea de la URL


def test_una_tarea_ajena_es_no_encontrada():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError, match="no es de tus grupos"):
        srv.tarea(ALUMNO, 3)


def test_mis_entregas_del_alumno_del_token():
    srv, cur = servicio([{"entrega_id": 9, "tarea_id": 3, "titulo": "P1", "materia": "Datos",
                          "entregada_en": AHORA, "estado": "tardia", "archivo_ruta": None,
                          "archivo_tipo": None, "calificacion": None,
                          "retroalimentacion": None}])
    assert srv.mis_entregas(ALUMNO)[0].estado == "tardia"
    assert cur.sql_de_negocio()[0][1] == (7,)


def test_mis_asistencias_del_alumno_del_token():
    srv, cur = servicio([{"materia": "Datos", "fecha": AHORA.date(), "estado": "presente",
                          "porcentaje_materia": Decimal("100.0")}])
    assert srv.mis_asistencias(ALUMNO)[0].porcentaje_materia == 100.0
    assert cur.sql_de_negocio()[0][1] == (7,)


def test_mis_materias_con_profe_y_horario():
    from datetime import time
    fila = {"inscripcion_id": 1, "grupo_id": 4, "grupo": "7A", "materia_clave": "ISC-701",
            "materia": "Datos", "periodo": "2026-AGO-DIC", "profesor_id": 3,
            "profesor_nombre": "Laura", "profesor_apellidos": "Méndez",
            "profesor_correo": "profe1@sigaf.test"}
    sin_horario = {**fila, "inscripcion_id": 2, "grupo_id": 5, "materia": "Python"}
    horarios = [{"grupo_id": 4, "dia_semana": 1, "hora_inicio": time(7), "hora_fin": time(9),
                 "aula": "B-12"}]
    srv, cur = servicio([fila, sin_horario], horarios)
    materias = srv.mis_materias(ALUMNO)
    assert materias[0].profesor.correo == "profe1@sigaf.test"
    assert materias[0].horario[0].aula == "B-12" and materias[1].horario == []
    assert cur.sql_de_negocio()[0][1] == (7,)


def test_perfil_de_un_profe_que_le_da_clase():
    srv, cur = servicio({"profesor_id": 3, "nombre": "Laura", "apellidos": "Méndez",
                         "correo": "profe1@sigaf.test", "centro": "CCB"},
                        [{"materia": "Datos", "grupo": "7A"}])
    perfil = srv.perfil_de_profesor(ALUMNO, 3)
    assert perfil.materias_en_comun[0].materia == "Datos" and perfil.tiene_foto is False
    assert cur.sql_de_negocio()[0][1] == (3, 7)


def test_perfil_de_un_profe_que_no_le_da_clase():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match="no te da clases"):
        srv.perfil_de_profesor(ALUMNO, 3)
    assert len(cur.sql_de_negocio()) == 1


# ------------------------------------------------------- entrega con archivo (#29)

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


def servicio_con_archivos(tmp_path, *respuestas):
    from app.datos.archivos import AlmacenDeArchivos

    bd, cur = bd_falsa(*respuestas)
    return ServicioAlumno(bd, AlmacenDeArchivos(tmp_path)), cur


def archivos_en(tmp_path):
    return [p for p in tmp_path.rglob("*") if p.is_file()]


def test_entregar_archivo_guarda_y_registra_la_ruta(tmp_path):
    import io

    srv, cur = servicio_con_archivos(tmp_path, {"inscripcion_id": 99},
                                     {"entrega_id": 1, "tarea_id": 3, "entregada_en": AHORA,
                                      "estado": "a_tiempo"})
    r = srv.entregar_archivo(ALUMNO, 3, io.BytesIO(PNG))
    assert r.entrega_id == 1
    (guardado,) = archivos_en(tmp_path)
    assert guardado.read_bytes() == PNG
    _, insert = cur.sql_de_negocio()
    ruta, tamano, tipo = insert[1][2:]
    assert ruta == f"3/{guardado.name}" and (tamano, tipo) == (len(PNG), "image/png")
    assert insert[1][:2] == (3, 99)                    # tarea de la URL, inscripción del alumno


def test_entregar_archivo_de_tarea_ajena_no_toca_el_disco(tmp_path):
    import io

    srv, cur = servicio_con_archivos(tmp_path, None)
    with pytest.raises(NoEncontradoError):
        srv.entregar_archivo(ALUMNO, 3, io.BytesIO(PNG))
    assert archivos_en(tmp_path) == [] and len(cur.sql_de_negocio()) == 1


def test_entregar_archivo_de_tipo_invalido_no_inserta(tmp_path):
    import io

    from app.dominio.excepciones import TipoDeArchivoNoPermitidoError

    srv, cur = servicio_con_archivos(tmp_path, {"inscripcion_id": 99})
    with pytest.raises(TipoDeArchivoNoPermitidoError):
        srv.entregar_archivo(ALUMNO, 3, io.BytesIO(b"MZ ejecutable"))
    assert archivos_en(tmp_path) == [] and len(cur.sql_de_negocio()) == 1


def test_entregar_archivo_fuera_de_tiempo_borra_el_archivo(tmp_path):
    import io

    from app.datos.archivos import AlmacenDeArchivos

    bd, cur = bd_falsa({"inscripcion_id": 99})
    original = cur.execute

    def execute(sql, parametros=()):
        original(sql, parametros)
        if sql.lstrip().startswith("INSERT INTO entrega"):
            raise ErrorBD("SG001", "Entrega fuera de tiempo para la tarea 3")

    cur.execute = execute
    with pytest.raises(EntregaFueraDeTiempoError):
        ServicioAlumno(bd, AlmacenDeArchivos(tmp_path)).entregar_archivo(ALUMNO, 3,
                                                                          io.BytesIO(PNG))
    assert archivos_en(tmp_path) == []                 # no quedan archivos huérfanos
