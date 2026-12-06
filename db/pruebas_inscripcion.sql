-- =====================================================================
-- SIGAF · db/pruebas_inscripcion.sql
-- Pruebas de 16_inscripcion_vigente.sql: sp_inscribir_alumno rechaza un
-- periodo que no está vigente y una materia que el alumno ya aprobó.
-- Correr DESPUÉS de pruebas.sql (usa sus datos ficticios), como superusuario.
-- Cada prueba usa ASSERT: si una regla no se cumple, el script se detiene.
-- =====================================================================
SET search_path TO sigaf, public;
\echo '== Pruebas de inscripción (16) =='

-- Ayuda: CALL que debe fallar con P0001 y ese mensaje exacto.
CREATE OR REPLACE FUNCTION pg_temp.rechaza(p_alumno BIGINT, p_grupo BIGINT, p_mensaje TEXT)
RETURNS BOOLEAN LANGUAGE plpgsql AS $$
DECLARE v_ins BIGINT;
BEGIN
    CALL sigaf.sp_inscribir_alumno(p_alumno, p_grupo, v_ins);
    RETURN FALSE;                                   -- inscribió: no lo rechazó
EXCEPTION WHEN SQLSTATE 'P0001' THEN
    IF SQLERRM <> p_mensaje THEN
        RAISE EXCEPTION 'Mensaje equivocado: "%" (esperaba "%")', SQLERRM, p_mensaje;
    END IF;
    RETURN TRUE;
END $$;

-- Ayuda: periodo y grupo nuevos de una materia, con fechas relativas a hoy (México).
CREATE OR REPLACE FUNCTION pg_temp.grupo_en(p_materia INT, p_clave TEXT, p_desde INT, p_hasta INT)
RETURNS BIGINT LANGUAGE plpgsql AS $$
DECLARE
    v_hoy     DATE := (now() AT TIME ZONE 'America/Mexico_City')::date;
    v_periodo SMALLINT;
    v_grupo   BIGINT;
BEGIN
    INSERT INTO sigaf.periodo (clave, fecha_inicio, fecha_fin)
    VALUES (p_clave, v_hoy + p_desde, v_hoy + p_hasta) RETURNING periodo_id INTO v_periodo;
    INSERT INTO sigaf.grupo (materia_id, profesor_id, periodo_id, clave, cupo)
    VALUES (p_materia, 1, v_periodo, 'Z1', 30) RETURNING grupo_id INTO v_grupo;
    RETURN v_grupo;
END $$;

CREATE OR REPLACE FUNCTION pg_temp.materia(p_clave TEXT) RETURNS INT LANGUAGE sql AS
    $$ SELECT materia_id FROM sigaf.materia WHERE clave = p_clave $$;

-- Dos materias nuevas de ISC (la carrera de los alumnos 1, 2 y 4)
INSERT INTO materia (carrera_id, clave, nombre, creditos, semestre_sugerido) VALUES
    (1, 'ISC-703', 'Redes I', 8, 7),
    (1, 'ISC-704', 'Sistemas Operativos', 8, 7);

-- I1. Periodo que ya terminó o que todavía no empieza: 'El periodo no está vigente'
DO $$
DECLARE v_antes INT := (SELECT count(*) FROM inscripcion);
BEGIN
    ASSERT pg_temp.rechaza(4, pg_temp.grupo_en(pg_temp.materia('ISC-703'), 'I1-PASADO', -200, -1), 'El periodo no está vigente'),
        'inscribió en un periodo que ya terminó';
    ASSERT pg_temp.rechaza(4, pg_temp.grupo_en(pg_temp.materia('ISC-703'), 'I1-FUTURO', 1, 120), 'El periodo no está vigente'),
        'inscribió en un periodo que no ha empezado';
    ASSERT (SELECT count(*) FROM inscripcion) = v_antes, 'quedó una inscripción del rechazo';
    RAISE NOTICE 'I1 OK: periodo pasado o futuro -> "El periodo no está vigente"';
END $$;

-- I2. Los bordes cuentan como vigentes: el periodo que empieza hoy y el que termina hoy
DO $$
DECLARE v_ins BIGINT;
BEGIN
    CALL sp_inscribir_alumno(4, pg_temp.grupo_en(pg_temp.materia('ISC-703'), 'I2-EMPIEZA', 0, 120), v_ins);
    ASSERT v_ins IS NOT NULL, 'no inscribió en el periodo que empieza hoy';
    CALL sp_inscribir_alumno(2, pg_temp.grupo_en(pg_temp.materia('ISC-703'), 'I2-TERMINA', -120, 0), v_ins);
    ASSERT v_ins IS NOT NULL, 'no inscribió en el periodo que termina hoy';
    RAISE NOTICE 'I2 OK: el primer y el último día del periodo se puede inscribir';
END $$;

