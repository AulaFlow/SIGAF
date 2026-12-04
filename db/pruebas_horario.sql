-- =====================================================================
-- SIGAF · db/pruebas_horario.sql
-- Pruebas de 18_choques_horario.sql: la base rechaza (1) un profesor con dos
-- grupos que se enciman y (2) un alumno con dos grupos activos que se enciman,
-- en el mismo periodo. Datos propios (periodo, materias y profesores nuevos).
-- Correr DESPUÉS de pruebas.sql (usa su carrera ISC y sus alumnos), como superusuario.
-- Cada prueba usa ASSERT: si una regla no se cumple, el script se detiene.
-- =====================================================================
SET search_path TO sigaf, public;
\echo '== Pruebas de choques de horario (18) =='

INSERT INTO periodo (clave, fecha_inicio, fecha_fin) VALUES
    ('H-ACTUAL', (now() AT TIME ZONE 'America/Mexico_City')::date - 30,
                 (now() AT TIME ZONE 'America/Mexico_City')::date + 60),
    ('H-OTRO',   (now() AT TIME ZONE 'America/Mexico_City')::date + 90,
                 (now() AT TIME ZONE 'America/Mexico_City')::date + 200);

INSERT INTO materia (carrera_id, clave, nombre, creditos, semestre_sugerido) VALUES
    (1, 'H-801', 'Compiladores', 8, 8), (1, 'H-802', 'Redes II', 8, 8),
    (1, 'H-803', 'Seguridad', 8, 8),    (1, 'H-804', 'Ética', 6, 8),
    (1, 'H-805', 'Graficación', 8, 8);

INSERT INTO usuario (correo, hash_contrasena, rol_id) VALUES
    ('profe-hx@sigaf.test', 'sin-acceso', 2), ('profe-hy@sigaf.test', 'sin-acceso', 2),
    ('profe-hz@sigaf.test', 'sin-acceso', 2);
INSERT INTO profesor (usuario_id, centro_academico_id, num_empleado, nombre, apellidos)
SELECT usuario_id, 1, 'E-' || upper(substr(correo, 7, 2)), 'Prueba', 'Horario'
FROM usuario WHERE correo LIKE 'profe-h_@sigaf.test';

-- Ayudas: profesor por letra, grupo nuevo, horario nuevo, y "esto debe fallar con este mensaje".
CREATE FUNCTION pg_temp.prof(p_letra TEXT) RETURNS BIGINT LANGUAGE sql AS
    $$ SELECT profesor_id FROM sigaf.profesor WHERE num_empleado = 'E-' || p_letra $$;

CREATE FUNCTION pg_temp.grupo(p_materia TEXT, p_prof TEXT, p_clave TEXT, p_periodo TEXT DEFAULT 'H-ACTUAL')
RETURNS BIGINT LANGUAGE sql AS $$
    INSERT INTO sigaf.grupo (materia_id, profesor_id, periodo_id, clave, cupo)
    SELECT m.materia_id, pg_temp.prof(p_prof), p.periodo_id, p_clave, 30
    FROM sigaf.materia m, sigaf.periodo p WHERE m.clave = p_materia AND p.clave = p_periodo
    RETURNING grupo_id $$;

CREATE FUNCTION pg_temp.g(p_clave TEXT) RETURNS BIGINT LANGUAGE sql AS
    $$ SELECT grupo_id FROM sigaf.grupo WHERE clave = p_clave AND materia_id IN
       (SELECT materia_id FROM sigaf.materia WHERE clave LIKE 'H-%') $$;

CREATE FUNCTION pg_temp.horario(p_grupo BIGINT, p_dia INT, p_ini TIME, p_fin TIME)
RETURNS BIGINT LANGUAGE sql AS $$
    INSERT INTO sigaf.horario (grupo_id, dia_semana, hora_inicio, hora_fin)
    VALUES (p_grupo, p_dia, p_ini, p_fin) RETURNING horario_id $$;

CREATE FUNCTION pg_temp.rechaza(p_sql TEXT, p_mensaje TEXT) RETURNS BOOLEAN
LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE p_sql;
    RETURN FALSE;                                   -- pasó: no lo rechazó
EXCEPTION WHEN SQLSTATE 'P0001' THEN
    IF SQLERRM NOT LIKE p_mensaje THEN
        RAISE EXCEPTION 'Mensaje equivocado: "%" (esperaba "%")', SQLERRM, p_mensaje;
    END IF;
    RETURN TRUE;
