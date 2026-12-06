-- =====================================================================
-- SIGAF · db/18_choques_horario.sql
-- Los horarios no detectaban choques. La base ahora rechaza (P0001, la API
-- responde 409 regla_de_negocio con el mensaje):
--   (1) un profesor con dos grupos del mismo periodo que se enciman en día
--       y hora: al agregar o cambiar un horario y al cambiar el profesor;
--   (2) un alumno inscrito en dos grupos activos del mismo periodo que se
--       enciman: al inscribirse (el INSERT de sp_inscribir_alumno) y al
--       agregar un horario a un grupo que ya tiene inscritos.
--
-- "Se enciman" = mismo día y inicio1 < fin2 AND inicio2 < fin1. De 9 a 11 y
-- de 11 a 13 NO chocan (una termina cuando empieza la otra).
--
-- Van en triggers BEFORE, dentro del mismo INSERT/UPDATE: corren en la
-- transacción de quien escribe (API, scripts o admin) y no se pueden saltar.
-- La regla del alumno es un trigger sobre inscripcion y no una nueva versión
-- de sp_inscribir_alumno, para no pisar la de 16 (periodo vigente y materia
-- aprobada): el procedimiento la dispara con su INSERT.
--
-- Concurrencia: dos transacciones al mismo tiempo podrían pasar las dos la
-- revisión y luego insertar las dos. Un candado de transacción por profesor
-- (1801) o por alumno (1802) hace que la segunda espere a que termine la
-- primera y entonces vea su fila. No necesita permisos y se suelta solo al
-- terminar la transacción.
--
-- Fragmentos: el profesor solo tiene grupos en el fragmento donde vive (la
-- llave foránea lo exige, #62) y el alumno se inscribe en el de su carrera,
-- así que cada trigger ve todos los grupos que tiene que comparar.
-- No revisa los datos que ya existen: los choques viejos se quitan
-- regenerando la carga con el generador corregido.
-- Re-ejecutable. Orden: ... -> 14 -> 18. No depende de 15, 16 ni 17.
-- =====================================================================
SET search_path TO sigaf;

-- Texto de un horario para los mensajes: "lunes de 09:00 a 11:00"
CREATE OR REPLACE FUNCTION fn_texto_horario(p_dia SMALLINT, p_inicio TIME, p_fin TIME)
RETURNS TEXT
LANGUAGE sql IMMUTABLE
AS $$
    SELECT (ARRAY['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'])[p_dia]
           || ' de ' || to_char(p_inicio, 'HH24:MI') || ' a ' || to_char(p_fin, 'HH24:MI')
$$;
-- La llaman los triggers con los permisos de quien escribe (como en 13).
REVOKE ALL ON FUNCTION fn_texto_horario(SMALLINT, TIME, TIME) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION fn_texto_horario(SMALLINT, TIME, TIME) TO sigaf_api, sigaf_admin;

-- ---------------------------------------------------------------------
-- 1. Horario nuevo o cambiado: ni el profesor ni los inscritos se enciman
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_horario_sin_choques()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_profesor  BIGINT;
    v_periodo   SMALLINT;
    v_choque    RECORD;
    v_alumnos   INT;
BEGIN
    SELECT profesor_id, periodo_id INTO v_profesor, v_periodo
    FROM grupo WHERE grupo_id = NEW.grupo_id;
    IF NOT FOUND THEN
        RETURN NEW;            -- la llave foránea dará el error del grupo inexistente
    END IF;

    -- (1) El profesor
    PERFORM pg_advisory_xact_lock(1801, v_profesor::int);
    SELECT g.clave, m.clave AS materia, h.dia_semana, h.hora_inicio, h.hora_fin
      INTO v_choque
    FROM horario h
    JOIN grupo g   ON g.grupo_id = h.grupo_id
    JOIN materia m ON m.materia_id = g.materia_id
    WHERE g.profesor_id = v_profesor AND g.periodo_id = v_periodo
      AND g.grupo_id <> NEW.grupo_id
      AND h.dia_semana = NEW.dia_semana
      AND h.hora_inicio < NEW.hora_fin AND NEW.hora_inicio < h.hora_fin
    ORDER BY h.hora_inicio
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'El profesor ya tiene el grupo % de % el % en ese periodo',
            v_choque.clave, v_choque.materia,
            fn_texto_horario(v_choque.dia_semana, v_choque.hora_inicio, v_choque.hora_fin)
            USING ERRCODE = 'P0001';
    END IF;

    -- (2) Los alumnos ya inscritos en este grupo (candado por cada uno, en orden)
    PERFORM pg_advisory_xact_lock(1802, i.alumno_id::int)
    FROM inscripcion i
    WHERE i.grupo_id = NEW.grupo_id AND i.estado = 'activa'
    ORDER BY i.alumno_id;

    SELECT count(DISTINCT i.alumno_id) INTO v_alumnos
    FROM inscripcion i
    JOIN inscripcion i2 ON i2.alumno_id = i.alumno_id AND i2.estado = 'activa'
                       AND i2.grupo_id <> NEW.grupo_id
    JOIN grupo g2       ON g2.grupo_id = i2.grupo_id AND g2.periodo_id = v_periodo
    JOIN horario h2     ON h2.grupo_id = g2.grupo_id
    WHERE i.grupo_id = NEW.grupo_id AND i.estado = 'activa'
      AND h2.dia_semana = NEW.dia_semana
      AND h2.hora_inicio < NEW.hora_fin AND NEW.hora_inicio < h2.hora_fin;
    IF v_alumnos > 0 THEN
        RAISE EXCEPTION 'El horario choca con otro grupo de % alumno(s) inscrito(s) en este grupo',
            v_alumnos USING ERRCODE = 'P0001';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_horario_sin_choques ON horario;
CREATE TRIGGER trg_horario_sin_choques
BEFORE INSERT OR UPDATE OF grupo_id, dia_semana, hora_inicio, hora_fin ON horario
FOR EACH ROW EXECUTE FUNCTION fn_horario_sin_choques();

-- ---------------------------------------------------------------------
-- 2. Cambiar el profesor (o el periodo) de un grupo que ya tiene horario
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_grupo_profesor_sin_choques()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_choque RECORD;
BEGIN
    PERFORM pg_advisory_xact_lock(1801, NEW.profesor_id::int);
    SELECT g.clave, m.clave AS materia, h.dia_semana, h.hora_inicio, h.hora_fin
      INTO v_choque
    FROM horario mio
    JOIN horario h ON h.dia_semana = mio.dia_semana
                  AND h.hora_inicio < mio.hora_fin AND mio.hora_inicio < h.hora_fin
    JOIN grupo g   ON g.grupo_id = h.grupo_id
    JOIN materia m ON m.materia_id = g.materia_id
    WHERE mio.grupo_id = NEW.grupo_id
      AND g.profesor_id = NEW.profesor_id AND g.periodo_id = NEW.periodo_id
      AND g.grupo_id <> NEW.grupo_id
    ORDER BY h.dia_semana, h.hora_inicio
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'El profesor ya tiene el grupo % de % el % en ese periodo',
            v_choque.clave, v_choque.materia,
            fn_texto_horario(v_choque.dia_semana, v_choque.hora_inicio, v_choque.hora_fin)
            USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_grupo_profesor_sin_choques ON grupo;
CREATE TRIGGER trg_grupo_profesor_sin_choques
BEFORE UPDATE OF profesor_id, periodo_id ON grupo
FOR EACH ROW
WHEN (NEW.profesor_id IS DISTINCT FROM OLD.profesor_id
      OR NEW.periodo_id IS DISTINCT FROM OLD.periodo_id)
EXECUTE FUNCTION fn_grupo_profesor_sin_choques();

-- ---------------------------------------------------------------------
-- 3. Inscribir (o reactivar) a un alumno: el grupo no choca con sus otros
--    grupos activos del mismo periodo
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_inscripcion_sin_choques()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_choque RECORD;
BEGIN
    PERFORM pg_advisory_xact_lock(1802, NEW.alumno_id::int);
    SELECT g2.clave, m2.clave AS materia, h2.dia_semana, h2.hora_inicio, h2.hora_fin
      INTO v_choque
    FROM grupo g
    JOIN horario h      ON h.grupo_id = g.grupo_id
    JOIN inscripcion i2 ON i2.alumno_id = NEW.alumno_id AND i2.estado = 'activa'
                       AND i2.grupo_id <> NEW.grupo_id
                       AND i2.inscripcion_id IS DISTINCT FROM NEW.inscripcion_id
    JOIN grupo g2       ON g2.grupo_id = i2.grupo_id AND g2.periodo_id = g.periodo_id
    JOIN materia m2     ON m2.materia_id = g2.materia_id
    JOIN horario h2     ON h2.grupo_id = g2.grupo_id AND h2.dia_semana = h.dia_semana
                       AND h2.hora_inicio < h.hora_fin AND h.hora_inicio < h2.hora_fin
    WHERE g.grupo_id = NEW.grupo_id
    ORDER BY h2.dia_semana, h2.hora_inicio
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'El horario del grupo choca con el grupo % de % del alumno (%)',
            v_choque.clave, v_choque.materia,
            fn_texto_horario(v_choque.dia_semana, v_choque.hora_inicio, v_choque.hora_fin)
            USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_inscripcion_sin_choques ON inscripcion;
CREATE TRIGGER trg_inscripcion_sin_choques
BEFORE INSERT OR UPDATE OF grupo_id, estado ON inscripcion
FOR EACH ROW
WHEN (NEW.estado = 'activa')
EXECUTE FUNCTION fn_inscripcion_sin_choques();
