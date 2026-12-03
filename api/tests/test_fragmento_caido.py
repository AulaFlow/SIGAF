"""Un fragmento por máquina (D20, issue #27): qué hace la API si un fragmento no responde.

Escenario de todas las pruebas: esta API corre en la Mac (fragmento local A) y el
fragmento B, que vive en la Fedora, no responde (p. ej. se cayó la VPN). En la Mac
hay una copia de B (standby cluster). Corren sin base de datos.

    - lectura de B con el dato en la copia -> 200 + encabezados "origen: copia"
    - lectura de B sin el dato en la copia -> 503, no 404
    - escritura en B                        -> 503, y la copia ni se toca
"""

from __future__ import annotations

from datetime import UTC, datetime

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg_pool import PoolTimeout

from app.config import Configuracion, ConfiguracionError
from app.datos.disponibilidad import (
    EstadoCopia,
    EstadoPeticion,
    encabezados_de_copia,
)
from app.datos.enrutador import (
    SQL_ESTADO_COPIA,
    BaseDistribuida,
    DirectorioInvalidoError,
    Enrutador,
    armar_fragmentos,
    crear_base_distribuida,
)
from app.datos.errores import traducir_error_bd
from app.dependencias import BD
from app.dominio.excepciones import NoEncontradoError, ServicioNoDisponibleError
from app.main import crear_app
from tests.fakes import ConexionFalsa, ErrorBD, PoolFalso, configuracion, mongo_falso

DIRECTORIO = [
    (1, "A", "pg-a:5432", "pg-a-rep:5433"),
    (2, "B", "pg-b:5434", "pg-b-rep:5435"),
]
REPLICADO = datetime(2026, 12, 3, 3, 0, 0, tzinfo=UTC)
CONTACTO = datetime(2026, 12, 3, 3, 0, 5, tzinfo=UTC)
ALUMNO_EN_COPIA = {"alumno_id": 1_000_000_007, "nombre": "Alumno de B"}
SQL_LEER = "SELECT alumno_id, nombre FROM alumno WHERE alumno_id = %s"
SQL_ESCRIBIR = "INSERT INTO calificacion (inscripcion_id, valor) VALUES (%s, %s)"


class PoolCaido(PoolFalso):
    """Fragmento que no responde: getconn() se rinde como psycopg_pool (PoolTimeout)."""

    def getconn(self) -> ConexionFalsa:
        self.prestadas += 1
        raise PoolTimeout("couldn't get a connection after 3.00 sec")


class Escenario:
    """App de la Mac: A local (pool inicial), B caído y la copia de B."""

    def __init__(self, *, respuestas_copia: tuple = (), copia_caida: bool = False) -> None:
        self.a = PoolFalso(ConexionFalsa(filas=DIRECTORIO))
        self.b = PoolCaido()
        self.copia_b = PoolCaido() if copia_caida else PoolFalso()
        self.copia_b.conexion.cursor_falso.responder(*respuestas_copia)
        config = configuracion(db_host="pg-a", db_puerto=5432, fragmento_local="A",
                               copias=(("B", "haproxy", 5437),), origenes_cors=("http://app",))

        def fabrica(cfg: Configuracion) -> PoolFalso:
            return {("pg-a", 5432): self.a, ("pg-b", 5434): self.b,
                    ("haproxy", 5437): self.copia_b}[(cfg.db_host, cfg.db_puerto)]

        self.app = crear_app(config, fabrica_pool=fabrica, fabrica_mongo=mongo_falso)
        _rutas_de_prueba(self.app)