END $$;

-- Grupos (profesor HX salvo donde se indica):
--   HA: H-801, HX, lunes 09-11       HB: H-802, HX, sin horario aún
--   HC: H-803, HY, lunes 09-11       HO: H-804, HX, otro periodo, lunes 09-11
SELECT pg_temp.grupo('H-801', 'HX', 'HA'), pg_temp.grupo('H-802', 'HX', 'HB'),
       pg_temp.grupo('H-803', 'HY', 'HC'), pg_temp.grupo('H-804', 'HX', 'HO', 'H-OTRO');
SELECT pg_temp.horario(pg_temp.g('HA'), 1, '09:00', '11:00'),
       pg_temp.horario(pg_temp.g('HC'), 1, '09:00', '11:00'),   -- otro profesor: no choca
       pg_temp.horario(pg_temp.g('HO'), 1, '09:00', '11:00');   -- otro periodo: no choca

-- H1. Profesor: dos grupos que se enciman en el mismo periodo
DO $$
BEGIN
    ASSERT pg_temp.rechaza(format('SELECT pg_temp.horario(%s, 1, ''10:00'', ''12:00'')', pg_temp.g('HB')),
        'El profesor ya tiene el grupo HA de H-801 el lunes de 09:00 a 11:00 en ese periodo'),
        'dejó encimar dos grupos del mismo profesor';
    -- Contenido por completo (08-12 cubre 09-11) también es choque
    ASSERT pg_temp.rechaza(format('SELECT pg_temp.horario(%s, 1, ''08:00'', ''12:00'')', pg_temp.g('HB')),
        'El profesor ya tiene el grupo HA%'), 'un horario que contiene al otro también choca';
    ASSERT (SELECT count(*) FROM horario WHERE grupo_id = pg_temp.g('HB')) = 0, 'quedó un horario rechazado';
    RAISE NOTICE 'H1 OK: profesor con dos grupos encimados -> rechazado';
END $$;

-- H2. Lo que NO es choque: termina cuando empieza el otro, otro día, otro periodo, otro profesor
DO $$
BEGIN
    PERFORM pg_temp.horario(pg_temp.g('HB'), 1, '11:00', '13:00');   -- borde: 09-11 y 11-13
    PERFORM pg_temp.horario(pg_temp.g('HB'), 2, '09:00', '11:00');   -- martes
    ASSERT (SELECT count(*) FROM horario WHERE grupo_id = pg_temp.g('HB')) = 2, 'faltan horarios de HB';
    RAISE NOTICE 'H2 OK: bordes, otro día, otro periodo (HO) y otro profesor (HC) se aceptan';
END $$;

-- H3. Cambiar un horario (UPDATE) o el profesor de un grupo también se revisa
DO $$
BEGIN
    ASSERT pg_temp.rechaza(format('UPDATE horario SET hora_inicio = ''10:00'' WHERE grupo_id = %s AND dia_semana = 1',
                                  pg_temp.g('HB')),
        'El profesor ya tiene el grupo HA de H-801 el lunes de 09:00 a 11:00 en ese periodo'),
        'un UPDATE de horario se saltó la regla';
    ASSERT pg_temp.rechaza(format('UPDATE grupo SET profesor_id = %s WHERE grupo_id = %s',
                                  pg_temp.prof('HX'), pg_temp.g('HC')),
        'El profesor ya tiene el grupo HA de H-801 el lunes de 09:00 a 11:00 en ese periodo'),
        'cambiar el profesor a uno ocupado se aceptó';
    UPDATE grupo SET profesor_id = pg_temp.prof('HZ') WHERE grupo_id = pg_temp.g('HC');  -- libre: sí
    UPDATE grupo SET cupo = 31 WHERE grupo_id = pg_temp.g('HA');                         -- no toca horario
    RAISE NOTICE 'H3 OK: UPDATE de horario y cambio de profesor revisados';
END $$;

