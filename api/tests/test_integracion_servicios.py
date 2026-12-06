"""El SQL de repositorios y servicios contra el esquema real (sigaf-db).

Las lecturas usan los servicios tal cual. Las escrituras usan los repositorios
dentro de una transacción que termina en rollback: no dejan rastro.
"""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from app.dominio.excepciones import NoEncontradoError, ReglaDeNegocioError
from app.dominio.personas import Alumno, Profesor
from app.esquemas.alumno import Pendiente
from app.esquemas.asistencias import hoy_escolar
from app.esquemas.entregas import EntregaNueva, EntregaRegistrada
from app.esquemas.examenes import ExamenNuevo
from app.esquemas.tareas import Tarea, TareaNueva
from app.repositorios.alumno import RepositorioAlumno
from app.repositorios.asistencias import RepositorioAsistencias
from app.repositorios.entregas import RepositorioEntregas
from app.repositorios.examenes import RepositorioExamenes
from app.repositorios.inscripciones import RepositorioInscripciones
from app.repositorios.profesor import RepositorioProfesor
from app.servicios.alumno import ServicioAlumno
from app.servicios.profesor import ServicioProfesor
from tests.conftest import Revertir, solo_con_base

pytestmark = solo_con_base


@pytest.fixture(scope="module")
def alumno(bd_real) -> Alumno:
    with bd_real.transaccion() as cur:
        cur.execute("""SELECT a.alumno_id, a.usuario_id FROM alumno a
                       JOIN inscripcion i ON i.alumno_id = a.alumno_id AND i.estado = 'activa'
                       ORDER BY a.alumno_id LIMIT 1""")
        fila = cur.fetchone()
    return Alumno(fila["usuario_id"], "alumno@sigaf.test", fila["alumno_id"])


@pytest.fixture(scope="module")
def profesor_y_grupo(bd_real) -> tuple[Profesor, int]:
    with bd_real.transaccion() as cur:
        cur.execute("""SELECT p.profesor_id, p.usuario_id, g.grupo_id
                       FROM profesor p
                       JOIN grupo g ON g.profesor_id = p.profesor_id
                       JOIN inscripcion i ON i.grupo_id = g.grupo_id AND i.estado = 'activa'
                       ORDER BY g.grupo_id DESC LIMIT 1""")
        fila = cur.fetchone()
    return Profesor(fila["usuario_id"], "profe@sigaf.test", fila["profesor_id"]), fila["grupo_id"]


# ---- lecturas del alumno ------------------------------------------------------
def test_boleta_y_situacion(bd_real, alumno):
    srv = ServicioAlumno(bd_real)
    assert len(srv.boleta(alumno)) >= 1
    assert srv.situacion(alumno).materias_aprobadas >= 0


def test_pendientes_solo_los_que_aun_se_pueden_entregar(bd_real, alumno):
    ahora = datetime.now(UTC)
    for p in ServicioAlumno(bd_real).pendientes(alumno):
        assert isinstance(p, Pendiente)
        assert p.cierre_entrega > ahora
        assert p.solo_tardia == (p.fecha_limite < ahora)


def test_mis_datos(bd_real, alumno):
    try:
        datos = ServicioAlumno(bd_real).mis_datos(alumno)
    except NoEncontradoError:
        pytest.skip("ese alumno no tiene datos personales cargados")
    assert datos.alumno_id == alumno.alumno_id and datos.nombre


# ---- lecturas del profesor ----------------------------------------------------
def test_grupos_y_alumnos_del_profesor(bd_real, profesor_y_grupo):
    profesor, grupo_id = profesor_y_grupo
    srv = ServicioProfesor(bd_real)
    assert grupo_id in {g.grupo_id for g in srv.grupos(profesor)}
    assert isinstance(srv.alumnos_de_grupo(profesor, grupo_id), list)


def test_grupo_ajeno_no_se_ve(bd_real, profesor_y_grupo):
    profesor, _ = profesor_y_grupo
    with pytest.raises(NoEncontradoError):
        ServicioProfesor(bd_real).alumnos_de_grupo(profesor, 9_000_000_000)


