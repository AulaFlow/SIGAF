-- =====================================================================
-- SIGAF · db/17_promedio_completo.sql
-- El promedio de parciales solo contaba los capturados: un alumno con un
-- solo 10 salía con promedio 10. Decisión de Salvador (opción B): todas las
-- materias tienen 3 parciales, así que el promedio existe solo cuando están
-- los 3; antes queda NULL y la boleta lo muestra como incompleto.
--
--   - fn_recalcular_promedio: guarda el promedio solo con 3 parciales
--     (el trigger trg_recalcular_promedio de 03 no cambia).
--   - Recalcula las inscripciones que ya existen.
--   - v_boleta agrega parciales_capturados (0 a 3) al final: se calcula en la
--     vista, no es una columna que se pueda desincronizar.
--
-- Las estadísticas (C8 y C10 de 04 y el ETL a MongoDB) no cambian: avg() y
-- count(columna) ya ignoran NULL, así que pasan a contar solo promedios completos.
-- CREATE OR REPLACE conserva los GRANT de 05 sobre v_boleta. Re-ejecutable.
-- Orden: ... -> 14 -> 17. No depende de 15 (PR #86) ni de 16 (inscripción).
-- =====================================================================
SET search_path TO sigaf;

CREATE OR REPLACE FUNCTION fn_recalcular_promedio()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_inscripcion BIGINT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_inscripcion := OLD.inscripcion_id;
    ELSE
        v_inscripcion := NEW.inscripcion_id;
    END IF;

    -- Con menos de 3 parciales, avg() saldría solo de los capturados: NULL.
    UPDATE inscripcion
       SET promedio_parciales = (
               SELECT CASE WHEN count(DISTINCT tipo) = 3 THEN round(avg(valor), 2) END
               FROM calificacion
               WHERE inscripcion_id = v_inscripcion
                 AND tipo IN ('parcial1', 'parcial2', 'parcial3'))
     WHERE inscripcion_id = v_inscripcion;

    RETURN NULL;   -- AFTER trigger: el valor de retorno se ignora
END;
$$;

-- Las inscripciones que ya existen (solo las que cambian, para no tocar de más).
UPDATE inscripcion i
   SET promedio_parciales = NULL
 WHERE i.promedio_parciales IS NOT NULL
   AND (SELECT count(DISTINCT c.tipo) FROM calificacion c
        WHERE c.inscripcion_id = i.inscripcion_id
          AND c.tipo IN ('parcial1', 'parcial2', 'parcial3')) < 3;

CREATE OR REPLACE VIEW v_boleta AS
SELECT i.inscripcion_id, i.alumno_id, m.clave AS materia_clave, m.nombre AS materia,
       max(c.valor) FILTER (WHERE c.tipo = 'parcial1')               AS parcial1,
       max(c.valor) FILTER (WHERE c.tipo = 'parcial2')               AS parcial2,
       max(c.valor) FILTER (WHERE c.tipo = 'parcial3')               AS parcial3,
       i.promedio_parciales,
       max(c.valor) FILTER (WHERE c.tipo = 'final' AND c.validada)   AS final,
       -- Nuevo (17): cuántos de los 3 parciales hay; con menos de 3 el promedio es NULL.
       count(DISTINCT c.tipo) FILTER (WHERE c.tipo IN ('parcial1', 'parcial2', 'parcial3'))
                                                                     AS parciales_capturados
FROM inscripcion i
JOIN grupo g   ON g.grupo_id = i.grupo_id
JOIN materia m ON m.materia_id = g.materia_id
LEFT JOIN calificacion c ON c.inscripcion_id = i.inscripcion_id
GROUP BY i.inscripcion_id, i.alumno_id, m.clave, m.nombre, i.promedio_parciales;
