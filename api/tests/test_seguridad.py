"""Token de sesión (issue #11): crear_token() y persona_desde_token()."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.dominio.excepciones import FragmentoNoDisponibleError
from app.dominio.personas import Administrador, Alumno, Profesor
from app.main import crear_app
from app.rutas.servicios import servicio_alumno
from app.seguridad import ALGORITMO, comprobador_de_activo, crear_token, persona_desde_token
from app.servicios.alumno import ServicioAlumno
from tests.fakes import bd_falsa, configuracion, mongo_falso

LLAVE = "j" * 32
OTRA_LLAVE = "k" * 32

ALUMNO = Alumno(10, "alumno@sigaf.test", alumno_id=7, centro_academico_id=2)
PROFESOR = Profesor(20, "profe@sigaf.test", profesor_id=3, centro_academico_id=5)
ADMIN = Administrador(1, "admin@sigaf.test")


def claims_validos(**cambios: object) -> dict:
    """Claims de un alumno válido; con cambios=None se quita ese claim."""
    ahora = datetime.now(UTC)
    claims = {"sub": "10", "rol": "alumno", "correo": "alumno@sigaf.test", "centro": 2,
              "alumno_id": 7, "iat": ahora, "exp": ahora + timedelta(minutes=5)}
    claims.update(cambios)
    return {k: v for k, v in claims.items() if v is not None}


def firmar(claims: dict, llave: str = LLAVE, algoritmo: str = ALGORITMO) -> str:
    return jwt.encode(claims, llave, algorithm=algoritmo)


def assert_401(token: str, llave: str = LLAVE) -> None:
    with pytest.raises(HTTPException) as error:
        persona_desde_token(token, llave)
    assert error.value.status_code == 401
    assert error.value.headers == {"WWW-Authenticate": "Bearer"}


# --- Ida y vuelta: lo que se firma es lo que se lee ------------------------

@pytest.mark.parametrize("persona", [ALUMNO, PROFESOR, ADMIN], ids=["alumno", "profesor", "admin"])
def test_ida_y_vuelta_conserva_clase_ids_y_centro(persona):
    leida = persona_desde_token(crear_token(persona, LLAVE, 60), LLAVE)
    assert type(leida) is type(persona)
    assert leida.rol is persona.rol
    assert (leida.usuario_id, leida.correo, leida.centro_academico_id) == (
        persona.usuario_id, persona.correo, persona.centro_academico_id)
    assert getattr(leida, "alumno_id", None) == getattr(persona, "alumno_id", None)
    assert getattr(leida, "profesor_id", None) == getattr(persona, "profesor_id", None)


def test_contenido_del_token():
    ahora = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)   # en el pasado: iat futuro se rechaza
    token = crear_token(ALUMNO, LLAVE, 30, ahora=ahora)
    claims = jwt.decode(token, LLAVE, algorithms=[ALGORITMO], options={"verify_exp": False})
    assert claims["sub"] == "10"                                   # texto, no número
    assert claims["exp"] - claims["iat"] == 30 * 60
    assert jwt.get_unverified_header(token)["alg"] == "HS256"
    assert "profesor_id" not in claims
    assert not any("contrasena" in k or "hash" in k for k in claims)


# --- Tokens que deben rechazarse ------------------------------------------

def test_token_vencido():
    hace_dos_horas = datetime.now(UTC) - timedelta(hours=2)
    assert_401(crear_token(ALUMNO, LLAVE, 60, ahora=hace_dos_horas))


def test_firma_con_otra_llave():
    assert_401(crear_token(ALUMNO, OTRA_LLAVE, 60))


def test_claim_alterado_invalida_la_firma():
    # Un alumno que cambia su alumno_id en el token: la firma ya no cuadra.
    cabecera, _, firma = crear_token(ALUMNO, LLAVE, 60).split(".")
    otro = firmar(claims_validos(alumno_id=8), OTRA_LLAVE).split(".")[1]
    assert_401(f"{cabecera}.{otro}.{firma}")


def test_alg_none_rechazado():
    assert_401(jwt.encode(claims_validos(), None, algorithm="none"))


def test_otro_algoritmo_rechazado():
    # Aunque la firma sea válida con esa llave, solo aceptamos HS256.
    llave_larga = "j" * 64                     # HS512 pide 64 bytes
    assert_401(firmar(claims_validos(), llave_larga, algoritmo="HS512"), llave_larga)


@pytest.mark.parametrize("falta", ["sub", "rol", "correo", "iat", "exp"])
def test_falta_claim_obligatorio(falta):
    assert_401(firmar(claims_validos(**{falta: None})))


@pytest.mark.parametrize(
    "cambio",
    [
        {"rol": "superusuario"},                  # rol que no existe
        {"rol": "profesor"},                      # profesor sin profesor_id
        {"alumno_id": None},                      # alumno sin alumno_id
        {"alumno_id": "7"},                       # id como texto
        {"alumno_id": 0},                         # id no positivo
        {"sub": "abc"},
        {"sub": "-1"},
        {"centro": "dos"},
        {"correo": "sin-arroba"},
        {"correo": 123},
    ],
    ids=lambda c: next(iter(c.items())).__repr__(),
)
def test_claims_invalidos(cambio):
    assert_401(firmar(claims_validos(**cambio)))


@pytest.mark.parametrize("basura", ["", "abc", "a.b.c", "Bearer x.y.z"])
def test_texto_que_no_es_token(basura):
    assert_401(basura)


# --- usuario_actual(): el token de verdad pasa por la app ------------------
# Aquí NO se reemplaza usuario_actual con dependency_overrides: el encabezado
# Authorization recorre HTTPBearer -> usuario_actual -> requiere_rol -> la ruta.

def _app_con_servicio():
    app = crear_app(configuracion(jwt_llave=LLAVE), fabrica_pool=lambda config: None,
                    fabrica_mongo=mongo_falso)
    servicio = Mock(spec=ServicioAlumno)
    servicio.boleta.return_value = []
    app.dependency_overrides[servicio_alumno] = lambda: servicio
    return app, servicio


@pytest.fixture
def app_y_servicio() -> tuple[TestClient, Mock]:
    app, servicio = _app_con_servicio()
    app.dependency_overrides[comprobador_de_activo] = lambda: lambda usuario_id: True
    return TestClient(app), servicio


def con_token(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_token_valido_llega_a_la_ruta_con_la_persona_del_token(app_y_servicio):
    cliente, servicio = app_y_servicio
    r = cliente.get("/alumno/boleta", headers=con_token(crear_token(ALUMNO, LLAVE, 60)))
    assert r.status_code == 200
    (alumno,), _ = servicio.boleta.call_args
    assert isinstance(alumno, Alumno) and alumno.alumno_id == 7 and alumno.centro_academico_id == 2


def test_token_valido_con_rol_equivocado_da_403(app_y_servicio):
    cliente, servicio = app_y_servicio
    r = cliente.get("/alumno/boleta", headers=con_token(crear_token(PROFESOR, LLAVE, 60)))
    assert r.status_code == 403
    servicio.boleta.assert_not_called()


@pytest.mark.parametrize(
    "encabezados",
    [
        {},                                                         # sin encabezado
        {"Authorization": "Bearer"},                                # sin token
        {"Authorization": "Basic YWRtaW46YWRtaW4="},                # otro esquema
        con_token("a.b.c"),                                         # basura
        con_token(crear_token(ALUMNO, OTRA_LLAVE, 60)),             # otra llave
        con_token(crear_token(ALUMNO, LLAVE, 60,
                              ahora=datetime.now(UTC) - timedelta(hours=2))),   # vencido
    ],
    ids=["sin-encabezado", "sin-token", "basic", "basura", "otra-llave", "vencido"],
)
def test_sin_token_valido_da_401_y_no_llega_al_servicio(app_y_servicio, encabezados):
    cliente, servicio = app_y_servicio
    r = cliente.get("/alumno/boleta", headers=encabezados)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    servicio.boleta.assert_not_called()


# --- #97: un usuario desactivado deja de entrar en el acto ------------------
# Aquí la revisión usa la base de app.state.bd (falsa), sin dependency_overrides.

def _cliente_con_bd(bd) -> tuple[TestClient, Mock]:
    app, servicio = _app_con_servicio()
    app.state.bd = bd
    return TestClient(app), servicio


def test_usuario_activo_pasa_y_se_revisa_en_la_base_por_su_id():
    bd, cur = bd_falsa({"activo": True})
    cliente, servicio = _cliente_con_bd(bd)
    r = cliente.get("/alumno/boleta", headers=con_token(crear_token(ALUMNO, LLAVE, 60)))
    assert r.status_code == 200
    assert ("SELECT activo FROM usuario WHERE usuario_id = %s", (10,)) in cur.ejecutadas
    servicio.boleta.assert_called_once()


@pytest.mark.parametrize("fila", [{"activo": False}, None], ids=["desactivado", "no-existe"])
def test_usuario_desactivado_o_borrado_da_401_con_su_token_vigente(fila):
    bd, _ = bd_falsa(fila)
    cliente, servicio = _cliente_con_bd(bd)
    r = cliente.get("/alumno/boleta", headers=con_token(crear_token(ALUMNO, LLAVE, 60)))
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    assert r.json() == cliente.get("/alumno/boleta").json()   # el mismo 401 que sin token
    servicio.boleta.assert_not_called()


def test_la_revision_es_de_solo_lectura():
    bd = Mock()
    bd.transaccion.return_value.__enter__ = Mock(return_value=Mock(fetchone=Mock(
        return_value={"activo": True})))
    bd.transaccion.return_value.__exit__ = Mock(return_value=False)
    cliente, _ = _cliente_con_bd(bd)
    cliente.get("/alumno/boleta", headers=con_token(crear_token(ALUMNO, LLAVE, 60)))
    bd.transaccion.assert_called_once_with(solo_lectura=True)


def test_base_caida_da_503_y_no_deja_pasar():
    bd = Mock()
    bd.transaccion.side_effect = FragmentoNoDisponibleError("A", escritura=False)
    cliente, servicio = _cliente_con_bd(bd)
    r = cliente.get("/alumno/boleta", headers=con_token(crear_token(ALUMNO, LLAVE, 60)))
    assert r.status_code == 503
    assert r.json()["error"] == "fragmento_no_disponible"
    servicio.boleta.assert_not_called()


def test_sin_token_no_se_consulta_la_base():
    bd = Mock()
    cliente, _ = _cliente_con_bd(bd)
    assert cliente.get("/alumno/boleta").status_code == 401
    bd.transaccion.assert_not_called()