def _rutas_de_prueba(app: FastAPI) -> None:
    """Rutas mínimas que usan la base como las de verdad (transaccion / en_todos)."""

    @app.get("/_alumno/{centro}/{alumno_id}")
    def leer(centro: int, alumno_id: int, bd: BD) -> dict:
        with bd.transaccion(centro_academico_id=centro) as cur:
            cur.execute(SQL_LEER, (alumno_id,))
            fila = cur.fetchone()
        if fila is None:
            raise NoEncontradoError("El alumno no existe")
        return fila

    @app.post("/_calificacion/{centro}")
    def escribir(centro: int, bd: BD) -> dict:
        with bd.transaccion(centro_academico_id=centro) as cur:
            cur.execute(SQL_ESCRIBIR, (1, 9))
        return {"ok": True}

    @app.post("/_buscar/{alumno_id}")      # POST, como el login: busca en A y en B
    def buscar(alumno_id: int, bd: BD) -> dict:
        def consulta(cur: psycopg.Cursor) -> list[dict]:
            cur.execute(SQL_LEER, (alumno_id,))
            return list(cur.fetchall())
        filas = bd.en_todos(consulta)
        if not filas:
            raise NoEncontradoError("El alumno no existe")
        return filas[0]

    @app.post("/_usuario")                 # tabla replicada: 2PC en A y en B (#62)
    def alta_replicada(bd: BD) -> dict:
        with bd.transaccion_global() as tx:
            for cur in tx.todos():
                cur.execute("INSERT INTO usuario (correo) VALUES (%s)", ("x@sigaf.mx",))
        return {"ok": True}


# --- Las tres que pide D20 -------------------------------------------------------

def test_lectura_de_b_caido_sale_de_la_copia_y_lo_dice():
    e = Escenario(respuestas_copia=((REPLICADO, CONTACTO), ALUMNO_EN_COPIA))
    with TestClient(e.app) as client:
        r = client.get("/_alumno/2/1000000007")
    assert r.status_code == 200
    assert r.json() == ALUMNO_EN_COPIA
    assert r.headers["X-SIGAF-Origen"] == "copia"
    assert r.headers["X-SIGAF-Fragmento-Copia"] == "B"
    assert r.headers["X-SIGAF-Replicado-Hasta"] == REPLICADO.isoformat()
    assert r.headers["X-SIGAF-Ultimo-Contacto"] == CONTACTO.isoformat()
    ejecutadas = e.copia_b.conexion.cursor_falso.sql_de_negocio()
    assert ejecutadas[0][0] == SQL_ESTADO_COPIA and ejecutadas[1] == (SQL_LEER, (1000000007,))
    assert e.copia_b.devueltas == e.copia_b.prestadas == 1


def test_lectura_que_no_esta_en_la_copia_es_503_y_no_404():
    e = Escenario(respuestas_copia=((REPLICADO, CONTACTO), None))
    with TestClient(e.app) as client:
        r = client.get("/_alumno/2/999")
    assert r.status_code == 503
    assert r.json() == {"error": "dato_no_en_copia",
                        "mensaje": "El fragmento B no está disponible y el dato no está "
                                   "en la copia"}
    assert r.headers["X-SIGAF-Origen"] == "copia"     # la app sabe que fue con la copia


def test_escritura_en_b_caido_es_503_y_no_toca_la_copia():
    e = Escenario(respuestas_copia=((REPLICADO, CONTACTO),))
    with TestClient(e.app) as client:
        r = client.post("/_calificacion/2")
    assert r.status_code == 503
    assert r.json() == {"error": "fragmento_no_disponible",
                        "mensaje": "El fragmento B no está disponible; no se puede escribir"}
    assert e.copia_b.prestadas == 0
    assert "X-SIGAF-Origen" not in r.headers


# --- Alrededor --------------------------------------------------------------------

def test_lectura_de_a_no_pasa_por_la_copia():
    e = Escenario()
    with TestClient(e.app) as client:     # después del arranque (que lee el directorio)
        e.a.conexion.cursor_falso.responder({"alumno_id": 5, "nombre": "Alumno de A"})
        r = client.get("/_alumno/1/5")
    assert r.status_code == 200 and "X-SIGAF-Origen" not in r.headers
    assert e.copia_b.prestadas == 0


def test_no_encontrado_en_un_fragmento_que_si_responde_sigue_siendo_404():
    e = Escenario()
    with TestClient(e.app) as client:
        e.a.conexion.cursor_falso.responder(None)
        r = client.get("/_alumno/1/5")
    assert r.status_code == 404 and r.json()["error"] == "no_encontrado"


def test_si_la_copia_tampoco_responde_es_503():
    e = Escenario(copia_caida=True)
    with TestClient(e.app) as client:
        r = client.get("/_alumno/2/1")
    assert r.status_code == 503
    assert r.json()["mensaje"] == ("El fragmento B no está disponible y su copia tampoco "
                                   "responde")


