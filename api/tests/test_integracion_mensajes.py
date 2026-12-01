"""Mensajería (#7, db/12) contra el esquema real. Todo dentro de una transacción que
termina en rollback: no deja rastro."""

import psycopg
import pytest

from app.repositorios.mensajes import RepositorioMensajes
from tests.conftest import Revertir, solo_con_base

pytestmark = solo_con_base


@pytest.fixture(scope="module")
def pareja(bd_real) -> dict:
    """Un grupo con alumno activo, su profesor y los usuarios de los dos."""
    with bd_real.transaccion() as cur:
        cur.execute("""SELECT g.grupo_id, g.profesor_id, p.usuario_id AS usuario_profe,
                              i.alumno_id, a.usuario_id AS usuario_alumno
                       FROM grupo g
                       JOIN profesor p    ON p.profesor_id = g.profesor_id
                       JOIN inscripcion i ON i.grupo_id = g.grupo_id AND i.estado = 'activa'
                       JOIN alumno a      ON a.alumno_id = i.alumno_id
                       ORDER BY g.grupo_id DESC LIMIT 1""")
        return cur.fetchone()


def quien(p: dict, rol: str) -> dict:
    if rol == "alumno":
        return {"yo": p["usuario_alumno"], "alumno": p["alumno_id"], "profesor": None}
    return {"yo": p["usuario_profe"], "alumno": None, "profesor": p["profesor_id"]}


def test_chat_de_grupo_unico_mensajes_y_no_leidos(bd_real, pareja):
    alumno, profe = quien(pareja, "alumno"), quien(pareja, "profe")
    with pytest.raises(Revertir):
        with bd_real.transaccion() as cur:
            repo = RepositorioMensajes(cur)
            assert repo.es_mi_grupo(alumno, pareja["grupo_id"])
            assert repo.es_mi_grupo(profe, pareja["grupo_id"])
            conv = repo.abrir_grupo(pareja["grupo_id"])
            assert repo.abrir_grupo(pareja["grupo_id"]) == conv       # la misma
            assert repo.mi_conversacion(alumno, conv)["tipo"] == "grupo"

            primero = repo.enviar(conv, pareja["usuario_profe"], "Hola grupo")
            repo.enviar(conv, pareja["usuario_alumno"], "Hola profe")
            vistos = repo.mensajes(alumno, conv, 0, 100)
            assert [m["cuerpo"] for m in vistos][:2] == ["Hola profe", "Hola grupo"]
            assert vistos[1]["de_profesor"] and vistos[0]["es_mio"]
            assert [m["cuerpo"] for m in repo.mensajes(alumno, conv, primero["mensaje_id"],
                                                       100)] == ["Hola profe"]

            chat = next(c for c in repo.chats_de_grupo(alumno)
                        if c["grupo_id"] == pareja["grupo_id"])
            assert chat["conversacion_id"] == conv and chat["no_leidos"] >= 1
            repo.marcar_leido(conv, pareja["usuario_alumno"])
            chat = next(c for c in repo.chats_de_grupo(alumno)
                        if c["grupo_id"] == pareja["grupo_id"])
            assert chat["no_leidos"] == 0 and chat["ultimo_mensaje"] == "Hola profe"

            with pytest.raises(psycopg.errors.UniqueViolation):
                cur.execute("INSERT INTO conversacion (tipo, grupo_id) VALUES ('grupo', %s)",
                            (pareja["grupo_id"],))
            raise Revertir


def test_directa_unica_solo_con_grupo_en_comun(bd_real, pareja):
    alumno, profe = quien(pareja, "alumno"), quien(pareja, "profe")
    with pytest.raises(Revertir):
        with bd_real.transaccion() as cur:
            repo = RepositorioMensajes(cur)
            assert repo.comparten_grupo(pareja["alumno_id"], pareja["profesor_id"])
            assert not repo.comparten_grupo(pareja["alumno_id"], 9_000_000_000)
            conv = repo.abrir_directa(pareja["alumno_id"], pareja["profesor_id"])
            assert repo.abrir_directa(pareja["alumno_id"], pareja["profesor_id"]) == conv
            assert any(d["conversacion_id"] == conv for d in repo.directas(alumno))
            assert any(d["conversacion_id"] == conv for d in repo.directas(profe))
            assert repo.mi_conversacion(profe, conv)["tipo"] == "directa"
            assert pareja["alumno_id"] in repo.nombres_de_mis_alumnos(pareja["profesor_id"])

            # Un alumno sin grupo con ese profe no la ve.
            otro = {"yo": 1, "alumno": 9_000_000_000, "profesor": None}
            assert repo.mi_conversacion(otro, conv) is None
            raise Revertir


@pytest.mark.parametrize("sql", [
    "INSERT INTO conversacion (tipo) VALUES ('directa')",
    "INSERT INTO conversacion (tipo, alumno_id) VALUES ('directa', %(alumno)s)",
    "INSERT INTO conversacion (tipo, grupo_id, alumno_id, profesor_id) "
    "VALUES ('grupo', %(grupo)s, %(alumno)s, %(profesor)s)",
], ids=["directa-sin-pareja", "directa-sin-profe", "grupo-con-pareja"])
def test_la_base_exige_la_pareja_solo_en_las_directas(bd_real, pareja, sql):
    # El error se atrapa dentro de la transacción: si sale de ella, la API lo traduce a
    # DatoInvalidoError (422) y ya no se ve que fue el CHECK de la base.
    with pytest.raises(Revertir):
        with bd_real.transaccion() as cur:
            with pytest.raises(psycopg.errors.CheckViolation):
                cur.execute(sql, {"alumno": pareja["alumno_id"],
                                  "profesor": pareja["profesor_id"],
                                  "grupo": pareja["grupo_id"]})
            raise Revertir
