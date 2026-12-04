-- =====================================================================
-- SIGAF · db/pruebas_reglas_academicas.sql
-- Pruebas de 15_reglas_academicas.sql: bitácora de calificaciones de
-- entregas y registro de la validación en bitacora_calificacion.
-- Correr DESPUÉS de pruebas.sql (usa sus datos ficticios), como superusuario.
-- Cada prueba usa ASSERT: si una regla no se cumple, el script se detiene.
-- =====================================================================
SET search_path TO sigaf, public;
\echo '== Pruebas de reglas académicas (15) =='

-- Ayuda: ¿el rol puede ejecutar esta sentencia? (igual que en pruebas_seguridad.sql)
CREATE OR REPLACE FUNCTION pg_temp.puede(p_rol TEXT, p_sql TEXT)
RETURNS BOOLEAN LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE format('SET LOCAL ROLE %I', p_rol);
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN insufficient_privilege THEN
        RESET ROLE;
        RETURN FALSE;
    END;
    RESET ROLE;
    RETURN TRUE;
END $$;

-- R1. Calificar una entrega de tarea deja rastro: tabla, id, antes, después, quién y cuándo
DO $$
DECLARE
    v_entrega BIGINT := (SELECT entrega_id FROM entrega WHERE tarea_id = 1 AND inscripcion_id = 1);
    v_antes   INT := (SELECT count(*) FROM bitacora_calificacion_entrega);
    b         bitacora_calificacion_entrega%ROWTYPE;
BEGIN
    UPDATE entrega SET calificacion = NULL WHERE entrega_id = v_entrega;
    v_antes := (SELECT count(*) FROM bitacora_calificacion_entrega);
    UPDATE entrega SET calificacion = 8.5 WHERE entrega_id = v_entrega;
    UPDATE entrega SET calificacion = 9   WHERE entrega_id = v_entrega;
    ASSERT (SELECT count(*) FROM bitacora_calificacion_entrega) = v_antes + 2, 'no registró los 2 cambios';
    SELECT * INTO b FROM bitacora_calificacion_entrega ORDER BY bitacora_id DESC LIMIT 1;
    ASSERT b.tabla = 'entrega' AND b.registro_id = v_entrega AND b.inscripcion_id = 1, 'id equivocado';
    ASSERT b.valor_anterior = 8.5 AND b.valor_nuevo = 9, 'valores equivocados';
    ASSERT b.usuario_bd = session_user AND b.cambiado_en = now(), 'quién o cuándo equivocado';
    ASSERT EXISTS (SELECT 1 FROM bitacora_calificacion_entrega
                   WHERE registro_id = v_entrega AND valor_anterior IS NULL AND valor_nuevo = 8.5),
        'no registró la primera calificación (NULL -> 8.5)';
    RAISE NOTICE 'R1 OK: calificar una entrega queda en la bitácora (NULL -> 8.5 -> 9)';
END $$;

-- R2. Sin cambio real no se registra: misma calificación o solo la retroalimentación
DO $$
DECLARE
    v_entrega BIGINT := (SELECT entrega_id FROM entrega WHERE tarea_id = 1 AND inscripcion_id = 1);
    v_antes   INT := (SELECT count(*) FROM bitacora_calificacion_entrega);
BEGIN
    UPDATE entrega SET calificacion = calificacion WHERE entrega_id = v_entrega;
    UPDATE entrega SET retroalimentacion = 'Bien' WHERE entrega_id = v_entrega;
    UPDATE entrega SET calificacion = calificacion, retroalimentacion = 'Muy bien' WHERE entrega_id = v_entrega;
    ASSERT (SELECT count(*) FROM bitacora_calificacion_entrega) = v_antes, 'registró algo que no cambió';
    RAISE NOTICE 'R2 OK: sin cambio de calificación no hay renglón';
END $$;

-- R3. Calificar un examen de archivo también deja rastro (tabla entrega_examen)
DO $$
DECLARE
    v_examen  BIGINT;
    v_entrega BIGINT;
    b         bitacora_calificacion_entrega%ROWTYPE;