# ---- escrituras (todas con rollback) --------------------------------------------
def test_tarea_entrega_y_calificaciones_sin_dejar_rastro(bd_real, profesor_y_grupo):
    profesor, grupo_id = profesor_y_grupo
    limite = datetime.now(UTC) + timedelta(days=2)
    with pytest.raises(Revertir):
        with bd_real.transaccion(profesor) as cur:
            repo = RepositorioProfesor(cur)

            # 1. Sin margen: la base pone el DEFAULT de 48 h (db/07).
            nueva = TareaNueva(titulo="IT", fecha_limite=limite)
            tarea = Tarea(**repo.crear_tarea(grupo_id, nueva))
            assert tarea.margen_tardia_horas == 48.0
            assert tarea.cierre_entrega == tarea.fecha_limite + timedelta(hours=48)

            # 2. Con margen 0.
            cero = Tarea(**repo.crear_tarea(
                grupo_id, TareaNueva(titulo="IT0", fecha_limite=limite, margen_tardia_horas=0)))
            assert cero.margen_tardia_horas == 0.0

            # 3. Un alumno del grupo entrega: la base pone entregada_en y estado.
            cur.execute("SELECT alumno_id FROM inscripcion WHERE grupo_id = %s "
                        "AND estado = 'activa' LIMIT 1", (grupo_id,))
            alumno_id = cur.fetchone()["alumno_id"]
            entregas = RepositorioEntregas(cur)
            inscripcion_id = entregas.inscripcion_para_tarea(tarea.tarea_id, alumno_id)
            entrega = EntregaRegistrada(**entregas.registrar(
                tarea.tarea_id, inscripcion_id,
                EntregaNueva(archivo_ruta="entregas/it.pdf", archivo_tamano_bytes=10,
                             archivo_tipo="application/pdf")))
            assert entrega.estado == "a_tiempo"

            # 4. El profesor la califica (solo si es de su grupo).
            calificada = repo.calificar_entrega(profesor.profesor_id, entrega.entrega_id, 9, "ok")
            assert calificada["calificacion"] == 9
            assert repo.calificar_entrega(profesor.profesor_id + 10**9, entrega.entrega_id,
                                          9, None) is None

            # 5. Calificación de un parcial (el tipo que aún no tenga esa inscripción).
            cur.execute("""SELECT t.tipo FROM unnest(ARRAY['parcial1','parcial2','parcial3',
                           'final']) AS t(tipo) WHERE NOT EXISTS (SELECT 1 FROM calificacion c
                           WHERE c.inscripcion_id = %s AND c.tipo = t.tipo) LIMIT 1""",
                        (inscripcion_id,))
            libre = cur.fetchone()
            if libre is not None:
                fila = repo.registrar_calificacion(profesor.profesor_id, inscripcion_id,
                                                   libre["tipo"], 8)
                assert fila["valor"] == 8 and fila["validada"] is False
            raise Revertir