-- H4. Alumno: inscribirse (sp_inscribir_alumno) a un grupo que choca con otro suyo activo
--     HD: H-805, profesor HY (libre), lunes 09:30-10:30: dentro de HA (09-11), antes de HB (11-13)
DO $$
DECLARE v_ins BIGINT;
BEGIN
    PERFORM pg_temp.grupo('H-805', 'HY', 'HD');
    PERFORM pg_temp.horario(pg_temp.g('HD'), 1, '09:30', '10:30');
    CALL sp_inscribir_alumno(2, pg_temp.g('HA'), v_ins);                 -- lunes 09-11
    ASSERT pg_temp.rechaza(format('CALL sp_inscribir_alumno(2, %s, NULL)', pg_temp.g('HD')),
        'El horario del grupo choca con el grupo HA de H-801 del alumno (lunes de 09:00 a 11:00)'),
        'dejó inscribir a un alumno en dos grupos encimados';
    ASSERT NOT EXISTS (SELECT 1 FROM inscripcion WHERE alumno_id = 2 AND grupo_id = pg_temp.g('HD')),
        'quedó la inscripción rechazada';
    ASSERT NOT EXISTS (SELECT 1 FROM notificacion
                       WHERE tipo = 'inscripcion' AND referencia_id = pg_temp.g('HD')),
        'quedó la notificación de la inscripción rechazada';
    CALL sp_inscribir_alumno(2, pg_temp.g('HB'), v_ins);                 -- lunes 11-13 y martes: borde
    ASSERT v_ins IS NOT NULL, 'no inscribió en un grupo sin choque';
    RAISE NOTICE 'H4 OK: inscripción encimada rechazada, sin rastro; sin choque sí inscribe';
END $$;

-- H5. Baja y reactivación: un grupo en baja no cuenta; reactivarlo se revisa
DO $$
DECLARE v_ins BIGINT;
BEGIN
    UPDATE inscripcion SET estado = 'baja' WHERE alumno_id = 2 AND grupo_id = pg_temp.g('HA');
    CALL sp_inscribir_alumno(2, pg_temp.g('HD'), v_ins);                 -- HA ya no cuenta
    ASSERT v_ins IS NOT NULL, 'una inscripción en baja siguió contando';
    ASSERT pg_temp.rechaza(format('UPDATE inscripcion SET estado = ''activa'' WHERE alumno_id = 2 AND grupo_id = %s',
                                  pg_temp.g('HA')),
        'El horario del grupo choca con el grupo HD de H-805 del alumno (lunes de 09:30 a 10:30)'),
        'reactivar una inscripción encimada se aceptó';
    RAISE NOTICE 'H5 OK: la baja no cuenta y reactivar se revisa';
END $$;

-- H6. Agregar un horario a un grupo con inscritos: no puede encimar sus otros grupos.
--     El alumno 2 está activo en HB (profesor HX) y en HD (profesor HY).
DO $$
BEGIN
    PERFORM pg_temp.horario(pg_temp.g('HD'), 5, '07:00', '09:00');      -- viernes: libre para todos
    ASSERT pg_temp.rechaza(format('SELECT pg_temp.horario(%s, 5, ''08:00'', ''10:00'')', pg_temp.g('HB')),
        'El horario choca con otro grupo de 1 alumno(s) inscrito(s) en este grupo'),
        'un horario nuevo dejó a un inscrito con dos grupos encimados';
    PERFORM pg_temp.horario(pg_temp.g('HB'), 5, '09:00', '11:00');      -- borde con 07-09: sí
    RAISE NOTICE 'H6 OK: horario nuevo que encima a un inscrito -> rechazado; en el borde, aceptado';
END $$;

-- H7. Con los permisos de la API (sigaf_api) la regla corre igual
BEGIN;
SET LOCAL ROLE sigaf_api;
SET LOCAL search_path TO sigaf, public;
DO $$
DECLARE v_hb BIGINT := (SELECT g.grupo_id FROM sigaf.grupo g JOIN sigaf.periodo p USING (periodo_id)
                        WHERE g.clave = 'HB' AND p.clave = 'H-ACTUAL');
BEGIN
    BEGIN
        INSERT INTO sigaf.horario (grupo_id, dia_semana, hora_inicio, hora_fin)
        VALUES (v_hb, 1, '10:00', '11:00');
        RAISE EXCEPTION 'H7 FALLÓ: como sigaf_api no se aplicó la regla';
    EXCEPTION WHEN SQLSTATE 'P0001' THEN
        ASSERT SQLERRM LIKE 'El profesor ya tiene el grupo HA%', 'mensaje: ' || SQLERRM;
    END;
    RAISE NOTICE 'H7 OK: como sigaf_api la regla se aplica (los permisos de 05 bastan)';
END $$;
ROLLBACK;

\echo '== Choques de horario: todas las pruebas pasaron =='
