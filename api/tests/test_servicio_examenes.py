from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.dominio.excepciones import DatoInvalidoError, NoEncontradoError, ReglaDeNegocioError
from app.dominio.personas import Alumno, Profesor
from app.esquemas.entregas import CalificacionDeEntrega
from app.esquemas.examenes import ArchivoNuevo, ExamenNuevo, IntentoNuevo
from app.repositorios.examenes import (
    SQL_CALIFICAR_ENTREGA,
    SQL_CREAR_EXAMEN,
    SQL_CREAR_OPCION,
    SQL_ENTREGAR,
    SQL_ENVIAR,
    SQL_NUEVO_INTENTO,
)
from app.rutas.servicios import servicio_examenes
from app.servicios.examenes import (
    ES_DE_ARCHIVO,
    ES_EN_LINEA,
    NO_ABIERTO,
    YA_CONTESTADO,
    YA_ENTREGADO,
    ServicioExamenes,
)
from tests.fakes import bd_falsa

PROFE = Profesor(20, "p@sigaf.test", profesor_id=5)
ALUMNO = Alumno(10, "a@sigaf.test", alumno_id=7)
AHORA = datetime.now(UTC)
ARCHIVO = {"archivo_ruta": "examenes/u1.pdf", "archivo_tamano_bytes": 2048,
           "archivo_tipo": "application/pdf"}
PREGUNTA = {"enunciado": "Son llaves", "opciones": [
    {"texto": "PK", "es_correcta": True}, {"texto": "FK", "es_correcta": True},
    {"texto": "Vista"}]}


def examen_nuevo(**cambios) -> ExamenNuevo:
    datos = {"titulo": "Parcial", "abre_en": AHORA, "cierra_en": AHORA + timedelta(hours=1),
             "preguntas": [PREGUNTA]}
    return ExamenNuevo(**{**datos, **cambios})


def fila_examen(**cambios) -> dict:
    base = {"examen_id": 1, "tipo": "en_linea", "titulo": "Parcial", "instrucciones": None,
            "materia": "Datos", "abre_en": AHORA, "cierra_en": AHORA + timedelta(hours=1),
            "estado": "abierto", "archivo_ruta": None, "archivo_tamano_bytes": None,
            "archivo_tipo": None, "inscripcion_id": 30, "intento_id": None,
            "enviado": False, "puntaje": None, "entrega_examen_id": None,
            "entregada_en": None, "entrega_archivo_ruta": None,
            "entrega_archivo_tamano_bytes": None, "entrega_archivo_tipo": None,
            "calificacion": None, "retroalimentacion": None}
    return {**base, **cambios}


def fila_archivo(**cambios) -> dict:
    return fila_examen(tipo="archivo", archivo_ruta="examenes/u1.pdf",
                       archivo_tamano_bytes=2048, archivo_tipo="application/pdf", **cambios)


def opcion(opcion_id, texto, correcta, pregunta_id=100):
    return {"pregunta_id": pregunta_id, "enunciado": "Son llaves", "puntos": Decimal(1),
            "opcion_id": opcion_id, "texto": texto, "es_correcta": correcta}


PREGUNTAS = [opcion(1000, "PK", True), opcion(1001, "FK", True), opcion(1002, "Vista", False)]
ENTREGA = {"entrega_examen_id": 70, "examen_id": 1, "entregada_en": AHORA,
           "archivo_ruta": "respuestas/u1.pdf", "archivo_tamano_bytes": 4096,
           "archivo_tipo": "application/pdf", "calificacion": None, "retroalimentacion": None}


def servicio(*respuestas):
    bd, cur = bd_falsa(*respuestas)
    return ServicioExamenes(bd), cur


def test_la_fabrica_de_la_ruta_arma_el_servicio():
    bd, _ = bd_falsa()
    assert isinstance(servicio_examenes(bd), ServicioExamenes)


# ---- esquemas -----------------------------------------------------------------
@pytest.mark.parametrize("cambios", [
    {"cierra_en": AHORA},
    {"abre_en": datetime(2026, 12, 1, 8, 0)},
    {"preguntas": []},
    {"preguntas": [{"enunciado": "x", "opciones": [{"texto": "a"}, {"texto": "b"}]}]},
    {"preguntas": [{"enunciado": "x", "opciones": [{"texto": "a", "es_correcta": True}]}]},
    {"preguntas": [{**PREGUNTA, "puntos": 0}]},
    {"archivo": ARCHIVO},
    {"tipo": "archivo"},
    {"tipo": "archivo", "preguntas": [], "archivo": {"archivo_tipo": "application/pdf"}},
    {"tipo": "archivo", "preguntas": [],
     "archivo": {**ARCHIVO, "archivo_ruta": "../secreto.pdf"}},
    {"tipo": "oral"},
], ids=["ventana", "sin-zona", "en-linea-sin-preguntas", "sin-correcta", "una-opcion",
        "puntos-0", "en-linea-con-archivo", "archivo-con-preguntas", "archivo-sin-archivo",
        "ruta-insegura", "tipo-invalido"])