def test_validar_final_la_muestra_en_boleta_y_situacion(bd_real, profesor_y_grupo):
    profesor, _ = profesor_y_grupo
    with pytest.raises(Revertir):
        with bd_real.transaccion(profesor) as cur:
            repo = RepositorioProfesor(cur)
            # Una inscripción activa de sus grupos que todavía no tenga final (la API no
            # puede borrar calificaciones, así que no se "limpia" una que ya exista)
            cur.execute("""SELECT i.inscripcion_id, i.alumno_id FROM inscripcion i
                           JOIN grupo g ON g.grupo_id = i.grupo_id
                           WHERE g.profesor_id = %s AND i.estado = 'activa'
                             AND NOT EXISTS (SELECT 1 FROM calificacion c
                                             WHERE c.inscripcion_id = i.inscripcion_id
                                               AND c.tipo = 'final')
                           LIMIT 1""", (profesor.profesor_id,))
            ins = cur.fetchone()
            if ins is None:
                pytest.skip("todas las inscripciones del profesor ya tienen final")

            def final_en_boleta():
                cur.execute("SELECT final FROM v_boleta WHERE inscripcion_id = %s",
                            (ins["inscripcion_id"],))
                return cur.fetchone()["final"]

            def aprobadas():
                cur.execute("SELECT materias_aprobadas FROM v_situacion_academica "
                            "WHERE alumno_id = %s", (ins["alumno_id"],))
                return cur.fetchone()["materias_aprobadas"]

            final = repo.registrar_calificacion(profesor.profesor_id, ins["inscripcion_id"],
                                                "final", 9)
            assert final["validada"] is False
            antes = aprobadas()
            assert final_en_boleta() is None                       # sin validar no se ve

            # Otro profesor no la puede validar
            assert repo.validar_calificacion_final(profesor.profesor_id + 10**9,
                                                   final["calificacion_id"]) is None
            # Un parcial no se valida por esta ruta
            cur.execute("""SELECT c.calificacion_id FROM calificacion c
                           JOIN inscripcion i ON i.inscripcion_id = c.inscripcion_id
                           JOIN grupo g ON g.grupo_id = i.grupo_id
                           WHERE g.profesor_id = %s AND c.tipo <> 'final' LIMIT 1""",
                        (profesor.profesor_id,))
            parcial = cur.fetchone()
            if parcial is not None:
                assert repo.validar_calificacion_final(profesor.profesor_id,
                                                       parcial["calificacion_id"]) is None

            # Antes de validar se puede corregir (solo el profesor del grupo la ve)
            assert repo.calificacion_del_profesor(profesor.profesor_id + 10**9,
                                                  final["calificacion_id"]) is None
            assert repo.calificacion_del_profesor(profesor.profesor_id,
                                                  final["calificacion_id"])["validada"] is False
            corregida = repo.corregir_calificacion(final["calificacion_id"], 9.5)
            assert float(corregida["valor"]) == 9.5

            validada = repo.validar_calificacion_final(profesor.profesor_id,
                                                       final["calificacion_id"])
            assert validada["validada"] is True and validada["tipo"] == "final"
            assert final_en_boleta() == 9.5                        # ahora sí, ya corregida
            # Validada ya no se corrige: el WHERE del UPDATE la deja fuera
            assert repo.corregir_calificacion(final["calificacion_id"], 5) is None
            assert final_en_boleta() == 9.5
            assert aprobadas() == antes + 1                         # y cuenta como aprobada
            # Validar otra vez no es error
            assert repo.validar_calificacion_final(profesor.profesor_id,
                                                   final["calificacion_id"])["validada"] is True
            # Con la inscripción dada de baja ya no se puede validar
            cur.execute("UPDATE inscripcion SET estado = 'baja' WHERE inscripcion_id = %s",
                        (ins["inscripcion_id"],))
            assert repo.validar_calificacion_final(profesor.profesor_id,
                                                   final["calificacion_id"]) is None
            raise Revertir


