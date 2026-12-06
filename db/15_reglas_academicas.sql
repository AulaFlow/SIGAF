-- =====================================================================
-- SIGAF · db/15_reglas_academicas.sql
-- Rastro de los cambios de calificación que no quedaban en ninguna bitácora:
--   1. bitacora_calificacion_entrega: cada cambio de la calificación de una
--      entrega de tarea (entrega) o de examen de archivo (entrega_examen).
--   2. bitacora_calificacion: además del valor, ahora registra cuándo cambia
--      "validada" (operación 'V'), para saber quién validó una final y cuándo.
--
-- Quién hizo el cambio se guarda con session_user (el usuario con el que se
-- conectó la sesión, p. ej. sigaf_api_svc), NO con current_user: los
-- triggers son SECURITY DEFINER y dentro de ellos current_user es el dueño
-- de la función (postgres). Por eso, hasta este script, bitacora_calificacion
-- decía "postgres" en todos los renglones.
--
-- Se carga en A y en B. Re-ejecutable. Orden: ... -> 13 -> 14 -> 15
-- =====================================================================
SET search_path TO sigaf;

-- ---------------------------------------------------------------------
-- 1. Bitácora de calificaciones de entregas
--    Sin FK (como bitacora_calificacion): el rastro sobrevive aunque se
--    borre la entrega. "tabla" dice de cuál de las dos viene registro_id.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bitacora_calificacion_entrega (
    bitacora_id     BIGSERIAL PRIMARY KEY,
    tabla           VARCHAR(14) NOT NULL CHECK (tabla IN ('entrega', 'entrega_examen')),
    registro_id     BIGINT NOT NULL,          -- entrega_id o entrega_examen_id
    inscripcion_id  BIGINT NOT NULL,
    valor_anterior  NUMERIC(4, 2),
    valor_nuevo     NUMERIC(4, 2),
    usuario_bd      TEXT NOT NULL,
    cambiado_en     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_bitacora_calificacion_entrega
    ON bitacora_calificacion_entrega (tabla, registro_id, cambiado_en);

CREATE OR REPLACE FUNCTION fn_bitacora_calificacion_entrega()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER                       -- la API no tiene permiso sobre la bitácora
SET search_path = sigaf, pg_temp
AS $$
DECLARE
    v_id BIGINT;
BEGIN
    -- Dos IF separados: plpgsql resuelve NEW.entrega_id solo si llega a ejecutarlo.
    IF TG_TABLE_NAME = 'entrega' THEN
        v_id := NEW.entrega_id;
    ELSE
        v_id := NEW.entrega_examen_id;
    END IF;
    INSERT INTO bitacora_calificacion_entrega
        (tabla, registro_id, inscripcion_id, valor_anterior, valor_nuevo, usuario_bd)
    VALUES (TG_TABLE_NAME, v_id, NEW.inscripcion_id, OLD.calificacion, NEW.calificacion,
            session_user);
    RETURN NULL;
END;
$$;

-- UPDATE OF calificacion se dispara si la columna está en el SET aunque no
-- cambie (p. ej. solo se corrige la retroalimentación); el WHEN deja fuera
-- esos casos, igual que trg_bitacora_calificacion solo anota cambios reales.
CREATE OR REPLACE TRIGGER trg_bitacora_calificacion_entrega
AFTER UPDATE OF calificacion ON entrega
FOR EACH ROW WHEN (OLD.calificacion IS DISTINCT FROM NEW.calificacion)
EXECUTE FUNCTION fn_bitacora_calificacion_entrega();

CREATE OR REPLACE TRIGGER trg_bitacora_calificacion_entrega_examen
AFTER UPDATE OF calificacion ON entrega_examen
FOR EACH ROW WHEN (OLD.calificacion IS DISTINCT FROM NEW.calificacion)
EXECUTE FUNCTION fn_bitacora_calificacion_entrega();

-- ---------------------------------------------------------------------
-- 2. bitacora_calificacion también registra la validación
--    'V' = solo cambió validada (el valor sigue igual). Si en el mismo
--    UPDATE cambian valor y validada, queda un solo renglón 'U' con ambos.
-- ---------------------------------------------------------------------
ALTER TABLE bitacora_calificacion ADD COLUMN IF NOT EXISTS validada_anterior BOOLEAN;
ALTER TABLE bitacora_calificacion ADD COLUMN IF NOT EXISTS validada_nueva    BOOLEAN;
ALTER TABLE bitacora_calificacion DROP CONSTRAINT IF EXISTS bitacora_calificacion_operacion_check;
ALTER TABLE bitacora_calificacion ADD CONSTRAINT bitacora_calificacion_operacion_check
    CHECK (operacion IN ('I', 'U', 'D', 'V'));

-- CREATE OR REPLACE borra SECURITY DEFINER y el search_path que puso 05:
-- por eso se repiten aquí.
CREATE OR REPLACE FUNCTION fn_bitacora_calificacion()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = sigaf, pg_temp
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO bitacora_calificacion
            (calificacion_id, inscripcion_id, operacion, valor_nuevo, validada_nueva, usuario_bd)
        VALUES (NEW.calificacion_id, NEW.inscripcion_id, 'I', NEW.valor, NEW.validada, session_user);
    ELSIF TG_OP = 'UPDATE' THEN
        IF NEW.valor IS DISTINCT FROM OLD.valor OR NEW.validada IS DISTINCT FROM OLD.validada THEN
            INSERT INTO bitacora_calificacion
                (calificacion_id, inscripcion_id, operacion, valor_anterior, valor_nuevo,
                 validada_anterior, validada_nueva, usuario_bd)
            VALUES (NEW.calificacion_id, NEW.inscripcion_id,
                    CASE WHEN NEW.valor IS DISTINCT FROM OLD.valor THEN 'U' ELSE 'V' END,
                    OLD.valor, NEW.valor, OLD.validada, NEW.validada, session_user);
        END IF;
    ELSE
        INSERT INTO bitacora_calificacion
            (calificacion_id, inscripcion_id, operacion, valor_anterior, validada_anterior, usuario_bd)
        VALUES (OLD.calificacion_id, OLD.inscripcion_id, 'D', OLD.valor, OLD.validada, session_user);
    END IF;
    RETURN NULL;
END;
$$;

-- ---------------------------------------------------------------------
-- 3. Permisos (05 ya corrió: GRANT ... ON ALL TABLES no alcanza a esta tabla)
--    Nadie escribe la bitácora a mano: solo el trigger (SECURITY DEFINER).
-- ---------------------------------------------------------------------
REVOKE ALL ON bitacora_calificacion_entrega FROM PUBLIC;
REVOKE ALL ON SEQUENCE bitacora_calificacion_entrega_bitacora_id_seq FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_bitacora_calificacion_entrega() FROM PUBLIC;
GRANT SELECT ON bitacora_calificacion_entrega TO sigaf_admin;   -- solo leer