def test_si_la_copia_falla_al_dar_su_estado_es_503_y_regresa_la_conexion():
    e = Escenario()
    e.copia_b.conexion.cursor_falso.execute = _falla   # type: ignore[method-assign]
    with TestClient(e.app) as client:
        r = client.get("/_alumno/2/1")
    assert r.status_code == 503 and r.json()["error"] == "fragmento_no_disponible"
    assert e.copia_b.conexion.rollbacks == 1 and e.copia_b.devueltas == 1


def _falla(sql: str, parametros: tuple = ()) -> None:
    raise ErrorBD(None, "la copia no contesta")


def test_buscar_en_ambos_usa_la_copia_aunque_sea_post():
    e = Escenario(respuestas_copia=((REPLICADO, CONTACTO), [ALUMNO_EN_COPIA]))
    with TestClient(e.app) as client:
        e.a.conexion.cursor_falso.responder([])      # en A no está
        r = client.post("/_buscar/1000000007")
    assert r.status_code == 200 and r.json() == ALUMNO_EN_COPIA
    assert r.headers["X-SIGAF-Origen"] == "copia"


def test_buscar_en_ambos_sin_el_dato_en_la_copia_es_503_y_no_404():
    e = Escenario(respuestas_copia=((REPLICADO, CONTACTO), []))
    with TestClient(e.app) as client:
        e.a.conexion.cursor_falso.responder([])
        r = client.post("/_buscar/123")
    assert r.status_code == 503 and r.json()["error"] == "dato_no_en_copia"


def test_escritura_en_tablas_replicadas_es_todo_o_nada_si_falta_b():
    e = Escenario()
    with TestClient(e.app) as client:
        r = client.post("/_usuario")
    assert r.status_code == 503 and r.json()["error"] == "fragmento_no_disponible"
    assert e.a.conexion.tpc == ["begin", "rollback"]   # A se revierte: nada a medias
    assert e.copia_b.prestadas == 0


def test_cors_deja_leer_los_encabezados_de_la_copia():
    e = Escenario(respuestas_copia=((REPLICADO, CONTACTO), ALUMNO_EN_COPIA))
    with TestClient(e.app) as client:
        r = client.get("/_alumno/2/1000000007", headers={"Origin": "http://app"})
    expuestos = r.headers["Access-Control-Expose-Headers"]
    assert "X-SIGAF-Origen" in expuestos and "X-SIGAF-Replicado-Hasta" in expuestos


def test_la_api_arranca_aunque_b_no_responda():
    e = Escenario()
    with TestClient(e.app) as client:
        assert client.get("/health").json() == {"status": "ok"}
    assert e.b.abierto and e.copia_b.abierto and e.b.cerrado and e.copia_b.cerrado


# --- Enrutador y arranque ---------------------------------------------------------

def test_sin_centro_va_al_fragmento_local():
    a, b = PoolFalso(), PoolFalso()
    enrutador = Enrutador(armar_fragmentos(DIRECTORIO), {"A": a, "B": b}, local="B")
    assert enrutador.pool_para(None) is b and enrutador.pool_para(1) is a


def test_fragmento_local_que_no_existe_es_invalido():
    with pytest.raises(DirectorioInvalidoError):
        Enrutador(armar_fragmentos(DIRECTORIO), {"A": PoolFalso(), "B": PoolFalso()}, local="C")


def test_copia_de_un_fragmento_desconocido_es_invalida():
    inicial = PoolFalso(ConexionFalsa(filas=DIRECTORIO))
    config = configuracion(db_host="pg-a", db_puerto=5432, copias=(("C", "haproxy", 5438),))
    with pytest.raises(DirectorioInvalidoError):
        crear_base_distribuida(config, inicial, lambda c: PoolFalso(), lambda p: p.open())


def test_fuera_de_una_peticion_un_fragmento_caido_se_trata_como_escritura():
    enrutador = Enrutador(armar_fragmentos(DIRECTORIO), {"A": PoolFalso(), "B": PoolCaido()})
    bd = BaseDistribuida(configuracion(), enrutador, {"B": PoolFalso()})
    with pytest.raises(ServicioNoDisponibleError, match="no se puede escribir"):
        with bd.transaccion(centro_academico_id=2):
            pass


