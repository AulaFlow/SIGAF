-- =====================================================================
-- SIGAF · db/pruebas_promedio.sql
-- Pruebas de 17_promedio_completo.sql: el promedio de parciales existe solo
-- con los 3 parciales; antes es NULL y v_boleta dice cuántos hay.
-- Correr DESPUÉS de pruebas.sql (usa sus datos ficticios), como superusuario.
-- Cada prueba usa ASSERT: si una regla no se cumple, el script se detiene.
-- =====================================================================
SET search_path TO sigaf, public;
\echo '== Pruebas del promedio de parciales (17) =='

-- Ayuda: una inscripción nueva y limpia (alumno 4 en un grupo nuevo de ISC-701).
CREATE OR REPLACE FUNCTION pg_temp.inscripcion_nueva(p_clave TEXT) RETURNS BIGINT
LANGUAGE plpgsql AS $$
DECLARE v_grupo BIGINT; v_ins BIGINT;
BEGIN
    INSERT INTO sigaf.grupo (materia_id, profesor_id, periodo_id, clave, cupo)
    VALUES (1, 1, 1, p_clave, 30) RETURNING grupo_id INTO v_grupo;
    INSERT INTO sigaf.inscripcion (alumno_id, grupo_id) VALUES (4, v_grupo)
    RETURNING inscripcion_id INTO v_ins;
    RETURN v_ins;
END $$;

CREATE OR REPLACE FUNCTION pg_temp.promedio(p_ins BIGINT) RETURNS NUMERIC
LANGUAGE sql AS $$ SELECT promedio_parciales FROM sigaf.inscripcion WHERE inscripcion_id = p_ins $$;

CREATE OR REPLACE FUNCTION pg_temp.capturados(p_ins BIGINT) RETURNS BIGINT
LANGUAGE sql AS $$ SELECT parciales_capturados FROM sigaf.v_boleta WHERE inscripcion_id = p_ins $$;

-- R1. El caso del reporte: un solo 10 ya no da promedio 10
DO $$
DECLARE v_ins BIGINT := pg_temp.inscripcion_nueva('R1');
BEGIN
    ASSERT pg_temp.promedio(v_ins) IS NULL AND pg_temp.capturados(v_ins) = 0, 'sin parciales';
    INSERT INTO calificacion (inscripcion_id, tipo, valor) VALUES (v_ins, 'parcial1', 10);
    ASSERT pg_temp.promedio(v_ins) IS NULL,
        'con un solo 10 el promedio quedó ' || coalesce(pg_temp.promedio(v_ins)::text, 'NULL');
    ASSERT pg_temp.capturados(v_ins) = 1, 'la boleta debe decir 1 de 3';
    INSERT INTO calificacion (inscripcion_id, tipo, valor) VALUES (v_ins, 'parcial2', 6);
    ASSERT pg_temp.promedio(v_ins) IS NULL AND pg_temp.capturados(v_ins) = 2, 'con dos parciales';
    RAISE NOTICE 'R1 OK: 1 o 2 parciales -> promedio NULL, la boleta dice cuántos hay';
END $$;

-- R2. Con los 3 se calcula; la final no entra al promedio de parciales
DO $$
DECLARE v_ins BIGINT := pg_temp.inscripcion_nueva('R2');
BEGIN
    INSERT INTO calificacion (inscripcion_id, tipo, valor) VALUES
        (v_ins, 'parcial1', 10), (v_ins, 'parcial2', 6), (v_ins, 'parcial3', 5),
        (v_ins, 'final', 9);
    ASSERT pg_temp.promedio(v_ins) = 7.00, 'esperaba 7.00 y quedó ' || coalesce(pg_temp.promedio(v_ins)::text, 'NULL');
    ASSERT pg_temp.capturados(v_ins) = 3, 'la boleta debe decir 3 de 3';
    -- Corregir un parcial lo recalcula; borrarlo regresa a NULL
    UPDATE calificacion SET valor = 8 WHERE inscripcion_id = v_ins AND tipo = 'parcial3';
    ASSERT pg_temp.promedio(v_ins) = 8.00, 'al corregir parcial3';
    DELETE FROM calificacion WHERE inscripcion_id = v_ins AND tipo = 'parcial2';
    ASSERT pg_temp.promedio(v_ins) IS NULL AND pg_temp.capturados(v_ins) = 2, 'al borrar parcial2';
    RAISE NOTICE 'R2 OK: 10, 6, 5 -> 7.00; corregir recalcula; borrar uno -> NULL';
END $$;

-- R3. Las estadísticas (C8) ignoran a los incompletos: avg() y count() saltan NULL
DO $$
DECLARE v_completo BIGINT := pg_temp.inscripcion_nueva('R3'); v_grupo BIGINT;
BEGIN
    SELECT grupo_id INTO v_grupo FROM inscripcion WHERE inscripcion_id = v_completo;
    INSERT INTO calificacion (inscripcion_id, tipo, valor) VALUES
        (v_completo, 'parcial1', 5), (v_completo, 'parcial2', 5), (v_completo, 'parcial3', 5);
    INSERT INTO inscripcion (alumno_id, grupo_id) VALUES (2, v_grupo);   -- incompleto: un 10
    INSERT INTO calificacion (inscripcion_id, tipo, valor)
    SELECT inscripcion_id, 'parcial1', 10 FROM inscripcion WHERE alumno_id = 2 AND grupo_id = v_grupo;
    ASSERT (SELECT round(avg(promedio_parciales), 2) FROM inscripcion WHERE grupo_id = v_grupo) = 5.00,
        'el promedio del grupo contó al incompleto';
    RAISE NOTICE 'R3 OK: promedio del grupo = 5.00, el 10 incompleto no lo infla';
END $$;

-- R4. Re-ejecutar 17 sobre datos viejos: lo que tenía promedio con menos de 3 pasa a NULL
DO $$
DECLARE v_ins BIGINT := pg_temp.inscripcion_nueva('R4');
BEGIN
    INSERT INTO calificacion (inscripcion_id, tipo, valor) VALUES (v_ins, 'parcial1', 10);
    ALTER TABLE calificacion DISABLE TRIGGER trg_recalcular_promedio;
    UPDATE inscripcion SET promedio_parciales = 10 WHERE inscripcion_id = v_ins;  -- como lo dejaba 03
    ALTER TABLE calificacion ENABLE TRIGGER trg_recalcular_promedio;
    ASSERT pg_temp.promedio(v_ins) = 10, 'no se simuló el dato viejo';
END $$;
\ir 17_promedio_completo.sql
SET search_path TO sigaf, public;
DO $$
BEGIN
    ASSERT (SELECT promedio_parciales FROM inscripcion i JOIN grupo g USING (grupo_id)
            WHERE g.clave = 'R4') IS NULL, 'el script no corrigió el dato viejo';
    ASSERT (SELECT promedio_parciales FROM inscripcion i JOIN grupo g USING (grupo_id)
            WHERE g.clave = 'R2' AND i.alumno_id = 4) IS NULL, 'R2 debía seguir en NULL';
    RAISE NOTICE 'R4 OK: el script corrige los promedios viejos y es re-ejecutable';
END $$;

-- R5. La API sigue pudiendo leer la boleta (CREATE OR REPLACE conserva el GRANT de 05)
DO $$
BEGIN
    ASSERT has_table_privilege('sigaf_api', 'sigaf.v_boleta', 'SELECT'),
        'la API perdió SELECT sobre v_boleta';
    RAISE NOTICE 'R5 OK: sigaf_api sigue leyendo v_boleta';
END $$;

\echo '== Promedio: todas las pruebas pasaron =='
