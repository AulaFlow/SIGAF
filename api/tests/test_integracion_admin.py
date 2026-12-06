"""Rutas de administrador contra el esquema real (sigaf-db), sin dejar rastro.

Se conectan como sigaf_api_svc, igual que la API.
"""

import pytest

from app.dominio.excepciones import NoEncontradoError, ReglaDeNegocioError
from app.dominio.personas import Administrador
from app.esquemas.administrador import DatosDeAlumno
from app.repositorios.administrador import RepositorioAdministracion, RepositorioAdministrador
from app.repositorios.inscripciones import RepositorioInscripciones
from app.servicios.administrador import ServicioAdministrador
from tests.conftest import Revertir, solo_con_base

pytestmark = solo_con_base
ADMIN = Administrador(usuario_id=1, correo="admin@sigaf.test")


def test_centro_del_grupo_y_del_alumno(bd_real):
    with bd_real.transaccion(ADMIN) as cur:
        cur.execute("SELECT grupo_id, centro_academico_id FROM grupo LIMIT 1")
        grupo = cur.fetchone()
        cur.execute("""SELECT a.alumno_id, c.centro_academico_id FROM alumno a
                       JOIN carrera c ON c.carrera_id = a.carrera_id LIMIT 1""")
        alumno = cur.fetchone()
        repo = RepositorioAdministrador(cur)
        assert repo.centros_del_grupo(grupo["grupo_id"]) == [grupo["centro_academico_id"]]
        assert repo.centros_del_alumno(alumno["alumno_id"]) == [alumno["centro_academico_id"]]
        assert repo.centros_del_grupo(10**15) == []


def test_admin_inscribe_en_el_centro_del_grupo(bd_real):
    with pytest.raises(Revertir):
        with bd_real.transaccion(ADMIN) as cur:
            # Un alumno y un grupo de su carrera en el que no esté inscrito en esa materia.
            cur.execute("""
                SELECT a.alumno_id, g.grupo_id FROM alumno a
                JOIN materia m ON m.carrera_id = a.carrera_id
                JOIN grupo g ON g.materia_id = m.materia_id
                WHERE NOT EXISTS (
                    SELECT 1 FROM inscripcion i JOIN grupo g2 ON g2.grupo_id = i.grupo_id
                    WHERE i.alumno_id = a.alumno_id AND g2.materia_id = g.materia_id
                      AND g2.periodo_id = g.periodo_id AND i.estado = 'activa')
                  AND (SELECT count(*) FROM inscripcion i WHERE i.grupo_id = g.grupo_id
                       AND i.estado = 'activa') < g.cupo
                  -- db/16: periodo vigente y materia no aprobada
                  AND EXISTS (SELECT 1 FROM periodo p WHERE p.periodo_id = g.periodo_id
                              AND (now() AT TIME ZONE 'America/Mexico_City')::date
                                  BETWEEN p.fecha_inicio AND p.fecha_fin)
                  AND NOT EXISTS (
                      SELECT 1 FROM inscripcion i4 JOIN grupo g4 ON g4.grupo_id = i4.grupo_id
                      JOIN calificacion c ON c.inscripcion_id = i4.inscripcion_id
                      WHERE i4.alumno_id = a.alumno_id AND g4.materia_id = g.materia_id
                        AND c.tipo = 'final' AND c.validada AND c.valor >= 6)
                LIMIT 1""")
            par = cur.fetchone()
            if par is None:
                pytest.skip("no hay un par alumno-grupo libre en los datos de prueba")
            repo = RepositorioAdministrador(cur)
            assert repo.centros_del_grupo(par["grupo_id"])
            assert RepositorioInscripciones(cur).inscribir(par["alumno_id"], par["grupo_id"]) > 0
            raise Revertir


def test_horario_que_choca_con_otro_grupo_del_profesor_es_regla_de_negocio(bd_real):
    # db/18: el mismo horario en otro grupo del mismo profesor y periodo se rechaza.
    # Si el trigger fallara, Revertir deshace el horario: la prueba no deja rastro.
    with pytest.raises(ReglaDeNegocioError) as e:
        with bd_real.transaccion(ADMIN, centro_academico_id=1) as cur:
            cur.execute("""
                SELECT g2.grupo_id, h.dia_semana, h.hora_inicio, h.hora_fin
                FROM horario h
                JOIN grupo g  ON g.grupo_id = h.grupo_id
                JOIN grupo g2 ON g2.profesor_id = g.profesor_id AND g2.periodo_id = g.periodo_id
                             AND g2.grupo_id <> g.grupo_id
                             AND g2.centro_academico_id = g.centro_academico_id
                WHERE g.centro_academico_id = 1
                LIMIT 1""")
            caso = cur.fetchone()
            if caso is None:
                pytest.skip("no hay un profesor con dos grupos en el centro 1")
            RepositorioAdministracion(cur).insertar_horario(
                caso["grupo_id"], caso["dia_semana"], caso["hora_inicio"], caso["hora_fin"], None)
            raise Revertir
    assert e.value.mensaje.startswith("El profesor ya tiene el grupo ")


def test_alumno_inexistente_es_404(bd_real):
    with pytest.raises(NoEncontradoError):
        ServicioAdministrador(bd_real).datos_alumno(ADMIN, 10**15)


def test_admin_lee_datos_personales(bd_real):
    with bd_real.transaccion(ADMIN) as cur:
        # La API no lee alumno_datos_personales directo (S4): el id sale de alumno.
        cur.execute("SELECT alumno_id FROM alumno ORDER BY alumno_id LIMIT 1")
        alumno_id = cur.fetchone()["alumno_id"]
    datos = ServicioAdministrador(bd_real).datos_alumno(ADMIN, alumno_id)
    assert isinstance(datos, DatosDeAlumno) and datos.nombre and datos.apellidos
