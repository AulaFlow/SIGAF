"""Avisos (#76): servicio con la base falsa (sin PostgreSQL), con uno y dos fragmentos."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.datos.enrutador import (
    SQL_REGISTRAR_DECISION,
    BaseDistribuida,
    Enrutador,
    armar_fragmentos,
)
from app.dominio.excepciones import NoEncontradoError
from app.dominio.personas import Administrador, Alumno, Profesor
from app.esquemas.avisos import ADMINISTRACION, GENERAL, MAX_AVISOS, AvisoNuevo
from app.repositorios.avisos import (
    SQL_AVISO,
    SQL_AVISOS,
    SQL_COPIAR_GENERAL,
    SQL_ES_MI_GRUPO,
    SQL_PUBLICAR,
)
from app.rutas.servicios import servicio_avisos
from app.servicios.avisos import GRUPO_AJENO, ServicioAvisos
from tests.fakes import ErrorBD, PoolFalso, bd_falsa, configuracion

ALUMNO = Alumno(10, "a@sigaf.test", alumno_id=7, centro_academico_id=1)
PROFE = Profesor(20, "p@sigaf.test", profesor_id=5, centro_academico_id=2)
ADMIN = Administrador(1, "admin@sigaf.test")
AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
NUEVO = AvisoNuevo(titulo="Examen", cuerpo="El lunes")

# A = centros 1, 3, 5 · B = centros 2, 4, 6 (igual que test_servicio_administrador)
DIRECTORIO = [(c, "A" if c % 2 else "B", "pg-a:5432" if c % 2 else "pg-b:5434",
               "rep-a:5433" if c % 2 else "rep-b:5435") for c in range(1, 7)]


def fila(aviso_id: int, grupo_id: int | None = 4, minutos: int = 0, **cambios) -> dict:
    base = {"aviso_id": aviso_id, "grupo_id": grupo_id, "titulo": f"t{aviso_id}",
            "cuerpo": f"c{aviso_id}", "publicado_en": AHORA + timedelta(minutes=minutos),
            "materia": None if grupo_id is None else "Datos",
            "clave": None if grupo_id is None else "7A",
            "nombre_profesor": None if grupo_id is None else "Ana Ruiz"}
    return {**base, **cambios}


def servicio(*respuestas):
    bd, cur = bd_falsa(*respuestas)
    return ServicioAvisos(bd), cur


def distribuida() -> tuple[ServicioAvisos, PoolFalso, PoolFalso]:
    pool_a, pool_b = PoolFalso(), PoolFalso()
    enrutador = Enrutador(armar_fragmentos(DIRECTORIO), {"A": pool_a, "B": pool_b})
    return ServicioAvisos(BaseDistribuida(configuracion(), enrutador)), pool_a, pool_b


def sql(pool: PoolFalso) -> list[tuple[str, tuple]]:
    return pool.conexion.cursor_falso.sql_de_negocio()


def test_la_fabrica_de_la_ruta_arma_el_servicio():
    bd, _ = bd_falsa()
    assert isinstance(servicio_avisos(bd), ServicioAvisos)


# ------------------------------------------------------------------ lista

@pytest.mark.parametrize(("persona", "quien"), [
    (ALUMNO, {"alumno": 7, "profesor": None, "todos": False}),
    (PROFE, {"alumno": None, "profesor": 5, "todos": False}),
])
def test_lista_con_los_ids_del_token(persona, quien):
    s, cur = servicio([fila(5), fila(6, grupo_id=None)])
    avisos = s.avisos(persona)
    assert cur.sql_de_negocio() == [(SQL_AVISOS, {**quien, "limite": MAX_AVISOS})]
    assert [(a.aviso_id, a.origen, a.autor) for a in avisos] == [
        (5, "Datos · 7A", "Ana Ruiz"), (6, GENERAL, ADMINISTRACION)]


def test_alumno_y_profe_leen_solo_de_su_fragmento():
    s, pool_a, pool_b = distribuida()
    pool_a.conexion.cursor_falso.responder([fila(5)])
    pool_b.conexion.cursor_falso.responder([fila(6)])
    assert [a.aviso_id for a in s.avisos(ALUMNO)] == [5]       # centro 1 -> A
    assert [a.aviso_id for a in s.avisos(PROFE)] == [6]        # centro 2 -> B
    assert len(sql(pool_a)) == len(sql(pool_b)) == 1


def test_el_admin_lee_a_y_b_sin_repetir_los_generales():
    s, pool_a, pool_b = distribuida()
    # El general 3 está en los dos fragmentos con el mismo aviso_id.
    pool_a.conexion.cursor_falso.responder([fila(1, minutos=5),
                                            fila(3, grupo_id=None, minutos=1)])
    pool_b.conexion.cursor_falso.responder([fila(9_000_001, grupo_id=8, minutos=3),
                                            fila(3, grupo_id=None, minutos=1)])
    avisos = s.avisos(ADMIN)
    assert [a.aviso_id for a in avisos] == [1, 9_000_001, 3]   # del más nuevo al más viejo
    quien = {"alumno": None, "profesor": None, "todos": True, "limite": MAX_AVISOS}
    assert sql(pool_a) == sql(pool_b) == [(SQL_AVISOS, quien)]


def test_el_admin_recibe_solo_los_20_mas_recientes():
    s, pool_a, pool_b = distribuida()
    pool_a.conexion.cursor_falso.responder([fila(i, minutos=i) for i in range(1, 21)])
    pool_b.conexion.cursor_falso.responder(
        [fila(100 + i, minutos=i, publicado_en=AHORA + timedelta(minutes=i, seconds=30))
         for i in range(1, 21)])
    avisos = s.avisos(ADMIN)
    assert len(avisos) == MAX_AVISOS
    assert avisos[0].aviso_id == 120 and avisos[-1].aviso_id == 11


def test_misma_hora_desempata_por_id():
    s, pool_a, pool_b = distribuida()
    pool_a.conexion.cursor_falso.responder([fila(2)])
    pool_b.conexion.cursor_falso.responder([fila(7)])
    assert [a.aviso_id for a in s.avisos(ADMIN)] == [7, 2]


def test_el_admin_con_una_sola_base():
    s, cur = servicio([fila(6, grupo_id=None)])
    assert [a.aviso_id for a in s.avisos(ADMIN)] == [6]
    assert cur.sql_de_negocio()[0][1]["todos"] is True


# ---------------------------------------------------- publicar en un grupo

def test_el_profe_publica_en_su_grupo():
    s, cur = servicio({"?column?": 1}, {"aviso_id": 5, "publicado_en": AHORA}, fila(5))
    aviso = s.publicar_en_grupo(PROFE, 4, NUEVO)
    assert cur.sql_de_negocio() == [
        (SQL_ES_MI_GRUPO, (4, 5)),                       # profesor_id del token
        (SQL_PUBLICAR, (20, 4, "Examen", "El lunes")),   # autor: usuario_id del token
        (SQL_AVISO, (5,)),
    ]
    assert (aviso.aviso_id, aviso.grupo_id, aviso.origen) == (5, 4, "Datos · 7A")


def test_grupo_ajeno_no_publica():
    s, cur = servicio(None)
    with pytest.raises(NoEncontradoError, match=GRUPO_AJENO):
        s.publicar_en_grupo(PROFE, 99, NUEVO)
    assert [q for q, _ in cur.sql_de_negocio()] == [SQL_ES_MI_GRUPO]


def test_el_aviso_de_grupo_va_al_fragmento_del_profe():
    s, pool_a, pool_b = distribuida()
    pool_b.conexion.cursor_falso.responder({"?column?": 1},
                                           {"aviso_id": 9_000_005, "publicado_en": AHORA},
                                           fila(9_000_005))
    s.publicar_en_grupo(PROFE, 4, NUEVO)
    assert sql(pool_a) == [] and len(sql(pool_b)) == 3
    assert pool_b.conexion.commits == 1


# ------------------------------------------------------ publicar un general

def test_general_con_una_sola_base():
    s, cur = servicio({"aviso_id": 6, "publicado_en": AHORA})
    aviso = s.publicar_general(ADMIN, NUEVO)
    assert cur.sql_de_negocio() == [(SQL_PUBLICAR, (1, None, "Examen", "El lunes"))]
    assert (aviso.aviso_id, aviso.grupo_id, aviso.origen, aviso.autor) == (
        6, None, GENERAL, ADMINISTRACION)
    assert aviso.publicado_en == AHORA


def test_general_en_a_y_b_con_el_mismo_id_y_la_misma_hora():
    s, pool_a, pool_b = distribuida()
    pool_a.conexion.cursor_falso.responder({"aviso_id": 6, "publicado_en": AHORA})
    s.publicar_general(ADMIN, NUEVO)
    assert sql(pool_a) == [                               # la decisión del 2PC va en A (db/14)
        (SQL_PUBLICAR, (1, None, "Examen", "El lunes")),
        (SQL_REGISTRAR_DECISION, (pool_a.conexion.gid,)),
    ]
    assert sql(pool_b) == [(SQL_COPIAR_GENERAL, (6, 1, "Examen", "El lunes", AHORA))]
    for pool in (pool_a, pool_b):                         # 2PC completo en los dos
        assert pool.conexion.tpc == ["begin", "prepare", "commit"]


def test_si_b_falla_el_general_no_queda_en_ninguno():
    s, pool_a, pool_b = distribuida()
    pool_a.conexion.cursor_falso.responder({"aviso_id": 6, "publicado_en": AHORA})
    pool_b.conexion.falla_en["prepare"] = ErrorBD("08006", "B no contesta")
    with pytest.raises(Exception):  # noqa: B017 - lo traduce traducir_error_bd
        s.publicar_general(ADMIN, NUEVO)
    assert "commit" not in pool_a.conexion.tpc and "rollback" in pool_a.conexion.tpc
    assert "commit" not in pool_b.conexion.tpc