BEGIN
    INSERT INTO examen (grupo_id, titulo, tipo, abre_en, cierra_en, intentos_max,
                        archivo_ruta, archivo_tamano_bytes)
    VALUES (1, 'R3 examen de archivo', 'archivo', now() - interval '1 hour', now() + interval '1 hour', 1,
            'examenes/r3.pdf', 1024)
    RETURNING examen_id INTO v_examen;
    INSERT INTO entrega_examen (examen_id, inscripcion_id, archivo_ruta, archivo_tamano_bytes)
    VALUES (v_examen, 1, 'entregas/r3.pdf', 2048)
    RETURNING entrega_examen_id INTO v_entrega;
    ASSERT NOT EXISTS (SELECT 1 FROM bitacora_calificacion_entrega
                       WHERE tabla = 'entrega_examen' AND registro_id = v_entrega),
        'la entrega (INSERT) no debe registrarse: solo los cambios';
    UPDATE entrega_examen SET calificacion = 7 WHERE entrega_examen_id = v_entrega;
    UPDATE entrega_examen SET calificacion = 7.5 WHERE entrega_examen_id = v_entrega;
    ASSERT (SELECT count(*) FROM bitacora_calificacion_entrega
            WHERE tabla = 'entrega_examen' AND registro_id = v_entrega) = 2, 'no registró los 2 cambios';
    SELECT * INTO b FROM bitacora_calificacion_entrega ORDER BY bitacora_id DESC LIMIT 1;
    ASSERT b.inscripcion_id = 1 AND b.valor_anterior = 7 AND b.valor_nuevo = 7.5, 'valores equivocados';
    RAISE NOTICE 'R3 OK: calificar un examen de archivo queda en la bitácora';
END $$;

-- R4. La API califica entregas y queda rastro, pero no lee ni toca la bitácora
DO $$
DECLARE
    v_entrega BIGINT := (SELECT entrega_id FROM entrega WHERE tarea_id = 1 AND inscripcion_id = 1);
    v_antes   INT := (SELECT count(*) FROM bitacora_calificacion_entrega);
BEGIN
    ASSERT pg_temp.puede('sigaf_api', format('UPDATE sigaf.entrega SET calificacion = 6 WHERE entrega_id = %s', v_entrega)),
        'la API no pudo calificar la entrega';
    ASSERT (SELECT count(*) FROM bitacora_calificacion_entrega) = v_antes + 1, 'el cambio de la API no quedó';
    ASSERT NOT pg_temp.puede('sigaf_api', 'SELECT 1 FROM sigaf.bitacora_calificacion_entrega'), 'la API leyó la bitácora';
    ASSERT NOT pg_temp.puede('sigaf_api',
        'INSERT INTO sigaf.bitacora_calificacion_entrega (tabla, registro_id, inscripcion_id, usuario_bd) '
        'VALUES (''entrega'', 1, 1, ''falso'')'), 'la API escribió en la bitácora';
    ASSERT NOT pg_temp.puede('sigaf_api', 'UPDATE sigaf.bitacora_calificacion_entrega SET valor_nuevo = 10'),
        'la API alteró la bitácora';
    ASSERT NOT pg_temp.puede('sigaf_api', 'DELETE FROM sigaf.bitacora_calificacion_entrega'), 'la API borró la bitácora';
    ASSERT NOT pg_temp.puede('sigaf_etl', 'SELECT 1 FROM sigaf.bitacora_calificacion_entrega'), 'el ETL leyó la bitácora';
    ASSERT pg_temp.puede('sigaf_admin', 'SELECT 1 FROM sigaf.bitacora_calificacion_entrega'), 'el admin no la puede leer';
    ASSERT NOT pg_temp.puede('sigaf_admin', 'DELETE FROM sigaf.bitacora_calificacion_entrega'), 'el admin borró la bitácora';
    RAISE NOTICE 'R4 OK: la API califica y queda rastro; solo el admin lee la bitácora y nadie la edita';
END $$;

-- R5. Validar una final queda en bitacora_calificacion como 'V' (antes no dejaba nada)
DO $$
DECLARE
    v_cal   BIGINT := (SELECT calificacion_id FROM calificacion WHERE inscripcion_id = 2 AND tipo = 'final');
    v_antes INT := (SELECT count(*) FROM bitacora_calificacion);
    b       bitacora_calificacion%ROWTYPE;