def test_examen_invalido(cambios):
    with pytest.raises(ValidationError):
        examen_nuevo(**cambios)


def test_examen_con_varias_correctas_es_valido():
    assert len(examen_nuevo().preguntas[0].opciones) == 3


def test_examen_de_archivo_valido():
    examen = examen_nuevo(tipo="archivo", preguntas=[], archivo=ARCHIVO)
    assert examen.archivo.archivo_tamano_bytes == 2048


@pytest.mark.parametrize("respuestas", [
    [{"pregunta_id": 1, "opciones": [2]}, {"pregunta_id": 1, "opciones": [3]}],
    [{"pregunta_id": 1, "opciones": [2, 2]}],
    [{"pregunta_id": 1, "opciones": []}],
], ids=["pregunta-repetida", "opcion-repetida", "sin-opciones"])
def test_intento_invalido(respuestas):
    with pytest.raises(ValidationError):
        IntentoNuevo(respuestas=respuestas)


def test_intento_vacio_es_valido():
    assert IntentoNuevo(respuestas=[]).respuestas == []


def test_entrega_sin_archivo_es_invalida():
    with pytest.raises(ValidationError):
        ArchivoNuevo()


# ---- profesor -----------------------------------------------------------------
def test_crear_examen_en_linea_inserta_todo_con_un_solo_intento():
    srv, cur = servicio({"?column?": 1},
                        {"examen_id": 1, "grupo_id": 4, "tipo": "en_linea", "titulo": "Parcial",
                         "abre_en": AHORA, "cierra_en": AHORA + timedelta(hours=1)},
                        {"pregunta_id": 100})
    creado = srv.crear(PROFE, 4, examen_nuevo())
    assert creado.preguntas == 1
    sqls = [s for s, _ in cur.sql_de_negocio()]
    assert sqls[1] == SQL_CREAR_EXAMEN and "%s, %s, 1)" in SQL_CREAR_EXAMEN
    assert cur.sql_de_negocio()[1][1][6:] == (None, None, None)     # sin archivo
    assert sqls.count(SQL_CREAR_OPCION) == 3
    assert [p[2] for s, p in cur.sql_de_negocio() if s == SQL_CREAR_OPCION] == [
        True, True, False]


def test_crear_examen_de_archivo_guarda_el_archivo_sin_preguntas():
    srv, cur = servicio({"?column?": 1},
                        {"examen_id": 2, "grupo_id": 4, "tipo": "archivo", "titulo": "Parcial",
                         "abre_en": AHORA, "cierra_en": AHORA + timedelta(hours=1)})
    creado = srv.crear(PROFE, 4, examen_nuevo(tipo="archivo", preguntas=[], archivo=ARCHIVO))
    assert (creado.tipo, creado.preguntas) == ("archivo", 0)
    params = cur.sql_de_negocio()[1][1]
    assert params[1] == "archivo" and params[6:] == ("examenes/u1.pdf", 2048, "application/pdf")
    assert len(cur.sql_de_negocio()) == 2


def test_crear_examen_en_grupo_ajeno():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.crear(PROFE, 4, examen_nuevo())
    assert len(cur.sql_de_negocio()) == 1


def test_examenes_de_grupo():
    srv, _ = servicio({"?column?": 1}, [{"examen_id": 1, "tipo": "archivo", "titulo": "P",
                                         "abre_en": AHORA, "cierra_en": AHORA, "preguntas": 0,
                                         "enviados": 2, "sin_calificar": 1,
                                         "promedio": Decimal("7.50")}])
    examen = srv.de_grupo(PROFE, 4)[0]
    assert (examen.promedio, examen.sin_calificar) == (7.5, 1)


def test_examenes_de_grupo_ajeno():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.de_grupo(PROFE, 4)


def test_resultados_usa_al_profesor_del_token():
    srv, cur = servicio({"?column?": 1}, [{
        "alumno_id": 7, "nombre": "Ana", "apellidos": "R", "enviado_en": AHORA,
        "puntaje": None, "entrega_examen_id": 70, "archivo_ruta": "respuestas/u1.pdf",
        "archivo_tipo": "application/pdf", "retroalimentacion": None}])
    resultado = srv.resultados(PROFE, 1)[0]
    assert (resultado.entrega_examen_id, resultado.puntaje) == (70, None)
    assert cur.sql_de_negocio()[1][1] == (5, 1)