-- I3. Materia aprobada en un periodo anterior: 'La materia ya está aprobada'
--     (la inscripción vieja se carga directo, como el historial del generador)
DO $$
DECLARE
    v_viejo BIGINT := pg_temp.grupo_en(pg_temp.materia('ISC-704'), 'I3-ANTERIOR', -300, -150);
    v_ins   BIGINT;
    v_antes INT;
BEGIN
    INSERT INTO inscripcion (alumno_id, grupo_id) VALUES (1, v_viejo) RETURNING inscripcion_id INTO v_ins;
    INSERT INTO calificacion (inscripcion_id, tipo, valor, validada) VALUES (v_ins, 'final', 8, TRUE);
    v_antes := (SELECT creditos_aprobados FROM v_situacion_academica WHERE alumno_id = 1);
    ASSERT pg_temp.rechaza(1, pg_temp.grupo_en(pg_temp.materia('ISC-704'), 'I3-ACTUAL', -30, 60), 'La materia ya está aprobada'),
        'dejó volver a cursar una materia aprobada';
    ASSERT (SELECT creditos_aprobados FROM v_situacion_academica WHERE alumno_id = 1) = v_antes,
        'cambiaron los créditos';
    -- También con 6.00 exacto (la aprobatoria es 6.0 o más, igual que la vista)
    UPDATE calificacion SET valor = 6 WHERE inscripcion_id = v_ins AND tipo = 'final';
    ASSERT pg_temp.rechaza(1, pg_temp.grupo_en(pg_temp.materia('ISC-704'), 'I3-ACTUAL2', -30, 60), 'La materia ya está aprobada'),
        'con 6.00 la materia está aprobada';
    RAISE NOTICE 'I3 OK: materia aprobada (8 o 6.00 validada) -> "La materia ya está aprobada"';
END $$;

-- I4. NO cuenta como aprobada: final reprobada (5.99), final sin validar, o solo parciales
DO $$
DECLARE
    v_viejo BIGINT := pg_temp.grupo_en(pg_temp.materia('ISC-704'), 'I4-ANTERIOR', -300, -150);
    v_ins   BIGINT;
    v_nueva BIGINT;
BEGIN
    INSERT INTO inscripcion (alumno_id, grupo_id) VALUES (2, v_viejo) RETURNING inscripcion_id INTO v_ins;
    INSERT INTO calificacion (inscripcion_id, tipo, valor, validada) VALUES
        (v_ins, 'final', 5.99, TRUE), (v_ins, 'parcial1', 10, TRUE);
    CALL sp_inscribir_alumno(2, pg_temp.grupo_en(pg_temp.materia('ISC-704'), 'I4-RECURSA', -30, 60), v_nueva);
    ASSERT v_nueva IS NOT NULL, 'no dejó recursar una materia reprobada';

    INSERT INTO inscripcion (alumno_id, grupo_id) VALUES (4, v_viejo) RETURNING inscripcion_id INTO v_ins;
    INSERT INTO calificacion (inscripcion_id, tipo, valor, validada) VALUES (v_ins, 'final', 9, FALSE);
    CALL sp_inscribir_alumno(4, pg_temp.grupo_en(pg_temp.materia('ISC-704'), 'I4-SINVALIDAR', -30, 60), v_nueva);
    ASSERT v_nueva IS NOT NULL, 'una final sin validar no aprueba la materia';
    RAISE NOTICE 'I4 OK: reprobada, sin validar o solo parciales no bloquean';
END $$;

-- I5. Las reglas de antes siguen: grupo inexistente (P0002) y duplicado en el periodo
DO $$
DECLARE v_ins BIGINT;
BEGIN
    BEGIN
        CALL sp_inscribir_alumno(1, 999999, v_ins);
        RAISE EXCEPTION 'I5 FALLÓ: inscribió en un grupo que no existe';
    EXCEPTION WHEN SQLSTATE 'P0002' THEN NULL;
    END;
    -- El alumno 2 está activo en el grupo 1 (ISC-701) y no la ha aprobado (final 5 sin validar):
    -- otro grupo de la misma materia y periodo es duplicado. (El alumno 1 ya la aprobó en P11,
    -- así que con él salta antes 'La materia ya está aprobada'.)
    ASSERT pg_temp.rechaza(2, 2, 'El alumno ya está inscrito en esta materia en el periodo'),
        'dejó inscribir dos veces la misma materia en el periodo';
    RAISE NOTICE 'I5 OK: grupo inexistente y duplicado siguen igual';
END $$;

-- I6. La API conserva el permiso de inscribir (CREATE OR REPLACE no quita el GRANT de 05)
DO $$
BEGIN
    ASSERT has_function_privilege('sigaf_api', 'sigaf.sp_inscribir_alumno(bigint, bigint, bigint)', 'EXECUTE'),
        'la API perdió EXECUTE sobre sp_inscribir_alumno';
    RAISE NOTICE 'I6 OK: sigaf_api sigue pudiendo inscribir';
END $$;

\echo '== Inscripción: todas las pruebas pasaron =='