# --- Encabezados, errores de conexión y configuración -----------------------------

def test_encabezados_informan_la_copia_mas_atrasada():
    estado = EstadoPeticion(solo_lectura=True)
    estado.leyo_de_copia("A", EstadoCopia(CONTACTO, CONTACTO))
    estado.leyo_de_copia("B", EstadoCopia(None, None))
    assert encabezados_de_copia(estado) == {
        "X-SIGAF-Origen": "copia", "X-SIGAF-Fragmento-Copia": "B",
        "X-SIGAF-Replicado-Hasta": "", "X-SIGAF-Ultimo-Contacto": ""}
    assert encabezados_de_copia(EstadoPeticion(solo_lectura=True)) == {}


@pytest.mark.parametrize("sqlstate", [None, "08006", "57P01"])
def test_conexion_perdida_a_media_consulta_es_servicio_no_disponible(sqlstate):
    class Cortada(psycopg.OperationalError):
        @property
        def sqlstate(self) -> str | None:   # type: ignore[override]
            return sqlstate

    assert isinstance(traducir_error_bd(Cortada("server closed the connection")),
                      ServicioNoDisponibleError)


def test_otro_error_operacional_no_se_disfraza():
    class SinCandado(psycopg.OperationalError):
        @property
        def sqlstate(self) -> str | None:   # type: ignore[override]
            return "55P03"                    # lock_not_available

    assert traducir_error_bd(SinCandado("could not obtain lock")) is None


def test_statement_timeout_vencido_es_503():
    class Cancelada(psycopg.OperationalError):
        @property
        def sqlstate(self) -> str | None:   # type: ignore[override]
            return "57014"                    # query_canceled (statement_timeout)

    traducido = traducir_error_bd(Cancelada("canceling statement due to statement timeout"))
    assert type(traducido) is ServicioNoDisponibleError


ENTORNO = {
    "SIGAF_PASS_API": "contrasena-larga-de-prueba",
    "SIGAF_LLAVE_DATOS": "x" * 32,
    "SIGAF_LLAVE_SEUDONIMO": "y" * 32,
    "SIGAF_JWT_LLAVE": "j" * 32,
}


def test_configuracion_de_d20():
    config = Configuracion.desde_entorno({**ENTORNO, "SIGAF_FRAGMENTO_LOCAL": "b",
                                          "SIGAF_DB_COPIAS": "A=haproxy:5436, C=otra:7000",
                                          "SIGAF_DB_TIMEOUT": "2"})
    assert config.fragmento_local == "B"
    assert config.copias == (("A", "haproxy", 5436), ("C", "otra", 7000))
    assert "connect_timeout=2" in config.dsn


def test_sin_variables_de_d20_queda_como_antes():
    config = Configuracion.desde_entorno(ENTORNO)
    assert config.fragmento_local is None and config.copias == ()
    assert "connect_timeout=3" in config.dsn


@pytest.mark.parametrize("variable, valor", [
    ("SIGAF_DB_COPIAS", "haproxy:5437"),
    ("SIGAF_DB_COPIAS", "B=haproxy"),
    ("SIGAF_DB_COPIAS", "=haproxy:5437"),
    ("SIGAF_DB_COPIAS", "B=:5437"),
    ("SIGAF_DB_COPIAS", "B=haproxy:no"),
    ("SIGAF_DB_COPIAS", "1=haproxy:5437"),
    ("SIGAF_FRAGMENTO_LOCAL", "A;DROP"),
    ("SIGAF_DB_TIMEOUT", "0"),
])
def test_configuracion_de_d20_invalida(variable, valor):
    with pytest.raises(ConfiguracionError):
        Configuracion.desde_entorno({**ENTORNO, variable: valor})


def test_lectura_de_un_fragmento_caido_sin_copia_es_503():
    enrutador = Enrutador(armar_fragmentos(DIRECTORIO), {"A": PoolFalso(), "B": PoolCaido()})
    bd = BaseDistribuida(configuracion(), enrutador)          # esta máquina no tiene copia
    with pytest.raises(ServicioNoDisponibleError, match="su copia tampoco responde"):
        with bd.transaccion(centro_academico_id=2, solo_lectura=True):
            pass