def test_resultados_de_examen_ajeno():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.resultados(PROFE, 1)


def test_calificar_entrega_de_examen():
    srv, cur = servicio({"entrega_examen_id": 70, "examen_id": 1,
                         "calificacion": Decimal("9.5"), "retroalimentacion": "Bien"})
    calificada = srv.calificar_entrega(PROFE, 70, CalificacionDeEntrega(
        calificacion=Decimal("9.5"), retroalimentacion="Bien"))
    assert calificada.calificacion == 9.5
    assert cur.sql_de_negocio()[0] == (SQL_CALIFICAR_ENTREGA, (Decimal("9.5"), "Bien", 70, 5))


def test_calificar_entrega_ajena():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.calificar_entrega(PROFE, 70, CalificacionDeEntrega(calificacion=Decimal(9)))


# ---- alumno: lista y detalle --------------------------------------------------
def test_mis_examenes():
    srv, cur = servicio([fila_examen(), fila_archivo(examen_id=2, estado="cerrado")])
    examenes = srv.mis_examenes(ALUMNO)
    assert [(x.tipo, x.estado) for x in examenes] == [("en_linea", "abierto"),
                                                      ("archivo", "cerrado")]
    assert cur.sql_de_negocio()[0][1] == (7,)
    assert "inscripcion_id" not in examenes[0].model_dump()


def test_detalle_abierto_no_revela_las_correctas():
    srv, _ = servicio(fila_examen(), PREGUNTAS)
    detalle = srv.detalle(ALUMNO, 1)
    pregunta = detalle.preguntas[0]
    assert len(pregunta.opciones) == 3 and all(o.es_correcta is None for o in pregunta.opciones)
    assert (pregunta.elegidas, pregunta.acertada) == ([], None)
    assert detalle.archivo is None and detalle.mi_entrega is None


@pytest.mark.parametrize(("elegidas", "acertada"), [
    ([1000, 1001], True), ([1000], False), ([1000, 1001, 1002], False),
], ids=["exactas", "le-falta-una", "marco-de-mas"])
def test_detalle_enviado_muestra_correctas_y_si_acerto(elegidas, acertada):
    srv, _ = servicio(fila_examen(intento_id=50, enviado=True, puntaje=Decimal(10)),
                      PREGUNTAS, [{"pregunta_id": 100, "opcion_id": o} for o in elegidas])
    pregunta = srv.detalle(ALUMNO, 1).preguntas[0]
    assert [o.es_correcta for o in pregunta.opciones] == [True, True, False]
    assert (pregunta.elegidas, pregunta.acertada) == (elegidas, acertada)


def test_detalle_abierto_avisa_si_hay_varias_correctas_sin_decir_cuales():
    una = [opcion(2000, "Vista", True, pregunta_id=200),
           opcion(2001, "Tabla", False, pregunta_id=200)]
    srv, _ = servicio(fila_examen(), PREGUNTAS + una)
    varias, sola = srv.detalle(ALUMNO, 1).preguntas
    assert (varias.varias_correctas, sola.varias_correctas) == (True, False)
    assert all(o.es_correcta is None for o in varias.opciones + sola.opciones)


def test_detalle_enviado_sin_responder_una_pregunta():
    srv, _ = servicio(fila_examen(intento_id=50, enviado=True, puntaje=Decimal(0)),
                      PREGUNTAS, [])
    assert srv.detalle(ALUMNO, 1).preguntas[0].acertada is False


@pytest.mark.parametrize("estado", ["proximo", "cerrado"])
def test_detalle_sin_abrir_o_cerrado_no_trae_preguntas(estado):
    srv, cur = servicio(fila_examen(estado=estado))
    assert srv.detalle(ALUMNO, 1).preguntas == []
    assert len(cur.sql_de_negocio()) == 1


def test_detalle_de_archivo_proximo_no_muestra_el_archivo():
    srv, _ = servicio(fila_archivo(estado="proximo"))
    assert srv.detalle(ALUMNO, 1).archivo is None


def test_detalle_de_archivo_abierto_muestra_el_archivo_y_mi_entrega():
    srv, cur = servicio(fila_archivo(
        enviado=True, puntaje=Decimal(9), entrega_examen_id=70, entregada_en=AHORA,
        entrega_archivo_ruta="respuestas/u1.pdf", entrega_archivo_tamano_bytes=4096,
        entrega_archivo_tipo="application/pdf", calificacion=Decimal(9),
        retroalimentacion="Bien"))
    detalle = srv.detalle(ALUMNO, 1)
    assert detalle.archivo.archivo_ruta == "examenes/u1.pdf"
    assert (detalle.mi_entrega.archivo_ruta, detalle.mi_entrega.calificacion) == (
        "respuestas/u1.pdf", 9)
    assert detalle.preguntas == [] and len(cur.sql_de_negocio()) == 1