BEGIN
    ASSERT NOT (SELECT validada FROM calificacion WHERE calificacion_id = v_cal), 'la final ya venía validada';
    UPDATE calificacion SET validada = TRUE WHERE calificacion_id = v_cal;
    ASSERT (SELECT count(*) FROM bitacora_calificacion) = v_antes + 1, 'la validación no quedó';
    SELECT * INTO b FROM bitacora_calificacion ORDER BY bitacora_id DESC LIMIT 1;
    ASSERT b.operacion = 'V' AND b.calificacion_id = v_cal, 'operación equivocada: ' || b.operacion;
    ASSERT b.valor_anterior = b.valor_nuevo, 'el valor no cambió y debe repetirse';
    ASSERT NOT b.validada_anterior AND b.validada_nueva, 'validada antes/después equivocada';
    ASSERT b.usuario_bd = session_user, 'quién equivocado';

    UPDATE calificacion SET validada = TRUE WHERE calificacion_id = v_cal;      -- validar otra vez
    ASSERT (SELECT count(*) FROM bitacora_calificacion) = v_antes + 1, 'validar dos veces no debe duplicar';
    RAISE NOTICE 'R5 OK: validar una final queda como V (y validar de nuevo no agrega nada)';
END $$;

-- R6. Cambiar valor y validada a la vez: un solo renglón 'U' con las dos cosas;
--     el alta y la baja también guardan validada
DO $$
DECLARE
    v_cal   BIGINT := (SELECT calificacion_id FROM calificacion WHERE inscripcion_id = 2 AND tipo = 'final');
    v_antes INT := (SELECT count(*) FROM bitacora_calificacion);
    v_nueva BIGINT;
    b       bitacora_calificacion%ROWTYPE;
BEGIN
    UPDATE calificacion SET valor = 6, validada = FALSE WHERE calificacion_id = v_cal;
    ASSERT (SELECT count(*) FROM bitacora_calificacion) = v_antes + 1, 'esperaba un solo renglón';
    SELECT * INTO b FROM bitacora_calificacion ORDER BY bitacora_id DESC LIMIT 1;
    ASSERT b.operacion = 'U' AND b.valor_anterior = 5 AND b.valor_nuevo = 6, 'valor equivocado';
    ASSERT b.validada_anterior AND NOT b.validada_nueva, 'validada equivocada';

    INSERT INTO calificacion (inscripcion_id, tipo, valor) VALUES (2, 'parcial3', 7)
    RETURNING calificacion_id INTO v_nueva;
    SELECT * INTO b FROM bitacora_calificacion ORDER BY bitacora_id DESC LIMIT 1;
    ASSERT b.operacion = 'I' AND b.valor_nuevo = 7 AND b.validada_nueva = FALSE, 'alta sin validada';
    DELETE FROM calificacion WHERE calificacion_id = v_nueva;
    SELECT * INTO b FROM bitacora_calificacion ORDER BY bitacora_id DESC LIMIT 1;
    ASSERT b.operacion = 'D' AND b.valor_anterior = 7 AND b.validada_anterior = FALSE, 'baja sin validada';
    RAISE NOTICE 'R6 OK: valor + validada = un renglón U; I y D también guardan validada';
END $$;

-- R7. La API sigue sin tocar bitacora_calificacion y su validación sí queda
DO $$
DECLARE
    v_cal   BIGINT := (SELECT calificacion_id FROM calificacion WHERE inscripcion_id = 2 AND tipo = 'final');
    v_antes INT := (SELECT count(*) FROM bitacora_calificacion WHERE operacion = 'V');
BEGIN
    ASSERT pg_temp.puede('sigaf_api', format('UPDATE sigaf.calificacion SET validada = TRUE WHERE calificacion_id = %s', v_cal)),
        'la API no pudo validar';
    ASSERT (SELECT count(*) FROM bitacora_calificacion WHERE operacion = 'V') = v_antes + 1, 'no quedó la V de la API';
    ASSERT NOT pg_temp.puede('sigaf_api', 'UPDATE sigaf.bitacora_calificacion SET operacion = ''U'''),
        'la API alteró la bitácora';
    RAISE NOTICE 'R7 OK: la validación hecha por la API queda en la bitácora';
END $$;

\echo '== Reglas académicas: todas las pruebas pasaron =='
