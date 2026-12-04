-- =====================================================================
-- SIGAF · db/16_inscripcion_vigente.sql
-- La inscripción permitía un periodo que no está vigente y una materia que
-- el alumno ya aprobó; lo segundo duplica créditos en v_situacion_academica.
-- sp_inscribir_alumno ahora rechaza las dos cosas, en la misma transacción
-- de la inscripción y con el grupo ya bloqueado (FOR UPDATE):
--   - 'El periodo no está vigente': hoy (hora de México, como db/11) no está
--     entre fecha_inicio y fecha_fin del periodo del grupo.
--   - 'La materia ya está aprobada': el alumno tiene, en cualquier inscripción
--     de esa materia, una final validada de 6 o más (la misma regla que
--     v_situacion_academica usa para contar materias aprobadas).
-- Las dos usan ERRCODE P0001: la API las responde 409 con este mensaje.
--
-- Solo cambia el procedimiento (la única vía de la API para inscribir). Los
-- INSERT directos, como los del generador de datos que carga periodos
-- pasados, no pasan por aquí.
--
-- CREATE OR REPLACE conserva el GRANT EXECUTE que da 05. Re-ejecutable.
-- Orden: ... -> 14 -> 16. No depende de 15 (reglas académicas, PR #86).
-- =====================================================================
SET search_path TO sigaf;

CREATE OR REPLACE PROCEDURE sp_inscribir_alumno(
    p_alumno BIGINT,
    p_grupo  BIGINT,
    INOUT p_inscripcion BIGINT DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_cupo            SMALLINT;
    v_ocupados        INT;
    v_materia         INT;
    v_periodo         SMALLINT;
    v_inicio          DATE;
    v_fin             DATE;
    v_carrera_materia INT;
    v_carrera_alumno  INT;
    v_usuario         BIGINT;
    v_hoy             DATE := (now() AT TIME ZONE 'America/Mexico_City')::date;
BEGIN
    SELECT g.cupo, g.materia_id, g.periodo_id, m.carrera_id, p.fecha_inicio, p.fecha_fin
      INTO v_cupo, v_materia, v_periodo, v_carrera_materia, v_inicio, v_fin
    FROM grupo g
    JOIN materia m ON m.materia_id = g.materia_id
    JOIN periodo p ON p.periodo_id = g.periodo_id
    WHERE g.grupo_id = p_grupo
    FOR UPDATE OF g;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'El grupo % no existe', p_grupo USING ERRCODE = 'P0002';
    END IF;

    SELECT carrera_id, usuario_id INTO v_carrera_alumno, v_usuario
    FROM alumno WHERE alumno_id = p_alumno;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'El alumno % no existe', p_alumno USING ERRCODE = 'P0002';
    END IF;

    -- Nuevo (16): solo se inscribe en el periodo que está corriendo.
    IF v_hoy NOT BETWEEN v_inicio AND v_fin THEN
        RAISE EXCEPTION 'El periodo no está vigente' USING ERRCODE = 'P0001';
    END IF;

    IF v_carrera_alumno <> v_carrera_materia THEN
        RAISE EXCEPTION 'La materia no pertenece a la carrera del alumno'
            USING ERRCODE = 'P0001';
    END IF;

    -- Nuevo (16): una materia aprobada no se vuelve a cursar (duplicaría créditos).
    IF EXISTS (
        SELECT 1
        FROM inscripcion i
        JOIN grupo g        ON g.grupo_id = i.grupo_id
        JOIN calificacion c ON c.inscripcion_id = i.inscripcion_id
        WHERE i.alumno_id = p_alumno AND g.materia_id = v_materia
          AND c.tipo = 'final' AND c.validada AND c.valor >= 6
    ) THEN
        RAISE EXCEPTION 'La materia ya está aprobada' USING ERRCODE = 'P0001';
    END IF;

    IF EXISTS (
        SELECT 1 FROM inscripcion i JOIN grupo g ON g.grupo_id = i.grupo_id
        WHERE i.alumno_id = p_alumno AND i.estado = 'activa'
          AND g.materia_id = v_materia AND g.periodo_id = v_periodo
    ) THEN
        RAISE EXCEPTION 'El alumno ya está inscrito en esta materia en el periodo'
            USING ERRCODE = 'P0001';
    END IF;

    SELECT count(*) INTO v_ocupados
    FROM inscripcion WHERE grupo_id = p_grupo AND estado = 'activa';

    IF v_ocupados >= v_cupo THEN
        RAISE EXCEPTION 'El grupo % no tiene cupo (%/%)', p_grupo, v_ocupados, v_cupo
            USING ERRCODE = 'P0001';
    END IF;

    INSERT INTO inscripcion (alumno_id, grupo_id)
    VALUES (p_alumno, p_grupo)
    RETURNING inscripcion_id INTO p_inscripcion;

    INSERT INTO notificacion (usuario_id, tipo, texto, referencia_id)
    VALUES (v_usuario, 'inscripcion', 'Quedaste inscrito en un nuevo grupo', p_grupo);
END;
$$;