def test_detalle_de_examen_ajeno():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.detalle(ALUMNO, 1)


# ---- alumno: contestar en línea -----------------------------------------------
def test_contestar_guarda_cada_casilla_envia_y_regresa_correctas():
    srv, cur = servicio(fila_examen(), {"intento_id": 50}, {"respuesta_id": 1},
                        {"respuesta_id": 2},
                        fila_examen(intento_id=50, enviado=True, puntaje=Decimal(10)),
                        PREGUNTAS, [{"pregunta_id": 100, "opcion_id": 1000},
                                    {"pregunta_id": 100, "opcion_id": 1001}])
    resultado = srv.contestar(ALUMNO, 1, IntentoNuevo(
        respuestas=[{"pregunta_id": 100, "opciones": [1000, 1001]}]))
    assert resultado.puntaje == 10 and resultado.preguntas[0].acertada
    sqls = cur.sql_de_negocio()
    assert sqls[1] == (SQL_NUEVO_INTENTO, (1, 30))
    assert [p for _, p in sqls[2:4]] == [(50, 1000, 100, 1), (50, 1001, 100, 1)]
    assert sqls[4] == (SQL_ENVIAR, (50,))


def test_contestar_examen_ajeno():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.contestar(ALUMNO, 1, IntentoNuevo(respuestas=[]))


@pytest.mark.parametrize(("fila", "mensaje"), [
    (fila_examen(intento_id=50, enviado=True), YA_CONTESTADO),
    (fila_examen(intento_id=50, enviado=True, estado="cerrado"), YA_CONTESTADO),
    (fila_examen(estado="cerrado"), NO_ABIERTO),
    (fila_examen(estado="proximo"), NO_ABIERTO),
    (fila_archivo(), ES_DE_ARCHIVO),
], ids=["enviado", "enviado-y-cerrado", "cerrado", "proximo", "es-de-archivo"])
def test_contestar_rechazado_no_crea_intento(fila, mensaje):
    srv, cur = servicio(fila)
    with pytest.raises(ReglaDeNegocioError) as error:
        srv.contestar(ALUMNO, 1, IntentoNuevo(respuestas=[]))
    assert error.value.mensaje == mensaje
    assert len(cur.sql_de_negocio()) == 1


def test_contestar_con_opcion_de_otra_pregunta_no_envia():
    srv, cur = servicio(fila_examen(), {"intento_id": 50}, None)
    with pytest.raises(DatoInvalidoError, match="opción 999"):
        srv.contestar(ALUMNO, 1, IntentoNuevo(
            respuestas=[{"pregunta_id": 100, "opciones": [999]}]))
    assert SQL_ENVIAR not in [s for s, _ in cur.sql_de_negocio()]


# ---- alumno: entregar de archivo ----------------------------------------------
def test_entregar_examen_de_archivo():
    srv, cur = servicio(fila_archivo(), ENTREGA)
    entrega = srv.entregar(ALUMNO, 1, ArchivoNuevo(
        archivo_ruta="respuestas/u1.pdf", archivo_tamano_bytes=4096,
        archivo_tipo="application/pdf"))
    assert entrega.entrega_examen_id == 70
    assert cur.sql_de_negocio()[1] == (SQL_ENTREGAR, (1, 30, "respuestas/u1.pdf", 4096,
                                                      "application/pdf"))


@pytest.mark.parametrize(("fila", "mensaje"), [
    (fila_archivo(enviado=True, entrega_examen_id=70), YA_ENTREGADO),
    (fila_archivo(estado="cerrado"), NO_ABIERTO),
    (fila_examen(), ES_EN_LINEA),
], ids=["ya-entregado", "cerrado", "es-en-linea"])
def test_entregar_rechazado(fila, mensaje):
    srv, cur = servicio(fila)
    with pytest.raises(ReglaDeNegocioError) as error:
        srv.entregar(ALUMNO, 1, ArchivoNuevo(archivo_ruta="r.pdf", archivo_tamano_bytes=1))
    assert error.value.mensaje == mensaje
    assert len(cur.sql_de_negocio()) == 1


def test_entregar_examen_ajeno():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.entregar(ALUMNO, 1, ArchivoNuevo(archivo_ruta="r.pdf", archivo_tamano_bytes=1))
