"""Mensajería (#7, db/12): servicio con la base falsa (sin PostgreSQL)."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.dominio.excepciones import NoEncontradoError
from app.dominio.personas import Alumno, Profesor
from app.esquemas.mensajes import MAX_CUERPO, MAX_MENSAJES, MensajeNuevo
from app.repositorios.mensajes import (
    SQL_ABRIR_DIRECTA,
    SQL_ABRIR_GRUPO,
    SQL_ENVIAR,
    SQL_MARCAR_LEIDO,
    SQL_MENSAJES,
)
from app.rutas.servicios import servicio_mensajes
from app.servicios.mensajes import (
    COMPANERO,
    CONVERSACION_AJENA,
    GRUPO_AJENO,
    SIN_GRUPO_EN_COMUN,
    YO,
    ServicioMensajes,
)
from tests.fakes import bd_falsa

ALUMNO = Alumno(10, "a@sigaf.test", alumno_id=7)
PROFE = Profesor(20, "p@sigaf.test", profesor_id=5)
AHORA = datetime.now(UTC)
YO_ALUMNO = {"yo": 10, "alumno": 7, "profesor": None}
YO_PROFE = {"yo": 20, "alumno": None, "profesor": 5}


def servicio(*respuestas):
    bd, cur = bd_falsa(*respuestas)
    return ServicioMensajes(bd), cur


def chat_de_grupo(**cambios) -> dict:
    base = {"grupo_id": 4, "materia": "Datos", "clave": "7A", "conversacion_id": 30,
            "ultimo_mensaje": "hola", "ultimo_enviado_en": AHORA, "no_leidos": 2}
    return {**base, **cambios}


def directa(**cambios) -> dict:
    base = {"conversacion_id": 31, "alumno_id": 7, "profesor_id": 5,
            "nombre_profesor": "Ana Ruiz", "ultimo_mensaje": None,
            "ultimo_enviado_en": None, "no_leidos": 0}
    return {**base, **cambios}


def mensaje(mensaje_id, **cambios) -> dict:
    base = {"mensaje_id": mensaje_id, "cuerpo": f"m{mensaje_id}", "enviado_en": AHORA,
            "es_mio": False, "de_profesor": False, "nombre_profesor": None,
            "alumno_remitente": 8}
    return {**base, **cambios}


# ---- esquemas ------------------------------------------------------------------
@pytest.mark.parametrize("cuerpo", ["", "   ", "x" * (MAX_CUERPO + 1)])
def test_mensaje_invalido(cuerpo):
    with pytest.raises(ValidationError):
        MensajeNuevo(cuerpo=cuerpo)


def test_mensaje_sin_espacios_de_sobra_y_sin_campos_extra():
    assert MensajeNuevo(cuerpo="  hola  ").cuerpo == "hola"
    with pytest.raises(ValidationError):
        MensajeNuevo(cuerpo="hola", remitente_id=1)


def test_la_fabrica_de_la_ruta_arma_el_servicio():
    bd, _ = bd_falsa()
    assert isinstance(servicio_mensajes(bd), ServicioMensajes)


# ---- lista ---------------------------------------------------------------------
def test_conversaciones_del_alumno():
    srv, cur = servicio([chat_de_grupo(), chat_de_grupo(grupo_id=6, conversacion_id=None,
                                                         ultimo_mensaje=None,
                                                         ultimo_enviado_en=None,
                                                         no_leidos=0)],
                        [directa()])
    grupo, sin_abrir, directo = srv.conversaciones(ALUMNO)
    assert (grupo.tipo, grupo.titulo, grupo.no_leidos) == ("grupo", "Datos · 7A", 2)
    assert sin_abrir.conversacion_id is None and sin_abrir.grupo_id == 6
    assert (directo.tipo, directo.titulo, directo.profesor_id) == ("directa", "Ana Ruiz", 5)
    sql = cur.sql_de_negocio()
    assert len(sql) == 2 and sql[0][1] == YO_ALUMNO and sql[1][1] == YO_ALUMNO


def test_conversaciones_del_profe_con_nombre_del_alumno():
    srv, cur = servicio([], [directa(), directa(conversacion_id=32, alumno_id=99)],
                        [{"alumno_id": 7, "nombre": "Luis Soto"}])
    luis, sin_nombre = srv.conversaciones(PROFE)
    assert (luis.titulo, sin_nombre.titulo) == ("Luis Soto", "Alumno")
    assert cur.sql_de_negocio()[2][1] == (5,)


def test_profe_sin_directas_no_busca_nombres():
    srv, cur = servicio([chat_de_grupo()], [])
    assert len(srv.conversaciones(PROFE)) == 1
    assert len(cur.sql_de_negocio()) == 2


# ---- abrir ---------------------------------------------------------------------
def test_abrir_grupo_crea_o_reutiliza_y_regresa_la_conversacion():
    srv, cur = servicio({"?column?": 1}, {"conversacion_id": 30},
                        [chat_de_grupo()], [])
    assert srv.abrir_grupo(ALUMNO, 4).conversacion_id == 30
    sql = cur.sql_de_negocio()
    assert sql[0][1] == {**YO_ALUMNO, "grupo": 4}
    assert sql[1] == (SQL_ABRIR_GRUPO, (4,))
    assert "ON CONFLICT (grupo_id) WHERE tipo = 'grupo' DO NOTHING" in SQL_ABRIR_GRUPO


def test_abrir_grupo_ajeno_no_crea_nada():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match=GRUPO_AJENO):
        srv.abrir_grupo(ALUMNO, 4)
    assert len(cur.sql_de_negocio()) == 1


@pytest.mark.parametrize(("persona", "alumno_id", "profesor_id"), [
    (ALUMNO, 7, 5), (PROFE, 7, 5)])
def test_abrir_directa(persona, alumno_id, profesor_id):
    srv, cur = servicio({"comparten": True}, {"conversacion_id": 31},
                        [], [directa()], [{"alumno_id": 7, "nombre": "Luis Soto"}])
    assert srv.abrir_directa(persona, alumno_id, profesor_id).conversacion_id == 31
    sql = cur.sql_de_negocio()
    assert sql[0][1] == {"alumno": 7, "profesor": 5}
    assert sql[1] == (SQL_ABRIR_DIRECTA, (7, 5))


def test_directa_sin_grupo_en_comun_no_se_crea():
    srv, cur = servicio({"comparten": False})
    with pytest.raises(NoEncontradoError, match=SIN_GRUPO_EN_COMUN):
        srv.abrir_directa(ALUMNO, 7, 5)
    assert len(cur.sql_de_negocio()) == 1


def test_si_ya_no_aparece_en_mi_lista_es_404():
    srv, _ = servicio({"?column?": 1}, {"conversacion_id": 30}, [], [])
    with pytest.raises(NoEncontradoError, match=CONVERSACION_AJENA):
        srv.abrir_grupo(ALUMNO, 4)


# ---- mensajes ------------------------------------------------------------------
def test_mensajes_del_mas_viejo_al_mas_nuevo_con_autor_para_el_alumno():
    filas = [mensaje(3, es_mio=True, alumno_remitente=7),
             mensaje(2, de_profesor=True, nombre_profesor="Ana Ruiz", alumno_remitente=None),
             mensaje(1)]
    srv, cur = servicio({"conversacion_id": 30, "tipo": "grupo"}, filas)
    vistos = srv.mensajes(ALUMNO, 30, despues_de=0)
    assert [m.mensaje_id for m in vistos] == [1, 2, 3]
    assert [m.autor for m in vistos] == [COMPANERO, "Ana Ruiz", YO]
    assert [m.es_mio for m in vistos] == [False, False, True]
    sql = cur.sql_de_negocio()
    assert sql[1] == (SQL_MENSAJES, {**YO_ALUMNO, "conversacion": 30, "despues_de": 0,
                                     "limite": MAX_MENSAJES})


def test_mensajes_para_el_profe_con_nombres_de_sus_alumnos():
    filas = [mensaje(5, alumno_remitente=8), mensaje(4, alumno_remitente=99)]
    srv, _ = servicio({"conversacion_id": 30, "tipo": "grupo"}, filas,
                      [{"alumno_id": 8, "nombre": "Luis Soto"}])
    assert [m.autor for m in srv.mensajes(PROFE, 30, 3)] == ["Alumno", "Luis Soto"]


def test_mensajes_de_conversacion_ajena():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match=CONVERSACION_AJENA):
        srv.mensajes(ALUMNO, 30)
    assert len(cur.sql_de_negocio()) == 1


def test_enviar_guarda_con_mi_usuario_y_me_lo_marca_leido():
    srv, cur = servicio({"conversacion_id": 30, "tipo": "directa"},
                        {"mensaje_id": 9, "cuerpo": "hola", "enviado_en": AHORA})
    nuevo = srv.enviar(PROFE, 30, MensajeNuevo(cuerpo="hola"))
    assert (nuevo.mensaje_id, nuevo.autor, nuevo.es_mio, nuevo.de_profesor) == (
        9, YO, True, True)
    sql = cur.sql_de_negocio()
    assert sql[1] == (SQL_ENVIAR, (30, 20, "hola"))
    assert sql[2] == (SQL_MARCAR_LEIDO, (30, 20))


def test_enviar_a_conversacion_ajena_no_guarda():
    srv, cur = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.enviar(ALUMNO, 30, MensajeNuevo(cuerpo="hola"))
    assert len(cur.sql_de_negocio()) == 1


def test_marcar_leido():
    srv, cur = servicio({"conversacion_id": 30, "tipo": "grupo"})
    srv.marcar_leido(ALUMNO, 30)
    assert cur.sql_de_negocio()[1] == (SQL_MARCAR_LEIDO, (30, 10))


def test_marcar_leido_ajena():
    srv, _ = servicio(None)
    with pytest.raises(NoEncontradoError):
        srv.marcar_leido(ALUMNO, 30)
