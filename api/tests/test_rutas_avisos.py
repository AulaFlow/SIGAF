"""Rutas de los avisos (#76): cada rol, permitido y prohibido, y validación."""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.dominio.excepciones import NoEncontradoError, ServicioNoDisponibleError
from app.dominio.personas import Administrador, Alumno, Persona, Profesor
from app.esquemas.avisos import MAX_CUERPO, MAX_TITULO, Aviso, AvisoNuevo
from app.main import crear_app
from app.rutas.servicios import servicio_avisos
from app.seguridad import usuario_actual
from app.servicios.avisos import ServicioAvisos
from tests.fakes import configuracion, mongo_falso

AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
ALUMNO = Alumno(usuario_id=10, correo="alumno@sigaf.test", alumno_id=7)
PROFESOR = Profesor(usuario_id=20, correo="profe@sigaf.test", profesor_id=3)
ADMIN = Administrador(usuario_id=1, correo="admin@sigaf.test")
AVISO = Aviso(aviso_id=5, grupo_id=4, origen="Datos · 7A", titulo="Examen",
              cuerpo="El lunes", publicado_en=AHORA, autor="Ana Ruiz")
GENERAL = Aviso(aviso_id=6, grupo_id=None, origen="General", titulo="Vacaciones",
                cuerpo="Del 20 al 3", publicado_en=AHORA, autor="Administración")
CUERPO = {"titulo": "Examen", "cuerpo": "El lunes"}


class Entorno:
    def __init__(self) -> None:
        self.app = crear_app(configuracion(), fabrica_pool=lambda config: None,
                             fabrica_mongo=mongo_falso)
        self.servicio = Mock(spec=ServicioAvisos)
        self.app.dependency_overrides[servicio_avisos] = lambda: self.servicio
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


@pytest.mark.parametrize(("metodo", "ruta"), [
    ("get", "/avisos"), ("post", "/avisos/generales"), ("post", "/avisos/grupos/4")])
def test_sin_sesion_401(e, metodo, ruta):
    assert getattr(e.como(None), metodo)(ruta, **({} if metodo == "get" else
                                                  {"json": CUERPO})).status_code == 401
    assert not e.servicio.method_calls


# ------------------------------------------------------------------ lista

@pytest.mark.parametrize("persona", [ALUMNO, PROFESOR, ADMIN])
def test_los_tres_roles_leen_sus_avisos(e, persona):
    e.servicio.avisos.return_value = [AVISO, GENERAL]
    r = e.como(persona).get("/avisos")
    assert r.status_code == 200
    assert [a["aviso_id"] for a in r.json()] == [5, 6]
    assert r.json()[1]["grupo_id"] is None and r.json()[1]["autor"] == "Administración"
    e.servicio.avisos.assert_called_once_with(persona)


def test_lista_con_la_base_caida_es_503(e):
    e.servicio.avisos.side_effect = ServicioNoDisponibleError("pg-a no contesta")
    r = e.como(ALUMNO).get("/avisos")
    assert r.status_code == 503 and "pg-a" not in r.text


# --------------------------------------------------------- aviso general

def test_el_admin_publica_un_general(e):
    e.servicio.publicar_general.return_value = GENERAL
    r = e.como(ADMIN).post("/avisos/generales", json=CUERPO)
    assert r.status_code == 201 and r.json()["origen"] == "General"
    e.servicio.publicar_general.assert_called_once_with(ADMIN, AvisoNuevo(**CUERPO))


@pytest.mark.parametrize("persona", [ALUMNO, PROFESOR])
def test_solo_el_admin_publica_generales(e, persona):
    assert e.como(persona).post("/avisos/generales", json=CUERPO).status_code == 403
    assert not e.servicio.method_calls


# --------------------------------------------------------- aviso de grupo

def test_el_profe_publica_en_su_grupo(e):
    e.servicio.publicar_en_grupo.return_value = AVISO
    r = e.como(PROFESOR).post("/avisos/grupos/4", json=CUERPO)
    assert r.status_code == 201 and r.json()["grupo_id"] == 4
    e.servicio.publicar_en_grupo.assert_called_once_with(PROFESOR, 4, AvisoNuevo(**CUERPO))


@pytest.mark.parametrize("persona", [ALUMNO, ADMIN])
def test_solo_el_profe_publica_en_un_grupo(e, persona):
    assert e.como(persona).post("/avisos/grupos/4", json=CUERPO).status_code == 403
    assert not e.servicio.method_calls


def test_grupo_ajeno_es_404(e):
    e.servicio.publicar_en_grupo.side_effect = NoEncontradoError(
        "El grupo no existe o no es tuyo")
    r = e.como(PROFESOR).post("/avisos/grupos/9", json=CUERPO)
    assert r.status_code == 404
    assert r.json() == {"error": "no_encontrado", "mensaje": "El grupo no existe o no es tuyo"}


@pytest.mark.parametrize("grupo", ["0", "-1", "x", "9223372036854775808"])
def test_grupo_invalido_es_422(e, grupo):
    assert e.como(PROFESOR).post(f"/avisos/grupos/{grupo}", json=CUERPO).status_code == 422
    assert not e.servicio.method_calls


# ------------------------------------------------------------- validación

@pytest.mark.parametrize(("cuerpo", "campo"), [
    ({"cuerpo": "x"}, "titulo"),
    ({"titulo": "x"}, "cuerpo"),
    ({"titulo": "   ", "cuerpo": "x"}, "titulo"),
    ({"titulo": "x", "cuerpo": ""}, "cuerpo"),
    ({"titulo": "x" * (MAX_TITULO + 1), "cuerpo": "x"}, "titulo"),
    ({"titulo": "x", "cuerpo": "x" * (MAX_CUERPO + 1)}, "cuerpo"),
    ({"titulo": 5, "cuerpo": "x"}, "titulo"),
    ({"titulo": {"$gt": ""}, "cuerpo": "x"}, "titulo"),
    ({**CUERPO, "autor_usuario_id": 1}, "autor_usuario_id"),
    ({**CUERPO, "grupo_id": 4}, "grupo_id"),
    ({**CUERPO, "publicado_en": "2020-01-01T00:00:00Z"}, "publicado_en"),
])
@pytest.mark.parametrize(("persona", "ruta"), [(ADMIN, "/avisos/generales"),
                                               (PROFESOR, "/avisos/grupos/4")])
def test_cuerpo_invalido_es_422_con_el_campo(e, persona, ruta, cuerpo, campo):
    r = e.como(persona).post(ruta, json=cuerpo)
    assert r.status_code == 422
    assert r.json()["error"] == "dato_invalido"
    assert campo in [c["campo"] for c in r.json()["campos"]]
    # Nunca se regresa lo que mandó el cliente: solo dónde falló y por qué.
    assert all(set(c) == {"campo", "motivo"} for c in r.json()["campos"])
    assert not e.servicio.method_calls


def test_limites_exactos_si_pasan(e):
    e.servicio.publicar_general.return_value = GENERAL
    datos = {"titulo": "x" * MAX_TITULO, "cuerpo": "y" * MAX_CUERPO}
    assert e.como(ADMIN).post("/avisos/generales", json=datos).status_code == 201


def test_las_rutas_salen_en_el_contrato(e):
    rutas = e.cliente.get("/openapi.json").json()["paths"]
    assert set(rutas["/avisos"]) == {"get"}
    assert set(rutas["/avisos/generales"]) == {"post"}
    assert set(rutas["/avisos/grupos/{grupo_id}"]) == {"post"}
