"""Rutas de la mensajería (#7): roles, validación y a qué servicio llama cada una."""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.dominio.excepciones import NoEncontradoError
from app.dominio.personas import Administrador, Alumno, Persona, Profesor
from app.esquemas.mensajes import Conversacion, MensajeNuevo, MensajeVisible
from app.main import crear_app
from app.rutas.servicios import servicio_mensajes
from app.seguridad import usuario_actual
from app.servicios.mensajes import ServicioMensajes
from tests.fakes import configuracion, mongo_falso

AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
ALUMNO = Alumno(usuario_id=10, correo="alumno@sigaf.test", alumno_id=7)
PROFESOR = Profesor(usuario_id=20, correo="profe@sigaf.test", profesor_id=3)
ADMIN = Administrador(usuario_id=1, correo="admin@sigaf.test")
CONVERSACION = Conversacion(conversacion_id=30, tipo="grupo", grupo_id=4,
                            titulo="Datos · 7A")
MENSAJE = MensajeVisible(mensaje_id=9, cuerpo="hola", enviado_en=AHORA, es_mio=True,
                         de_profesor=False, autor="Tú")


class Entorno:
    def __init__(self) -> None:
        self.app = crear_app(configuracion(), fabrica_pool=lambda config: None,
                             fabrica_mongo=mongo_falso)
        self.servicio = Mock(spec=ServicioMensajes)
        self.app.dependency_overrides[servicio_mensajes] = lambda: self.servicio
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


RUTAS = [("get", "/mensajes/conversaciones"), ("post", "/mensajes/grupos/4"),
         ("get", "/mensajes/conversaciones/30/mensajes"),
         ("post", "/mensajes/conversaciones/30/mensajes"),
         ("post", "/mensajes/conversaciones/30/leido")]


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS + [
    ("post", "/mensajes/directas/profesores/3"), ("post", "/mensajes/directas/alumnos/7")])
def test_sin_sesion_401(e, metodo, ruta):
    assert getattr(e.como(None), metodo)(ruta).status_code == 401


@pytest.mark.parametrize(("metodo", "ruta"), RUTAS)
def test_el_admin_no_lee_conversaciones(e, metodo, ruta):
    assert getattr(e.como(ADMIN), metodo)(ruta).status_code == 403
    assert not e.servicio.method_calls


def test_directa_con_profesor_solo_alumno(e):
    assert e.como(PROFESOR).post("/mensajes/directas/profesores/3").status_code == 403


def test_directa_con_alumno_solo_profesor(e):
    assert e.como(ALUMNO).post("/mensajes/directas/alumnos/7").status_code == 403


@pytest.mark.parametrize("persona", [ALUMNO, PROFESOR])
def test_conversaciones(e, persona):
    e.servicio.conversaciones.return_value = [CONVERSACION]
    r = e.como(persona).get("/mensajes/conversaciones")
    assert r.status_code == 200 and r.json()[0]["titulo"] == "Datos · 7A"
    e.servicio.conversaciones.assert_called_once_with(persona)


def test_abrir_grupo(e):
    e.servicio.abrir_grupo.return_value = CONVERSACION
    assert e.como(ALUMNO).post("/mensajes/grupos/4").json()["conversacion_id"] == 30
    e.servicio.abrir_grupo.assert_called_once_with(ALUMNO, 4)


def test_abrir_grupo_ajeno_es_404(e):
    e.servicio.abrir_grupo.side_effect = NoEncontradoError("El grupo no existe o no es tuyo")
    assert e.como(ALUMNO).post("/mensajes/grupos/4").status_code == 404


def test_el_alumno_abre_directa_con_su_propio_id(e):
    e.servicio.abrir_directa.return_value = CONVERSACION
    assert e.como(ALUMNO).post("/mensajes/directas/profesores/3").status_code == 200
    e.servicio.abrir_directa.assert_called_once_with(ALUMNO, 7, 3)


def test_el_profe_abre_directa_con_su_propio_id(e):
    e.servicio.abrir_directa.return_value = CONVERSACION
    assert e.como(PROFESOR).post("/mensajes/directas/alumnos/8").status_code == 200
    e.servicio.abrir_directa.assert_called_once_with(PROFESOR, 8, 3)


def test_mensajes_con_y_sin_despues_de(e):
    e.servicio.mensajes.return_value = [MENSAJE]
    c = e.como(ALUMNO)
    assert c.get("/mensajes/conversaciones/30/mensajes").json()[0]["autor"] == "Tú"
    assert c.get("/mensajes/conversaciones/30/mensajes?despues_de=8").status_code == 200
    assert [x.args for x in e.servicio.mensajes.call_args_list] == [
        (ALUMNO, 30, 0), (ALUMNO, 30, 8)]


@pytest.mark.parametrize("despues_de", ["-1", "x"])
def test_despues_de_invalido_es_422(e, despues_de):
    r = e.como(ALUMNO).get(f"/mensajes/conversaciones/30/mensajes?despues_de={despues_de}")
    assert r.status_code == 422
    assert not e.servicio.mensajes.called


def test_enviar(e):
    e.servicio.enviar.return_value = MENSAJE
    r = e.como(PROFESOR).post("/mensajes/conversaciones/30/mensajes", json={"cuerpo": "hola"})
    assert r.status_code == 201 and r.json()["mensaje_id"] == 9
    e.servicio.enviar.assert_called_once_with(PROFESOR, 30, MensajeNuevo(cuerpo="hola"))


@pytest.mark.parametrize("cuerpo", [{}, {"cuerpo": ""}, {"cuerpo": "hola", "remitente_id": 1}])
def test_enviar_invalido_es_422(e, cuerpo):
    r = e.como(ALUMNO).post("/mensajes/conversaciones/30/mensajes", json=cuerpo)
    assert r.status_code == 422
    assert not e.servicio.enviar.called


def test_marcar_leido(e):
    r = e.como(ALUMNO).post("/mensajes/conversaciones/30/leido")
    assert r.status_code == 204 and r.content == b""
    e.servicio.marcar_leido.assert_called_once_with(ALUMNO, 30)


def test_id_invalido_en_la_url_es_422(e):
    assert e.como(ALUMNO).post("/mensajes/grupos/0").status_code == 422
