"""2PC con dos APIs y cortes de la VPN (D20, issue #27).

- La decisión vive en sigaf.decision_2pc de A (db/14): la fila existe si y solo
  si A confirmó. recuperar_2pc() decide con ella, no con "A ya no la tiene".
- El gid lleva SIGAF_API_ID: cada API solo recupera las suyas.
- Un corte a media transacción (incluso en el PREPARE) da 503, nunca 500 ni se cuelga.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg_pool import PoolTimeout

from app.config import Configuracion, ConfiguracionError
from app.datos.enrutador import (
    PREFIJO_2PC,
    SQL_DECISIONES,
    SQL_LIMPIAR_DECISIONES,
    SQL_REGISTRAR_DECISION,
    BaseDistribuida,
    Enrutador,
    armar_fragmentos,
    recuperar_cada,
)
from app.datos.postgres import SQL_SIN_LIMITE_AL_CONFIRMAR, BaseDeDatos
from app.dominio.excepciones import FragmentoNoDisponibleError
from app.dominio.personas import Administrador
from tests.fakes import ErrorBD, PoolFalso, configuracion

ADMIN = Administrador(usuario_id=1, correo="admin@sigaf.test")
DIRECTORIO = [(c, "A" if c % 2 else "B", "pg-a:5432" if c % 2 else "pg-b:5434",
               "pg-a:5433" if c % 2 else "pg-b:5435") for c in range(1, 7)]
HACE_RATO = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
AHORA = HACE_RATO + timedelta(minutes=5)


class Caida(psycopg.OperationalError):
    """Se cortó la conexión (VPN abajo): sin SQLSTATE, como lo ve libpq."""


def _distribuida(api_id: str = "mac") -> tuple[BaseDistribuida, PoolFalso, PoolFalso]:
    pool_a, pool_b = PoolFalso(), PoolFalso()
    enrutador = Enrutador(armar_fragmentos(DIRECTORIO), {"A": pool_a, "B": pool_b})
    return BaseDistribuida(configuracion(api_id=api_id), enrutador), pool_a, pool_b


def _xid(gid: str, prepared: datetime = HACE_RATO):
    return SimpleNamespace(gtrid=gid, prepared=prepared, database="postgres")


def _ejecutadas(pool: PoolFalso) -> list[str]:
    return [sql for sql, _ in pool.conexion.cursor_falso.ejecutadas]


# ------------------------------------------------------------ transaccion_global

def test_el_gid_lleva_el_id_de_la_api():
    bd, pool_a, _ = _distribuida("fedora")
    with bd.transaccion_global(ADMIN):
        pass
    assert pool_a.conexion.gid.startswith(PREFIJO_2PC + "fedora-")
    assert bd.prefijo_2pc() == "sigaf2pc-fedora-"


def test_la_decision_se_registra_en_a_antes_de_preparar_y_sin_limite_de_tiempo():
    bd, pool_a, pool_b = _distribuida()
    with bd.transaccion_global(ADMIN):
        pass
    sql_a = _ejecutadas(pool_a)
    assert sql_a.index(SQL_REGISTRAR_DECISION) < sql_a.index(SQL_SIN_LIMITE_AL_CONFIRMAR)
    assert SQL_REGISTRAR_DECISION not in _ejecutadas(pool_b)
    assert SQL_SIN_LIMITE_AL_CONFIRMAR in _ejecutadas(pool_b)


def test_corte_en_el_prepare_de_b_es_503_de_b_y_revierte():
    bd, pool_a, pool_b = _distribuida()
    pool_b.conexion.falla_en["prepare"] = Caida("server closed the connection")
    with pytest.raises(FragmentoNoDisponibleError, match="fragmento B no está disponible"):
        with bd.transaccion_global(ADMIN):
            pass
    assert pool_a.conexion.tpc == ["begin", "prepare", "rollback"]


def test_corte_al_empezar_en_b_es_503_de_b():
    bd, pool_a, pool_b = _distribuida()
    pool_b.conexion.falla_en["begin"] = Caida("server closed the connection")
    with pytest.raises(FragmentoNoDisponibleError, match="fragmento B"):
        with bd.transaccion_global(ADMIN):
            pytest.fail("no debe entrar al cuerpo")
    assert pool_a.conexion.tpc == ["begin", "rollback"]


def test_corte_en_el_cuerpo_es_503_generico():
    bd, _, _ = _distribuida()
    with pytest.raises(Exception) as info:
        with bd.transaccion_global(ADMIN):
            raise Caida("se cortó")
    assert type(info.value).__name__ == "ServicioNoDisponibleError"


def test_sin_un_fragmento_al_pedir_conexion_es_503():
    bd, pool_a, pool_b = _distribuida()

    def sin_b():
        raise PoolTimeout("no responde")

    pool_b.getconn = sin_b
    with pytest.raises(FragmentoNoDisponibleError, match="no se puede escribir"):
        with bd.transaccion_global(ADMIN):
            pytest.fail("no debe entrar al cuerpo")
    assert pool_a.conexion.tpc == ["begin", "rollback"]


# ------------------------------------------------------------ recuperar_2pc

def test_el_caso_que_fallaba_b_preparada_sin_decision_en_a_se_revierte():
    """La VPN se cortó justo después del PREPARE de B: la API revirtió A y B quedó
    preparada. A ya no la tiene, pero tampoco tiene la fila: nadie confirmó."""
    bd, pool_a, pool_b = _distribuida()
    gid = bd.prefijo_2pc() + "1"
    pool_b.conexion.preparadas = [_xid(gid)]
    pool_a.conexion.cursor_falso.responder([])           # sin fila en decision_2pc
    assert bd.recuperar_2pc(AHORA) == {"confirmadas": 0, "revertidas": 1}
    assert pool_b.conexion.tpc == [f"rollback:{gid}"]
    assert pool_a.conexion.tpc == []


def test_con_la_fila_en_a_se_confirma_aunque_a_siga_preparada():
    bd, pool_a, pool_b = _distribuida()
    gid = bd.prefijo_2pc() + "2"
    pool_a.conexion.preparadas = [_xid(gid)]
    pool_b.conexion.preparadas = [_xid(gid)]
    pool_a.conexion.cursor_falso.responder([(gid,)])
    assert bd.recuperar_2pc(AHORA) == {"confirmadas": 1, "revertidas": 0}
    assert pool_a.conexion.tpc == [f"commit:{gid}"]
    assert pool_b.conexion.tpc == [f"commit:{gid}"]


def test_solo_recupera_las_suyas_y_limpia_decisiones_viejas():
    bd, pool_a, pool_b = _distribuida("mac")
    reciente = bd.prefijo_2pc() + "en-curso"
    pool_b.conexion.preparadas = [_xid(PREFIJO_2PC + "fedora-9"), _xid(reciente, AHORA)]
    pool_a.conexion.cursor_falso.responder([])
    assert bd.recuperar_2pc(AHORA) == {"confirmadas": 0, "revertidas": 0}
    assert pool_b.conexion.tpc == []
    ejecutadas = pool_a.conexion.cursor_falso.ejecutadas
    assert (SQL_DECISIONES, ([],)) in ejecutadas
    # No borra la decisión de una suya que sigue preparada (aunque sea reciente).
    assert (SQL_LIMPIAR_DECISIONES, ("sigaf2pc-mac-", [reciente])) in ejecutadas
    assert pool_a.conexion.commits == 1 and pool_a.conexion.rollbacks == 1


def test_si_un_fragmento_no_responde_no_toca_nada():
    bd, pool_a, pool_b = _distribuida()
    pool_a.conexion.preparadas = [_xid(bd.prefijo_2pc() + "3")]

    def sin_b():
        raise PoolTimeout("no responde")

    pool_b.getconn = sin_b
    assert bd.recuperar_2pc(AHORA) == {"confirmadas": 0, "revertidas": 0}
    assert pool_a.conexion.tpc == [] and pool_a.devueltas == 1


# ------------------------------------------------------------ recuperar_cada

def test_recuperar_cada_corre_y_un_error_no_la_detiene(caplog):
    llamadas: list[int] = []

    class Base:
        def recuperar_2pc(self):
            llamadas.append(1)
            if len(llamadas) == 1:
                raise ErrorBD("08006")
            return {}

    async def correr():
        tarea = asyncio.create_task(recuperar_cada(Base(), 0))
        while len(llamadas) < 2:
            await asyncio.sleep(0.01)
        tarea.cancel()

    asyncio.run(correr())
    assert len(llamadas) >= 2 and "2PC pendientes" in caplog.text


def test_recuperar_cada_con_una_sola_base_no_hace_nada():
    asyncio.run(recuperar_cada(BaseDeDatos(configuracion(), PoolFalso()), 0))


# ------------------------------------------------------------ timeouts y configuración

ENTORNO = {
    "SIGAF_PASS_API": "contrasena-larga-de-prueba",
    "SIGAF_LLAVE_DATOS": "x" * 32,
    "SIGAF_LLAVE_SEUDONIMO": "y" * 32,
    "SIGAF_JWT_LLAVE": "j" * 32,
}


def test_dsn_con_keepalives_y_tcp_user_timeout():
    dsn = Configuracion.desde_entorno(ENTORNO).dsn
    for parte in ("keepalives=1", "keepalives_idle=5", "keepalives_interval=2",
                  "keepalives_count=3", "tcp_user_timeout=10000"):
        assert parte in dsn


def test_statement_timeout_y_api_id_del_entorno():
    config = Configuracion.desde_entorno({**ENTORNO, "SIGAF_DB_STATEMENT_TIMEOUT": "7",
                                          "SIGAF_API_ID": "fedora"})
    assert (config.db_statement_timeout, config.api_id) == (7, "fedora")
    defecto = Configuracion.desde_entorno(ENTORNO)
    assert (defecto.db_statement_timeout, defecto.api_id) == (10, "api")


@pytest.mark.parametrize("valor", ["Mac", "mac-1", "x" * 21, "ñ"])
def test_api_id_invalido(valor):
    with pytest.raises(ConfiguracionError, match="SIGAF_API_ID"):
        Configuracion.desde_entorno({**ENTORNO, "SIGAF_API_ID": valor})


def test_transaccion_pone_statement_timeout_y_lo_quita_antes_del_commit():
    pool = PoolFalso()
    bd = BaseDeDatos(configuracion(db_statement_timeout=4), pool)
    with bd.transaccion() as cur:
        cur.execute("SELECT 1")
    ejecutadas = pool.conexion.cursor_falso.ejecutadas
    assert ("SELECT set_config(%s, %s, true)", ("statement_timeout", "4s")) in ejecutadas
    assert ejecutadas[-1] == (SQL_SIN_LIMITE_AL_CONFIRMAR, ())
    assert pool.conexion.commits == 1