def test_inscribir_con_el_procedimiento(bd_real):
    with pytest.raises(Revertir):
        with bd_real.transaccion() as cur:
            cur.execute("""
                SELECT a.alumno_id, g.grupo_id
                FROM alumno a
                JOIN materia m ON m.carrera_id = a.carrera_id
                JOIN grupo g   ON g.materia_id = m.materia_id
                WHERE NOT EXISTS (SELECT 1 FROM inscripcion i JOIN grupo g2 USING (grupo_id)
                                  WHERE i.alumno_id = a.alumno_id AND i.estado = 'activa'
                                    AND g2.materia_id = g.materia_id
                                    AND g2.periodo_id = g.periodo_id)
                  AND (SELECT count(*) FROM inscripcion i3
                       WHERE i3.grupo_id = g.grupo_id AND i3.estado = 'activa') < g.cupo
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
            caso = cur.fetchone()
            if caso is None:
                pytest.skip("no hay un alumno libre para inscribir")
            try:
                inscripcion_id = RepositorioInscripciones(cur).inscribir(caso["alumno_id"],
                                                                         caso["grupo_id"])
            except ReglaDeNegocioError as e:    # p. ej. grupo sin cupo: también es válido
                pytest.skip(f"el procedimiento lo rechazó: {e.mensaje}")
            assert inscripcion_id > 0
            raise Revertir


def test_inscribir_en_periodo_no_vigente_es_regla_de_negocio(bd_real):
    # db/16: un grupo de un periodo que ya terminó (o no empieza) se rechaza.
    # La API traduce el error al salir de transaccion() (y ahí hace ROLLBACK): por eso
    # pytest.raises envuelve toda la transacción.
    with pytest.raises(ReglaDeNegocioError) as e:
        with bd_real.transaccion() as cur:
            cur.execute("""
                SELECT a.alumno_id, g.grupo_id
                FROM alumno a
                JOIN materia m ON m.carrera_id = a.carrera_id
                JOIN grupo g   ON g.materia_id = m.materia_id
                JOIN periodo p ON p.periodo_id = g.periodo_id
                WHERE (now() AT TIME ZONE 'America/Mexico_City')::date
                      NOT BETWEEN p.fecha_inicio AND p.fecha_fin
                LIMIT 1""")
            caso = cur.fetchone()
            if caso is None:
                pytest.skip("no hay grupos de periodos pasados o futuros")
            RepositorioInscripciones(cur).inscribir(caso["alumno_id"], caso["grupo_id"])
    assert e.value.mensaje == "El periodo no está vigente"


def test_inscribir_materia_aprobada_es_regla_de_negocio(bd_real):
    # db/16: si ya tiene la final validada >= 6 en esa materia, no la vuelve a cursar.
    with pytest.raises(ReglaDeNegocioError) as e:
        with bd_real.transaccion() as cur:
            cur.execute("""
                SELECT i.alumno_id, g2.grupo_id
                FROM calificacion c
                JOIN inscripcion i ON i.inscripcion_id = c.inscripcion_id
                JOIN grupo g       ON g.grupo_id = i.grupo_id
                JOIN grupo g2      ON g2.materia_id = g.materia_id
                JOIN periodo p     ON p.periodo_id = g2.periodo_id
                WHERE c.tipo = 'final' AND c.validada AND c.valor >= 6
                  AND (now() AT TIME ZONE 'America/Mexico_City')::date
                      BETWEEN p.fecha_inicio AND p.fecha_fin
                LIMIT 1""")
            caso = cur.fetchone()
            if caso is None:
                pytest.skip("no hay una materia aprobada con grupo en el periodo vigente")
            RepositorioInscripciones(cur).inscribir(caso["alumno_id"], caso["grupo_id"])
    assert e.value.mensaje == "La materia ya está aprobada"


def test_tareas_entregas_y_tarea_del_alumno_sin_dejar_rastro(bd_real, profesor_y_grupo):
    # Rutas nuevas (#7): el profesor ve sus tareas y entregas; el alumno, su tarea.
    profesor, grupo_id = profesor_y_grupo
    with pytest.raises(Revertir):
        with bd_real.transaccion(profesor) as cur:
            repo = RepositorioProfesor(cur)
            tarea = Tarea(**repo.crear_tarea(grupo_id, TareaNueva(
                titulo="IT-ver", descripcion="Detalle", fecha_limite=datetime.now(UTC)
                + timedelta(days=2))))
            cur.execute("SELECT alumno_id FROM inscripcion WHERE grupo_id = %s "
                        "AND estado = 'activa' LIMIT 1", (grupo_id,))
            alumno_id = cur.fetchone()["alumno_id"]
            entregas = RepositorioEntregas(cur)
            inscripcion_id = entregas.inscripcion_para_tarea(tarea.tarea_id, alumno_id)
            entrega = entregas.registrar(tarea.tarea_id, inscripcion_id, EntregaNueva())

            assert repo.tarea_es_suya(tarea.tarea_id, profesor.profesor_id)
            assert not repo.tarea_es_suya(tarea.tarea_id, profesor.profesor_id + 10**9)
            fila = next(t for t in repo.tareas_de_grupo(grupo_id)
                        if t["tarea_id"] == tarea.tarea_id)
            assert (fila["entregas"], fila["sin_calificar"]) == (1, 1)
            vistas = repo.entregas_de_tarea(profesor.profesor_id, tarea.tarea_id)
            assert [v["entrega_id"] for v in vistas] == [entrega["entrega_id"]]

            suya = RepositorioAlumno(cur).tarea(alumno_id, tarea.tarea_id)
            assert suya["descripcion"] == "Detalle"
            assert suya["entrega_id"] == entrega["entrega_id"]
            assert RepositorioAlumno(cur).tarea(alumno_id + 10**9, tarea.tarea_id) is None
            raise Revertir


def test_asistencias_y_mis_entregas_sin_dejar_rastro(bd_real, profesor_y_grupo):
    # Asistencias y "mis entregas" (#7) contra el esquema real, con rollback.
    profesor, grupo_id = profesor_y_grupo
    hoy = hoy_escolar()   # el día en México, como el trigger de db/11
    with pytest.raises(Revertir):
        with bd_real.transaccion(profesor) as cur:
            cur.execute("SELECT alumno_id FROM inscripcion WHERE grupo_id = %s "
                        "AND estado = 'activa' LIMIT 1", (grupo_id,))
            alumno_id = cur.fetchone()["alumno_id"]
            asis = RepositorioAsistencias(cur)
            assert asis.registrar(grupo_id, alumno_id, hoy, "falta")
            assert asis.registrar(grupo_id, alumno_id, hoy, "retardo")     # se corrige
            assert not asis.registrar(grupo_id, alumno_id + 10**9, hoy, "falta")
            lista = {f["alumno_id"]: f["estado"] for f in asis.del_grupo(
                profesor.profesor_id, grupo_id, hoy)}
            assert lista[alumno_id] == "retardo"
            suyas = [f for f in asis.del_alumno(alumno_id) if f["fecha"] == hoy]
            assert [f["estado"] for f in suyas] == ["retardo"]
            assert suyas[0]["porcentaje_materia"] is not None

            tarea = Tarea(**RepositorioProfesor(cur).crear_tarea(grupo_id, TareaNueva(
                titulo="IT-mis", fecha_limite=datetime.now(UTC) + timedelta(days=1))))
            entregas = RepositorioEntregas(cur)
            inscripcion_id = entregas.inscripcion_para_tarea(tarea.tarea_id, alumno_id)
            entrega = entregas.registrar(tarea.tarea_id, inscripcion_id, EntregaNueva())
            mias = RepositorioAlumno(cur).mis_entregas(alumno_id)
            assert mias[0]["entrega_id"] == entrega["entrega_id"]
            raise Revertir


def test_mis_materias_y_perfil_del_profe(bd_real, alumno):
    srv = ServicioAlumno(bd_real)
    materias = srv.mis_materias(alumno)
    assert materias and all(m.profesor.correo for m in materias)
    perfil = srv.perfil_de_profesor(alumno, materias[0].profesor.profesor_id)
    assert perfil.materias_en_comun and perfil.correo == materias[0].profesor.correo
    with pytest.raises(NoEncontradoError):
        srv.perfil_de_profesor(alumno, 9_000_000_000)


def test_examen_en_linea_todo_o_nada_y_un_intento_sin_dejar_rastro(bd_real, profesor_y_grupo):
    # Exámenes en línea (#7, db/10): la base califica todo o nada por pregunta (0-10) y
    # su trigger impide un segundo intento.
    profesor, grupo_id = profesor_y_grupo
    ahora = datetime.now(UTC)
    nuevo = ExamenNuevo(titulo="IT-examen", abre_en=ahora - timedelta(hours=1),
                        cierra_en=ahora + timedelta(hours=1), preguntas=[
                            {"enunciado": f"P{n}", "opciones": [
                                {"texto": "si", "es_correcta": True},
                                {"texto": "tambien", "es_correcta": True},
                                {"texto": "no"}]}
                            for n in (1, 2)])
    with pytest.raises(Revertir):
        with bd_real.transaccion(profesor) as cur:
            repo = RepositorioExamenes(cur)
            examen_id = repo.crear(grupo_id, nuevo)["examen_id"]
            assert repo.es_del_profesor(examen_id, profesor.profesor_id)
            cur.execute("SELECT alumno_id FROM inscripcion WHERE grupo_id = %s "
                        "AND estado = 'activa' LIMIT 1", (grupo_id,))
            alumno_id = cur.fetchone()["alumno_id"]

            fila = repo.uno(alumno_id, examen_id)
            assert fila["estado"] == "abierto" and not fila["enviado"]
            preguntas = repo.preguntas(examen_id)
            p1, p2 = sorted({f["pregunta_id"] for f in preguntas})
            bien = {p: [f["opcion_id"] for f in preguntas
                        if f["pregunta_id"] == p and f["es_correcta"]] for p in (p1, p2)}
            mal = {f["pregunta_id"]: f["opcion_id"] for f in preguntas if not f["es_correcta"]}

            intento = repo.nuevo_intento(examen_id, fila["inscripcion_id"])
            assert not repo.guardar_respuesta(intento, examen_id, p1, mal[p2])  # de otra
            for o in bien[p1]:                                  # p1: exactas -> vale
                assert repo.guardar_respuesta(intento, examen_id, p1, o)
            assert repo.guardar_respuesta(intento, examen_id, p2, bien[p2][0])  # p2: incompleta
            repo.enviar(intento)

            fila = repo.uno(alumno_id, examen_id)
            assert fila["enviado"] and fila["puntaje"] == 5
            assert repo.elegidas(intento) == {p1: bien[p1], p2: [bien[p2][0]]}
            del_grupo = [x for x in repo.de_grupo(grupo_id) if x["examen_id"] == examen_id]
            assert del_grupo[0]["enviados"] == 1 and del_grupo[0]["preguntas"] == 2
            suyo = [r for r in repo.resultados(profesor.profesor_id, examen_id)
                    if r["alumno_id"] == alumno_id]
            assert suyo[0]["puntaje"] == 5

            with pytest.raises(psycopg.Error, match="máximo"):
                repo.nuevo_intento(examen_id, fila["inscripcion_id"])
            raise Revertir


def test_examen_de_archivo_entrega_y_calificacion_sin_dejar_rastro(bd_real, profesor_y_grupo):
    profesor, grupo_id = profesor_y_grupo
    ahora = datetime.now(UTC)
    nuevo = ExamenNuevo(tipo="archivo", titulo="IT-archivo", abre_en=ahora - timedelta(hours=1),
                        cierra_en=ahora + timedelta(hours=1),
                        archivo={"archivo_ruta": "examenes/it.pdf",
                                 "archivo_tamano_bytes": 2048,
                                 "archivo_tipo": "application/pdf"})
    with pytest.raises(Revertir):
        with bd_real.transaccion(profesor) as cur:
            repo = RepositorioExamenes(cur)
            examen_id = repo.crear(grupo_id, nuevo)["examen_id"]
            cur.execute("SELECT alumno_id FROM inscripcion WHERE grupo_id = %s "
                        "AND estado = 'activa' LIMIT 1", (grupo_id,))
            alumno_id = cur.fetchone()["alumno_id"]
            fila = repo.uno(alumno_id, examen_id)
            assert fila["tipo"] == "archivo" and fila["archivo_ruta"] == "examenes/it.pdf"

            entrega = repo.entregar(examen_id, fila["inscripcion_id"], EntregaNueva(
                archivo_ruta="respuestas/it.pdf", archivo_tamano_bytes=10))
            assert entrega["calificacion"] is None
            sin = [x for x in repo.de_grupo(grupo_id) if x["examen_id"] == examen_id][0]
            assert (sin["enviados"], sin["sin_calificar"]) == (1, 1)

            calificada = repo.calificar_entrega(profesor.profesor_id,
                                                entrega["entrega_examen_id"], 9, "Bien")
            assert calificada["calificacion"] == 9
            assert repo.calificar_entrega(profesor.profesor_id + 10**9,
                                          entrega["entrega_examen_id"], 9, None) is None
            fila = repo.uno(alumno_id, examen_id)
            assert fila["enviado"] and fila["puntaje"] == 9
            suyo = [r for r in repo.resultados(profesor.profesor_id, examen_id)
                    if r["alumno_id"] == alumno_id]
            assert suyo[0]["entrega_examen_id"] == entrega["entrega_examen_id"]

            with pytest.raises(psycopg.Error, match="archivo"):
                repo.nuevo_intento(examen_id, fila["inscripcion_id"])
            raise Revertir


def test_la_base_rechaza_asistencia_con_fecha_futura(bd_real, profesor_y_grupo):
    # db/11 (hallazgo de Salvador en el #45): aunque alguien se salte la API.
    profesor, grupo_id = profesor_y_grupo
    with pytest.raises(Revertir):
        with bd_real.transaccion(profesor) as cur:
            cur.execute("SELECT alumno_id FROM inscripcion WHERE grupo_id = %s "
                        "AND estado = 'activa' LIMIT 1", (grupo_id,))
            alumno_id = cur.fetchone()["alumno_id"]
            asis = RepositorioAsistencias(cur)
            assert asis.registrar(grupo_id, alumno_id, hoy_escolar(), "presente")
            with pytest.raises(psycopg.Error, match="fecha futura"):
                asis.registrar(grupo_id, alumno_id, hoy_escolar() + timedelta(days=1), "falta")
            raise Revertir
