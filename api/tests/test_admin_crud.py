"""CRUD de administración (#62, M09): rutas, servicio y commit en dos fases (2PC).

Sin base de datos: pools y conexiones falsas (tests/fakes.py). Las pruebas contra el
cluster real están en tests/test_integracion_admin_crud.py.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import bcrypt
import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.datos import enrutador as modulo_enrutador
from app.datos.enrutador import (
    PREFIJO_2PC,
    SQL_REGISTRAR_DECISION,
    BaseDistribuida,
    Enrutador,
    armar_fragmentos,
    crear_base_distribuida,
)
from app.datos.postgres import UNICA, TransaccionGlobal
from app.dominio.excepciones import (
    ConfirmacionInciertaError,
    NoEncontradoError,
    RegistroDuplicadoError,
    ReglaDeNegocioError,
)
from app.dominio.personas import Administrador, Alumno
from app.esquemas.administrador import (
    AlumnoAdmin,
    AlumnoCambios,
    AlumnoCreado,
    AlumnoNuevo,
    Carrera,
    GrupoAdmin,
    GrupoCambios,
    GrupoNuevo,
    HorarioDeGrupo,
    HorarioNuevo,
    Materia,
    Periodo,
    ProfesorAdmin,
    ProfesorCambios,
    ProfesorCreado,
    ProfesorNuevo,
)
from app.main import crear_app
from app.repositorios import administrador as repo
from app.rutas.admin import servicio_administrador
from app.seguridad import usuario_actual
from app.servicios import administrador as modulo_servicio
from app.servicios.administrador import ServicioAdministrador, hashear
from tests.fakes import ErrorBD, PoolFalso, bd_falsa, configuracion, mongo_falso

ADMIN = Administrador(usuario_id=1, correo="admin@sigaf.test")
ALUMNO = Alumno(usuario_id=10, correo="alumno@sigaf.test", alumno_id=7, centro_academico_id=2)

# A = centros 1, 3, 5 · B = centros 2, 4, 6 (igual que el reparto del #8)
DIRECTORIO = [(c, "A" if c % 2 else "B", "pg-a:5432" if c % 2 else "pg-b:5434",
               "rep-a:5433" if c % 2 else "rep-b:5435") for c in range(1, 7)]

ALUMNO_NUEVO = {"correo": "nuevo@sigaf.test", "contrasena": "una-clave-larga",
                "carrera_id": 3, "matricula": "A123456", "semestre": 1,
                "nombre": "Ana", "apellidos": "Pérez Luna"}
PROFESOR_NUEVO = {"correo": "profe9@sigaf.test", "contrasena": "una-clave-larga",
                  "centro_academico_id": 4, "num_empleado": "E-0099",
                  "nombre": "Luis", "apellidos": "Gómez"}
FILA_ALUMNO = {"alumno_id": 7, "usuario_id": 70, "correo": "a@sigaf.test", "activo": True,
               "carrera_id": 3, "carrera": "ISC", "centro_academico_id": 4, "semestre": 2}
FILA_PROFESOR = {"profesor_id": 3, "usuario_id": 30, "correo": "p@sigaf.test", "activo": True,
                 "centro_academico_id": 4, "num_empleado": "E-1", "nombre": "Luis",
                 "apellidos": "Gómez"}
FILA_GRUPO = {"grupo_id": 5, "materia_id": 2, "materia": "Bases de datos", "periodo_id": 1,
              "periodo": "2026-AGO-DIC", "profesor_id": 3, "profesor": "Luis Gómez",
              "centro_academico_id": 4, "clave": "7A", "cupo": 30, "inscritos": 12}
FILA_HORARIO = {"horario_id": 9, "dia_semana": 1, "hora_inicio": time(8),
                "hora_fin": time(9, 30), "aula": "B-12"}


@pytest.fixture(autouse=True)
def hash_rapido(monkeypatch):
    """bcrypt de costo 12 tarda ~200 ms: en las pruebas del servicio no hace falta."""
    monkeypatch.setattr(modulo_servicio, "hashear", lambda c: f"hash-de:{c}")


def _distribuida() -> tuple[BaseDistribuida, PoolFalso, PoolFalso]:
    pool_a, pool_b = PoolFalso(), PoolFalso()
    enrutador = Enrutador(armar_fragmentos(DIRECTORIO), {"A": pool_a, "B": pool_b})
    return BaseDistribuida(configuracion(), enrutador), pool_a, pool_b


def _sql(pool: PoolFalso) -> list[tuple[str, object]]:
    return pool.conexion.cursor_falso.sql_de_negocio()


def _responder(pool: PoolFalso, *respuestas: object) -> None:
    pool.conexion.cursor_falso.responder(*respuestas)


# =============================================================== 2PC en el enrutador

def test_transaccion_global_prepara_y_confirma_en_orden_a_y_b():
    bd, pool_a, pool_b = _distribuida()
    with bd.transaccion_global(ADMIN) as tx:
        tx.en(1).execute("SELECT 'a'")
        tx.en(2).execute("SELECT 'b'")
    assert pool_a.conexion.tpc == ["begin", "prepare", "commit"]
    assert pool_b.conexion.tpc == ["begin", "prepare", "commit"]
    assert pool_a.conexion.gid == pool_b.conexion.gid and pool_a.conexion.gid.startswith(
        PREFIJO_2PC + "api-")
    gid = pool_a.conexion.gid
    # A guarda la decisión en su propia transacción (db/14, D20); B no.
    assert _sql(pool_a) == [("SELECT 'a'", ()), (SQL_REGISTRAR_DECISION, (gid,))]
    assert _sql(pool_b) == [("SELECT 'b'", ())]
    assert (pool_a.devueltas, pool_b.devueltas) == (1, 1)
    assert pool_a.conexion.cursor_falso.cerrado


def test_un_error_antes_de_preparar_revierte_b_y_luego_a():
    bd, pool_a, pool_b = _distribuida()
    orden: list[str] = []
    pool_a.conexion.tpc_rollback = lambda xid=None: orden.append("A")
    pool_b.conexion.tpc_rollback = lambda xid=None: orden.append("B")
    with pytest.raises(ZeroDivisionError):
        with bd.transaccion_global(ADMIN):
            1 / 0   # noqa: B018
    assert orden == ["B", "A"]
    assert "prepare" not in pool_a.conexion.tpc + pool_b.conexion.tpc
    assert (pool_a.devueltas, pool_b.devueltas) == (1, 1)


def test_si_b_no_puede_preparar_nadie_confirma_y_el_error_se_traduce():
    bd, pool_a, pool_b = _distribuida()
    pool_b.conexion.falla_en["prepare"] = ErrorBD("23505", tabla="usuario")
    with pytest.raises(RegistroDuplicadoError):
        with bd.transaccion_global(ADMIN):
            pass
    assert pool_a.conexion.tpc == ["begin", "prepare", "rollback"]
    assert pool_b.conexion.tpc == ["begin", "prepare", "rollback"]


def test_error_de_base_sin_traduccion_se_propaga():
    bd, pool_a, _ = _distribuida()
    pool_a.conexion.falla_en["prepare"] = ErrorBD("55000", "prepared transactions are disabled")
    with pytest.raises(ErrorBD):
        with bd.transaccion_global(ADMIN):
            pass


def test_si_falla_un_rollback_se_anota_y_sigue_con_los_demas(caplog):
    bd, pool_a, pool_b = _distribuida()
    pool_b.conexion.falla_en["rollback"] = ErrorBD("08006")
    with pytest.raises(ValueError):
        with bd.transaccion_global(ADMIN):
            raise ValueError("algo")
    assert pool_a.conexion.tpc[-1] == "rollback"
    assert "recuperar_2pc" in caplog.text


def test_si_falla_begin_en_b_se_revierte_a_y_se_regresan_las_dos():
    bd, pool_a, pool_b = _distribuida()
    pool_b.conexion.falla_en["begin"] = ErrorBD("08006")
    with pytest.raises(ErrorBD):
        with bd.transaccion_global(ADMIN):
            pytest.fail("no debe entrar al cuerpo")
    assert pool_a.conexion.tpc == ["begin", "rollback"]
    assert pool_b.conexion.tpc == ["begin"]          # nunca empezó: no hay nada que revertir
    assert (pool_a.devueltas, pool_b.devueltas) == (1, 1)


def test_si_falla_el_commit_de_a_el_resultado_es_incierto_y_es_503():
    bd, pool_a, pool_b = _distribuida()
    pool_a.conexion.falla_en["commit"] = ErrorBD("08006")
    with pytest.raises(ConfirmacionInciertaError, match="en los dos fragmentos o en ninguno"):
        with bd.transaccion_global(ADMIN):
            pass
    assert pool_b.conexion.tpc == ["begin", "prepare"]   # B queda preparada para recuperar


def test_si_falla_el_commit_de_b_ya_se_decidio_y_no_sube(caplog):
    bd, pool_a, pool_b = _distribuida()
    pool_b.conexion.falla_en["commit"] = ErrorBD("08006")
    with bd.transaccion_global(ADMIN):
        pass
    assert pool_a.conexion.tpc[-1] == "commit"
    assert "falta confirmar" in caplog.text


def test_transaccion_global_con_una_sola_base_es_una_transaccion_normal():
    bd, cur = bd_falsa()
    with bd.transaccion_global(ADMIN) as tx:
        assert tx.en(4) is tx.todos()[0] is cur
        assert tx.otros(4) == []
    assert bd._pool.conexion.commits == 1 and bd._pool.conexion.tpc == []


def test_transaccion_global_reparte_cursores():
    a, b = object(), object()
    tx = TransaccionGlobal({"B": b, "A": a}, lambda c: "A" if c % 2 else "B")
    assert tx.en(3) is a and tx.en(4) is b
    assert tx.todos() == [a, b] and tx.otros(3) == [b] and tx.otros(2) == [a]
    assert TransaccionGlobal({UNICA: a}, lambda c: UNICA).otros(1) == []


# ------------------------------------------------------------ recuperar_2pc

HACE_RATO = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
AHORA = HACE_RATO + timedelta(minutes=5)


def _xid(gid: str, prepared: datetime = HACE_RATO, database: str = "postgres"):
    return SimpleNamespace(gtrid=gid, prepared=prepared, database=database)


MIO = PREFIJO_2PC + "api-"     # prefijo de esta API (SIGAF_API_ID por defecto: api)


def test_recuperar_confirma_en_b_si_a_ya_confirmo():
    bd, pool_a, pool_b = _distribuida()
    pool_b.conexion.preparadas = [_xid(MIO + "1")]
    _responder(pool_a, [(MIO + "1",)])                  # la fila de decision_2pc está en A
    assert bd.recuperar_2pc(AHORA) == {"confirmadas": 1, "revertidas": 0}
    assert pool_b.conexion.tpc == [f"commit:{MIO}1"]
    assert (pool_a.devueltas, pool_b.devueltas) == (1, 1)


def test_recuperar_revierte_en_los_dos_si_a_todavia_la_tiene():
    bd, pool_a, pool_b = _distribuida()
    orden: list[str] = []
    pool_a.conexion.tpc_rollback = lambda xid=None: orden.append("A")
    pool_b.conexion.tpc_rollback = lambda xid=None: orden.append("B")
    pool_a.conexion.preparadas = [_xid(MIO + "2")]
    pool_b.conexion.preparadas = [_xid(MIO + "2")]
    assert bd.recuperar_2pc(AHORA) == {"confirmadas": 0, "revertidas": 1}
    assert orden == ["B", "A"]


def test_recuperar_ignora_ajenas_recientes_y_de_otra_base():
    bd, pool_a, pool_b = _distribuida()
    pool_b.conexion.preparadas = [
        _xid("otra-app-1"),                                   # no es de SIGAF
        _xid(MIO + "3", prepared=AHORA),                      # puede seguir en curso
        _xid(MIO + "4", database="otra"),                     # otra base del servidor
        _xid(MIO + "5", prepared=None),
        _xid(PREFIJO_2PC + "fedora-6"),                       # de la otra API (D20)
    ]
    assert bd.recuperar_2pc(AHORA) == {"confirmadas": 0, "revertidas": 0}
    assert pool_b.conexion.tpc == []


def test_recuperar_sin_hora_usa_la_actual():
    bd, _, _ = _distribuida()
    assert bd.recuperar_2pc() == {"confirmadas": 0, "revertidas": 0}


def test_al_arrancar_se_revisan_las_2pc_y_un_error_no_tumba_la_api(monkeypatch, caplog):
    llamadas: list[int] = []
    monkeypatch.setattr(BaseDistribuida, "recuperar_2pc",
                        lambda self: llamadas.append(1) or {})
    inicial = PoolFalso()
    inicial.conexion.cursor_falso.filas = DIRECTORIO
    base, _ = crear_base_distribuida(configuracion(), inicial, lambda c: PoolFalso(),
                                     lambda p: None)
    assert isinstance(base, BaseDistribuida) and llamadas == [1]

    def falla(self):
        raise ErrorBD("08006")

    monkeypatch.setattr(BaseDistribuida, "recuperar_2pc", falla)
    base, _ = crear_base_distribuida(configuracion(), inicial, lambda c: PoolFalso(),
                                     lambda p: None)
    assert isinstance(base, BaseDistribuida) and "2PC pendientes" in caplog.text


def test_el_modulo_documenta_la_regla_de_recuperacion():
    assert "si está en A -> se confirma en todos" in modulo_enrutador.__doc__


# =============================================================== servicio: alumnos

def test_alta_de_alumno_escribe_usuario_en_a_y_b_y_el_alumno_en_su_fragmento():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_a, [{"centro_academico_id": 4}])                      # carrera 3 -> B
    _responder(pool_b, {"usuario_id": 1_000_000_050}, {"alumno_id": 1_000_000_007})
    r = ServicioAdministrador(bd).crear_alumno(ADMIN, AlumnoNuevo(**ALUMNO_NUEVO))
    assert r == AlumnoCreado(alumno_id=1_000_000_007, usuario_id=1_000_000_050,
                             centro_academico_id=4)
    hash_ = "hash-de:una-clave-larga"
    assert _sql(pool_b) == [
        (repo.SQL_INSERTAR_USUARIO, ("nuevo@sigaf.test", hash_, "alumno")),
        (repo.SQL_INSERTAR_ALUMNO, (1_000_000_050, 3, "A123456", 1)),
        (repo.SQL_GUARDAR_DATOS_PERSONALES, (1_000_000_007, "Ana", "Pérez Luna")),
    ]
    assert _sql(pool_a) == [
        (repo.SQL_CENTRO_DE_CARRERA, (3,)),
        (repo.SQL_COPIAR_USUARIO, (1_000_000_050, "nuevo@sigaf.test", hash_, "alumno")),
        (SQL_REGISTRAR_DECISION, (pool_a.conexion.gid,)),
    ]
    assert pool_a.conexion.tpc == pool_b.conexion.tpc == ["begin", "prepare", "commit"]


def test_alta_con_carrera_inexistente_es_404_sin_abrir_2pc():
    bd, pool_a, pool_b = _distribuida()
    with pytest.raises(NoEncontradoError, match="carrera"):
        ServicioAdministrador(bd).crear_alumno(ADMIN, AlumnoNuevo(**ALUMNO_NUEVO))
    assert pool_a.conexion.tpc == pool_b.conexion.tpc == []


def test_alta_con_correo_repetido_en_b_no_deja_nada_en_a():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_a, [{"centro_academico_id": 3}])                      # carrera en A
    _responder(pool_a, {"usuario_id": 51}, {"alumno_id": 8})
    pool_b.conexion.falla_en["prepare"] = ErrorBD("23505", tabla="usuario")
    with pytest.raises(RegistroDuplicadoError):
        ServicioAdministrador(bd).crear_alumno(ADMIN, AlumnoNuevo(**ALUMNO_NUEVO))
    assert pool_a.conexion.tpc[-1] == "rollback" and "commit" not in pool_a.conexion.tpc


def test_alta_de_alumno_con_una_sola_base():
    bd, cur = bd_falsa([{"centro_academico_id": 1}], {"usuario_id": 5}, {"alumno_id": 6})
    r = ServicioAdministrador(bd).crear_alumno(ADMIN, AlumnoNuevo(**ALUMNO_NUEVO))
    assert (r.alumno_id, r.usuario_id, r.centro_academico_id) == (6, 5, 1)
    assert repo.SQL_COPIAR_USUARIO not in [sql for sql, _ in cur.sql_de_negocio()]


def test_lista_de_alumnos_junta_a_y_b_por_id_y_respeta_el_limite():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_a, [{**FILA_ALUMNO, "alumno_id": 9}, {**FILA_ALUMNO, "alumno_id": 2}])
    _responder(pool_b, [{**FILA_ALUMNO, "alumno_id": 5}])
    r = ServicioAdministrador(bd).alumnos(ADMIN, 3, True, 0, 2)
    assert [a.alumno_id for a in r] == [2, 5]
    parametros = {"carrera": 3, "activo": True, "desde": 0, "limite": 2}
    assert _sql(pool_a) == _sql(pool_b) == [(repo.SQL_LISTAR_ALUMNOS, parametros)]


def test_un_alumno_se_lee_en_su_fragmento():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_b, [{"centro_academico_id": 4}], FILA_ALUMNO)
    assert ServicioAdministrador(bd).alumno(ADMIN, 7) == AlumnoAdmin(**FILA_ALUMNO)
    assert _sql(pool_b)[-1] == (repo.SQL_ALUMNO, (7,))


def test_alumno_que_desaparece_entre_ubicar_y_leer_es_404():
    bd, cur = bd_falsa([{"centro_academico_id": 4}], None)
    with pytest.raises(NoEncontradoError):
        ServicioAdministrador(bd).alumno(ADMIN, 7)


def test_baja_de_alumno_cambia_usuario_en_a_y_b():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_b, [{"centro_academico_id": 4}],                    # ubicar: B
               {"usuario_id": 70},                                       # UPDATE alumno
               {"usuario_id": 70},                                       # UPDATE usuario en B
               [{"centro_academico_id": 4}], FILA_ALUMNO)               # releer
    _responder(pool_a, [], {"usuario_id": 70}, [])     # ubicar (no está), UPDATE usuario, releer
    r = ServicioAdministrador(bd).cambiar_alumno(ADMIN, 7, AlumnoCambios(activo=False))
    assert r.alumno_id == 7
    cambio = (repo.SQL_ACTUALIZAR_USUARIO, (None, None, False, 70))
    assert cambio in _sql(pool_a) and cambio in _sql(pool_b)
    assert (repo.SQL_ACTUALIZAR_ALUMNO, (None, 7)) in _sql(pool_b)
    assert pool_a.conexion.tpc == ["begin", "prepare", "commit"]


def test_cambiar_nombre_semestre_y_contrasena_de_alumno():
    bd, cur = bd_falsa([{"centro_academico_id": 4}], {"usuario_id": 70}, {"usuario_id": 70},
                       [{"centro_academico_id": 4}], FILA_ALUMNO)
    ServicioAdministrador(bd).cambiar_alumno(
        ADMIN, 7, AlumnoCambios(semestre=3, nombre="Ana", apellidos="Ruiz",
                                contrasena="otra-clave-larga"))
    sql = cur.sql_de_negocio()
    assert (repo.SQL_ACTUALIZAR_ALUMNO, (3, 7)) in sql
    assert (repo.SQL_GUARDAR_DATOS_PERSONALES, (7, "Ana", "Ruiz")) in sql
    assert (repo.SQL_ACTUALIZAR_USUARIO, (None, "hash-de:otra-clave-larga", None, 70)) in sql


def test_cambiar_solo_el_semestre_no_toca_usuario():
    bd, cur = bd_falsa([{"centro_academico_id": 4}], {"usuario_id": 70},
                       [{"centro_academico_id": 4}], FILA_ALUMNO)
    ServicioAdministrador(bd).cambiar_alumno(ADMIN, 7, AlumnoCambios(semestre=3))
    assert all(sql != repo.SQL_ACTUALIZAR_USUARIO for sql, _ in cur.sql_de_negocio())


def test_si_el_usuario_falta_en_un_fragmento_se_revierte_todo():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_b, [{"centro_academico_id": 4}], {"usuario_id": 70})
    _responder(pool_a, [], None)                       # en A no está el usuario: no cuadran
    with pytest.raises(RuntimeError, match="todos los fragmentos"):
        ServicioAdministrador(bd).cambiar_alumno(ADMIN, 7, AlumnoCambios(activo=False))
    assert "commit" not in pool_a.conexion.tpc + pool_b.conexion.tpc


def test_cambiar_alumno_inexistente_es_404():
    bd, pool_a, pool_b = _distribuida()
    with pytest.raises(NoEncontradoError):
        ServicioAdministrador(bd).cambiar_alumno(ADMIN, 7, AlumnoCambios(semestre=2))
    _responder(pool_b, [{"centro_academico_id": 4}], None)   # se borró a la mitad
    with pytest.raises(NoEncontradoError):
        ServicioAdministrador(bd).cambiar_alumno(ADMIN, 7, AlumnoCambios(semestre=2))


# =============================================================== servicio: profesores

def test_alta_de_profesor_en_b_con_copia_del_usuario_en_a():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_a, [{"centro_academico_id": 4}])                      # el centro existe
    _responder(pool_b, {"usuario_id": 1_000_000_060}, {"profesor_id": 1_000_000_003})
    r = ServicioAdministrador(bd).crear_profesor(ADMIN, ProfesorNuevo(**PROFESOR_NUEVO))
    assert r == ProfesorCreado(profesor_id=1_000_000_003, usuario_id=1_000_000_060,
                               centro_academico_id=4)
    assert (repo.SQL_INSERTAR_PROFESOR,
            (1_000_000_060, 4, "E-0099", "Luis", "Gómez")) in _sql(pool_b)
    assert _sql(pool_a)[0] == (repo.SQL_CENTRO_EXISTE, (4,))
    assert _sql(pool_a)[1][0] == repo.SQL_COPIAR_USUARIO


def test_alta_de_profesor_en_centro_inexistente_es_404():
    bd, cur = bd_falsa([])
    with pytest.raises(NoEncontradoError, match="centro"):
        ServicioAdministrador(bd).crear_profesor(ADMIN, ProfesorNuevo(**PROFESOR_NUEVO))


def test_lista_y_detalle_de_profesores():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_b, [FILA_PROFESOR])
    r = ServicioAdministrador(bd).profesores(ADMIN, 4, None, 0, 50)
    assert r == [ProfesorAdmin(**FILA_PROFESOR)]
    assert _sql(pool_a) == [(repo.SQL_LISTAR_PROFESORES,
                             {"centro": 4, "activo": None, "desde": 0, "limite": 50})]
    _responder(pool_b, [{"centro_academico_id": 4}], FILA_PROFESOR)
    assert ServicioAdministrador(bd).profesor(ADMIN, 3).nombre == "Luis"
    with pytest.raises(NoEncontradoError, match="profesor"):
        ServicioAdministrador(bd).profesor(ADMIN, 99)


def test_cambiar_profesor_y_darlo_de_baja():
    bd, cur = bd_falsa([{"centro_academico_id": 4}], {"usuario_id": 30}, {"usuario_id": 30},
                       [{"centro_academico_id": 4}], FILA_PROFESOR)
    ServicioAdministrador(bd).cambiar_profesor(
        ADMIN, 3, ProfesorCambios(nombre="Luisa", activo=False, correo="n@sigaf.test"))
    sql = cur.sql_de_negocio()
    assert (repo.SQL_ACTUALIZAR_PROFESOR, (None, "Luisa", None, 3)) in sql
    assert (repo.SQL_ACTUALIZAR_USUARIO, ("n@sigaf.test", None, False, 30)) in sql


def test_cambiar_profesor_con_contrasena_y_profesor_inexistente():
    bd, cur = bd_falsa([{"centro_academico_id": 4}], {"usuario_id": 30}, {"usuario_id": 30},
                       [{"centro_academico_id": 4}], FILA_PROFESOR)
    ServicioAdministrador(bd).cambiar_profesor(ADMIN, 3,
                                               ProfesorCambios(contrasena="otra-clave-1"))
    assert (repo.SQL_ACTUALIZAR_USUARIO, (None, "hash-de:otra-clave-1", None, 30)
            ) in cur.sql_de_negocio()
    bd, _ = bd_falsa([{"centro_academico_id": 4}], None)
    with pytest.raises(NoEncontradoError):
        ServicioAdministrador(bd).cambiar_profesor(ADMIN, 3, ProfesorCambios(nombre="X"))


# =============================================================== servicio: grupos

def test_crear_grupo_en_el_fragmento_de_su_materia_con_horarios():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_a, [{"centro_academico_id": 4}])                       # materia 2 -> B
    _responder(pool_b, {"grupo_id": 5}, {"horario_id": 9},
               [{"centro_academico_id": 4}], FILA_GRUPO, [FILA_HORARIO])
    datos = GrupoNuevo(materia_id=2, periodo_id=1, profesor_id=3, clave="7A", cupo=30,
                       horarios=[HorarioNuevo(dia_semana=1, hora_inicio=time(8),
                                              hora_fin=time(9, 30), aula="B-12")])
    r = ServicioAdministrador(bd).crear_grupo(ADMIN, datos)
    assert r.grupo_id == 5 and r.horarios == [HorarioDeGrupo(**FILA_HORARIO)]
    assert _sql(pool_b)[:2] == [
        (repo.SQL_INSERTAR_GRUPO, (2, 3, 1, "7A", 30)),
        (repo.SQL_INSERTAR_HORARIO, (5, 1, time(8), time(9, 30), "B-12")),
    ]
    assert pool_b.conexion.tpc == []            # un solo fragmento: transacción normal


def test_crear_grupo_con_materia_inexistente_es_404():
    bd, _ = bd_falsa([])
    datos = GrupoNuevo(materia_id=2, periodo_id=1, profesor_id=3, clave="7A", cupo=30)
    with pytest.raises(NoEncontradoError, match="materia"):
        ServicioAdministrador(bd).crear_grupo(ADMIN, datos)


def test_lista_de_grupos_de_los_dos_fragmentos():
    bd, pool_a, pool_b = _distribuida()
    _responder(pool_a, [{**FILA_GRUPO, "grupo_id": 1}])
    _responder(pool_b, [FILA_GRUPO])
    r = ServicioAdministrador(bd).grupos(ADMIN, 1, None, 3, 0, 50)
    assert [g.grupo_id for g in r] == [1, 5] and r[0].horarios == []
    assert _sql(pool_b) == [(repo.SQL_LISTAR_GRUPOS, {"periodo": 1, "materia": None,
                                                      "profesor": 3, "desde": 0,
                                                      "limite": 50})]


def test_cambiar_profesor_del_grupo():
    bd, cur = bd_falsa([{"centro_academico_id": 4}], FILA_GRUPO, {"grupo_id": 5},
                       [{"centro_academico_id": 4}], {**FILA_GRUPO, "profesor_id": 8}, [])
    r = ServicioAdministrador(bd).cambiar_grupo(ADMIN, 5, GrupoCambios(profesor_id=8))
    assert r.profesor_id == 8
    assert (repo.SQL_ACTUALIZAR_GRUPO, (8, None, None, 5)) in cur.sql_de_negocio()


def test_el_cupo_no_baja_de_los_inscritos():
    bd, cur = bd_falsa([{"centro_academico_id": 4}], FILA_GRUPO)
    with pytest.raises(ReglaDeNegocioError, match="12 inscritos"):
        ServicioAdministrador(bd).cambiar_grupo(ADMIN, 5, GrupoCambios(cupo=10))
    assert all(sql != repo.SQL_ACTUALIZAR_GRUPO for sql, _ in cur.sql_de_negocio())
    assert bd._pool.conexion.rollbacks == 1


def test_grupo_inexistente_es_404():
    bd, _ = bd_falsa([])
    with pytest.raises(NoEncontradoError, match="grupo"):
        ServicioAdministrador(bd).grupo(ADMIN, 5)
    bd, _ = bd_falsa([{"centro_academico_id": 4}], None)
    with pytest.raises(NoEncontradoError, match="grupo"):
        ServicioAdministrador(bd).cambiar_grupo(ADMIN, 5, GrupoCambios(cupo=40))


def test_agregar_horario():
    bd, cur = bd_falsa([{"centro_academico_id": 4}], {"horario_id": 10})
    h = HorarioNuevo(dia_semana=3, hora_inicio=time(10), hora_fin=time(11))
    r = ServicioAdministrador(bd).agregar_horario(ADMIN, 5, h)
    assert r == HorarioDeGrupo(horario_id=10, dia_semana=3, hora_inicio=time(10), hora_fin=time(11),
                        aula=None)


# =============================================================== servicio: catálogos

def test_catalogos():
    carrera = {"carrera_id": 3, "clave": "ISC", "nombre": "Ing. en Sistemas",
               "centro_academico_id": 1}
    periodo = {"periodo_id": 1, "clave": "2026-AGO-DIC", "fecha_inicio": date(2026, 8, 1),
               "fecha_fin": date(2026, 12, 15)}
    materia = {"materia_id": 2, "carrera_id": 3, "clave": "BD1", "nombre": "Bases de datos",
               "creditos": 8, "semestre_sugerido": None}
    bd, cur = bd_falsa([carrera], [periodo], [materia])
    servicio = ServicioAdministrador(bd)
    assert servicio.carreras(ADMIN) == [Carrera(**carrera)]
    assert servicio.periodos(ADMIN) == [Periodo(**periodo)]
    assert servicio.materias(ADMIN, 3) == [Materia(**materia)]
    assert cur.sql_de_negocio()[-1] == (repo.SQL_MATERIAS, {"carrera": 3})


def test_hashear_da_un_bcrypt_que_se_puede_verificar():
    hash_ = hashear("una-clave-larga")
    assert hash_.startswith("$2b$12$")
    assert bcrypt.checkpw(b"una-clave-larga", hash_.encode())


def test_una_llave_foranea_rota_es_404():
    from app.datos.errores import traducir_error_bd

    assert isinstance(traducir_error_bd(ErrorBD("23503")), NoEncontradoError)


# =============================================================== esquemas

@pytest.mark.parametrize("cambio", [
    {"correo": "sin-arroba"},
    {"contrasena": "corta"},
    {"contrasena": "ñ" * 40},                     # 80 bytes: bcrypt solo usa 72
    {"matricula": "A 1"},
    {"semestre": 13},
    {"semestre": "2"},                            # tipos estrictos
    {"carrera_id": 0},
    {"rol": "administrador"},                     # campo no declarado
])
def test_alta_de_alumno_invalida(cambio):
    with pytest.raises(ValidationError):
        AlumnoNuevo(**{**ALUMNO_NUEVO, **cambio})


def test_cambios_vacios_o_nombre_sin_apellidos_son_invalidos():
    with pytest.raises(ValidationError, match="al menos un campo"):
        AlumnoCambios()
    with pytest.raises(ValidationError, match="juntos"):
        AlumnoCambios(nombre="Ana")
    with pytest.raises(ValidationError):
        ProfesorCambios(activo="false")           # StrictBool
    with pytest.raises(ValidationError):
        GrupoCambios()


def test_horario_al_reves_es_invalido():
    with pytest.raises(ValidationError, match="hora_fin"):
        HorarioNuevo(dia_semana=1, hora_inicio=time(9), hora_fin=time(8))


# =============================================================== rutas

class Entorno:
    def __init__(self) -> None:
        self.app = crear_app(configuracion(), fabrica_pool=lambda config: None,
                             fabrica_mongo=mongo_falso)
        self.servicio = Mock(spec=ServicioAdministrador)
        self.app.dependency_overrides[servicio_administrador] = lambda: self.servicio
        self.app.dependency_overrides[usuario_actual] = lambda: ADMIN
        self.cliente = TestClient(self.app)


@pytest.fixture
def e() -> Entorno:
    return Entorno()


RUTAS = [
    ("get", "/admin/carreras", None), ("get", "/admin/periodos", None),
    ("get", "/admin/materias", None),
    ("post", "/admin/alumnos", ALUMNO_NUEVO), ("get", "/admin/alumnos", None),
    ("get", "/admin/alumnos/7", None), ("patch", "/admin/alumnos/7", {"activo": False}),
    ("post", "/admin/profesores", PROFESOR_NUEVO), ("get", "/admin/profesores", None),
    ("get", "/admin/profesores/3", None), ("patch", "/admin/profesores/3", {"nombre": "X"}),
    ("post", "/admin/grupos", {"materia_id": 2, "periodo_id": 1, "profesor_id": 3,
                               "clave": "7A", "cupo": 30}),
    ("get", "/admin/grupos", None), ("get", "/admin/grupos/5", None),
    ("patch", "/admin/grupos/5", {"cupo": 40}),
    ("post", "/admin/grupos/5/horarios", {"dia_semana": 1, "hora_inicio": "08:00",
                                          "hora_fin": "09:00"}),
]


@pytest.mark.parametrize(("metodo", "ruta", "cuerpo"), RUTAS)
def test_alumno_no_puede_usar_el_crud(e, metodo, ruta, cuerpo):
    e.app.dependency_overrides[usuario_actual] = lambda: ALUMNO
    assert e.cliente.request(metodo, ruta, json=cuerpo).status_code == 403
    assert e.servicio.method_calls == []


@pytest.mark.parametrize(("metodo", "ruta", "cuerpo"), RUTAS)
def test_sin_sesion_es_401(e, metodo, ruta, cuerpo):
    del e.app.dependency_overrides[usuario_actual]
    assert e.cliente.request(metodo, ruta, json=cuerpo).status_code == 401


def test_catalogos_por_ruta(e):
    e.servicio.carreras.return_value = []
    e.servicio.periodos.return_value = []
    e.servicio.materias.return_value = []
    assert e.cliente.get("/admin/carreras").json() == []
    assert e.cliente.get("/admin/periodos").json() == []
    assert e.cliente.get("/admin/materias?carrera_id=3").json() == []
    e.servicio.materias.assert_called_once_with(ADMIN, 3)


def test_alta_de_alumno_por_ruta(e):
    e.servicio.crear_alumno.return_value = AlumnoCreado(alumno_id=7, usuario_id=70,
                                                        centro_academico_id=4)
    r = e.cliente.post("/admin/alumnos", json=ALUMNO_NUEVO)
    assert r.status_code == 201 and r.json()["alumno_id"] == 7
    e.servicio.crear_alumno.assert_called_once_with(ADMIN, AlumnoNuevo(**ALUMNO_NUEVO))


def test_alta_de_alumno_con_correo_repetido_es_409(e):
    e.servicio.crear_alumno.side_effect = RegistroDuplicadoError("Ya existe un registro igual")
    r = e.cliente.post("/admin/alumnos", json=ALUMNO_NUEVO)
    assert r.status_code == 409 and r.json()["mensaje"] == "Ya existe un registro igual"


def test_alta_de_alumno_invalida_por_ruta_no_llama_al_servicio(e):
    r = e.cliente.post("/admin/alumnos", json={**ALUMNO_NUEVO, "semestre": 0})
    assert r.status_code == 422
    e.servicio.crear_alumno.assert_not_called()


def test_lista_de_alumnos_con_filtros(e):
    e.servicio.alumnos.return_value = [AlumnoAdmin(**FILA_ALUMNO)]
    r = e.cliente.get("/admin/alumnos?carrera_id=3&activo=false&desde=10&limite=5")
    assert r.status_code == 200 and r.json()[0]["correo"] == "a@sigaf.test"
    e.servicio.alumnos.assert_called_once_with(ADMIN, 3, False, 10, 5)
    e.cliente.get("/admin/alumnos")
    e.servicio.alumnos.assert_called_with(ADMIN, None, None, 0, 50)


@pytest.mark.parametrize("consulta", ["limite=0", "limite=201", "desde=-1", "carrera_id=0",
                                      "activo=talvez"])
def test_filtros_invalidos_son_422(e, consulta):
    assert e.cliente.get(f"/admin/alumnos?{consulta}").status_code == 422
    e.servicio.alumnos.assert_not_called()


def test_detalle_y_cambios_de_alumno_por_ruta(e):
    e.servicio.alumno.return_value = AlumnoAdmin(**FILA_ALUMNO)
    e.servicio.cambiar_alumno.return_value = AlumnoAdmin(**{**FILA_ALUMNO, "activo": False})
    assert e.cliente.get("/admin/alumnos/7").json()["semestre"] == 2
    r = e.cliente.patch("/admin/alumnos/7", json={"activo": False})
    assert r.status_code == 200 and r.json()["activo"] is False
    e.servicio.cambiar_alumno.assert_called_once_with(ADMIN, 7, AlumnoCambios(activo=False))
    assert e.cliente.patch("/admin/alumnos/7", json={}).status_code == 422


def test_alumno_inexistente_por_ruta_es_404(e):
    e.servicio.alumno.side_effect = NoEncontradoError("El alumno no existe")
    r = e.cliente.get("/admin/alumnos/7")
    assert r.status_code == 404 and r.json()["error"] == "no_encontrado"


def test_profesores_por_ruta(e):
    e.servicio.crear_profesor.return_value = ProfesorCreado(profesor_id=3, usuario_id=30,
                                                            centro_academico_id=4)
    e.servicio.profesores.return_value = [ProfesorAdmin(**FILA_PROFESOR)]
    e.servicio.profesor.return_value = ProfesorAdmin(**FILA_PROFESOR)
    e.servicio.cambiar_profesor.return_value = ProfesorAdmin(**FILA_PROFESOR)
    assert e.cliente.post("/admin/profesores", json=PROFESOR_NUEVO).status_code == 201
    assert e.cliente.get("/admin/profesores?centro_academico_id=4").status_code == 200
    e.servicio.profesores.assert_called_once_with(ADMIN, 4, None, 0, 50)
    assert e.cliente.get("/admin/profesores/3").json()["num_empleado"] == "E-1"
    assert e.cliente.patch("/admin/profesores/3", json={"activo": True}).status_code == 200
    e.servicio.cambiar_profesor.assert_called_once_with(ADMIN, 3, ProfesorCambios(activo=True))


def test_grupos_por_ruta(e):
    grupo = GrupoAdmin(**FILA_GRUPO, horarios=[HorarioDeGrupo(**FILA_HORARIO)])
    for metodo in ("crear_grupo", "grupo", "cambiar_grupo"):
        getattr(e.servicio, metodo).return_value = grupo
    e.servicio.grupos.return_value = [grupo]
    e.servicio.agregar_horario.return_value = HorarioDeGrupo(**FILA_HORARIO)
    cuerpo = {"materia_id": 2, "periodo_id": 1, "profesor_id": 3, "clave": "7A", "cupo": 30,
              "horarios": [{"dia_semana": 1, "hora_inicio": "08:00", "hora_fin": "09:30",
                            "aula": "B-12"}]}
    r = e.cliente.post("/admin/grupos", json=cuerpo)
    assert r.status_code == 201 and r.json()["horarios"][0]["hora_inicio"] == "08:00:00"
    assert e.cliente.get("/admin/grupos?periodo_id=1&materia_id=2&profesor_id=3"
                         ).status_code == 200
    e.servicio.grupos.assert_called_once_with(ADMIN, 1, 2, 3, 0, 50)
    assert e.cliente.get("/admin/grupos/5").json()["inscritos"] == 12
    assert e.cliente.patch("/admin/grupos/5", json={"profesor_id": 8}).status_code == 200
    e.servicio.cambiar_grupo.assert_called_once_with(ADMIN, 5, GrupoCambios(profesor_id=8))
    r = e.cliente.post("/admin/grupos/5/horarios",
                       json={"dia_semana": 1, "hora_inicio": "08:00", "hora_fin": "09:30"})
    assert r.status_code == 201


def test_cupo_menor_a_inscritos_por_ruta_es_409(e):
    e.servicio.cambiar_grupo.side_effect = ReglaDeNegocioError("El cupo no puede ser menor")
    assert e.cliente.patch("/admin/grupos/5", json={"cupo": 1}).status_code == 409


# db/18: mensajes de choque de horario (tal cual los da la base)
MSG_PROFESOR = ("El profesor ya tiene el grupo G1 de ISC-701 el lunes de 09:00 a 11:00 "
                "en ese periodo")
MSG_INSCRITOS = "El horario choca con otro grupo de 2 alumno(s) inscrito(s) en este grupo"


@pytest.mark.parametrize(("metodo", "llamada"), [
    ("crear_grupo", lambda c: c.post("/admin/grupos", json={
        "materia_id": 1, "periodo_id": 1, "profesor_id": 8, "clave": "7C", "cupo": 30,
        "horarios": [{"dia_semana": 1, "hora_inicio": "10:00", "hora_fin": "12:00"}]})),
    ("cambiar_grupo", lambda c: c.patch("/admin/grupos/5", json={"profesor_id": 8})),
    ("agregar_horario", lambda c: c.post("/admin/grupos/5/horarios", json={
        "dia_semana": 1, "hora_inicio": "10:00", "hora_fin": "12:00"})),
])
def test_choque_de_horario_del_profesor_es_409(e, metodo, llamada):
    # db/18: la base rechaza y la ruta responde 409 con el mensaje tal cual.
    getattr(e.servicio, metodo).side_effect = ReglaDeNegocioError(MSG_PROFESOR)
    r = llamada(e.cliente)
    assert r.status_code == 409
    assert r.json() == {"error": "regla_de_negocio", "mensaje": MSG_PROFESOR}


def test_horario_que_encima_a_inscritos_es_409(e):
    e.servicio.agregar_horario.side_effect = ReglaDeNegocioError(MSG_INSCRITOS)
    r = e.cliente.post("/admin/grupos/5/horarios",
                       json={"dia_semana": 1, "hora_inicio": "10:00", "hora_fin": "12:00"})
    assert r.status_code == 409 and r.json()["mensaje"] == MSG_INSCRITOS


def test_el_error_de_bd_de_psycopg_es_la_clase_esperada():
    assert issubclass(ErrorBD, psycopg.Error)
