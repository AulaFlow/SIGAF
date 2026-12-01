-- =====================================================================
-- SIGAF · db/10_examenes.sql  (issue #7, Ricardo)
-- Dos tipos de examen (decisión de Ricardo, 2026-11-30):
--   * en_linea: el profe arma preguntas de opción múltiple en la plataforma.
--     Una pregunta puede tener VARIAS correctas: el alumno marca casillas y
--     gana los puntos solo si marca exactamente las correctas (todo o nada).
--   * archivo: el profe sube el examen como archivo, el alumno sube su
--     respuesta dentro de la ventana abre_en..cierra_en y el profe lo califica.
--
-- Como entrega: el archivo NO se guarda en la base, solo sus metadatos.
--
-- Cambio trazable: no edita 01, 03 ni 05. Re-ejecutable.
-- Orden de carga: 01 -> 02 -> 03 -> 05 -> 06 -> 07 -> 08 -> 09 -> 10
-- Compatible con P10 de pruebas.sql (una correcta por pregunta = mismo puntaje).
-- =====================================================================
SET search_path TO sigaf;
SET client_min_messages = warning;   -- sin los avisos de IF EXISTS / IF NOT EXISTS

-- ---------------------------------------------------------------------
-- 1. Tipo de examen y archivo del profe
-- ---------------------------------------------------------------------
ALTER TABLE examen
    ADD COLUMN IF NOT EXISTS tipo                 VARCHAR(10) NOT NULL DEFAULT 'en_linea',
    ADD COLUMN IF NOT EXISTS instrucciones        TEXT,
    ADD COLUMN IF NOT EXISTS archivo_ruta         VARCHAR(255),
    ADD COLUMN IF NOT EXISTS archivo_tamano_bytes BIGINT,
    ADD COLUMN IF NOT EXISTS archivo_tipo         VARCHAR(100);

ALTER TABLE examen DROP CONSTRAINT IF EXISTS examen_tipo_check;
ALTER TABLE examen ADD CONSTRAINT examen_tipo_check
    CHECK (tipo IN ('en_linea', 'archivo'));

ALTER TABLE examen DROP CONSTRAINT IF EXISTS examen_archivo_check;
ALTER TABLE examen ADD CONSTRAINT examen_archivo_check CHECK (
    (archivo_tamano_bytes IS NULL OR archivo_tamano_bytes BETWEEN 1 AND 52428800)  -- máx. 50 MB
    AND (archivo_ruta IS NULL) = (archivo_tamano_bytes IS NULL)
    -- el de archivo lleva su archivo; el en línea no lleva ninguno
    AND (tipo = 'archivo') = (archivo_ruta IS NOT NULL)
);

-- ---------------------------------------------------------------------
-- 2. Respuestas con varias opciones por pregunta
--    Antes: UNIQUE (intento_id, pregunta_id) -> una sola opción.
--    Ahora: UNIQUE (intento_id, opcion_id)  -> casillas.
--    FK compuesta: la opción tiene que ser de esa pregunta (antes solo lo
--    revisaba la API).
-- ---------------------------------------------------------------------
-- Primero la FK (depende del UNIQUE de opcion), así se puede re-ejecutar.
ALTER TABLE respuesta DROP CONSTRAINT IF EXISTS respuesta_opcion_de_pregunta_fkey;
ALTER TABLE opcion DROP CONSTRAINT IF EXISTS opcion_id_pregunta_key;
ALTER TABLE opcion ADD CONSTRAINT opcion_id_pregunta_key UNIQUE (opcion_id, pregunta_id);

ALTER TABLE respuesta DROP CONSTRAINT IF EXISTS respuesta_intento_id_pregunta_id_key;
ALTER TABLE respuesta DROP CONSTRAINT IF EXISTS respuesta_intento_opcion_key;
ALTER TABLE respuesta ADD CONSTRAINT respuesta_intento_opcion_key UNIQUE (intento_id, opcion_id);
ALTER TABLE respuesta ADD CONSTRAINT respuesta_opcion_de_pregunta_fkey
    FOREIGN KEY (opcion_id, pregunta_id) REFERENCES opcion (opcion_id, pregunta_id);
CREATE INDEX IF NOT EXISTS idx_respuesta_intento ON respuesta (intento_id);

-- Todo o nada: la pregunta suma sus puntos solo si, para CADA opción,
-- "la marcó" coincide con "es correcta". Sin respuesta = 0 puntos.
CREATE OR REPLACE FUNCTION fn_calificar_intento(p_intento BIGINT)
RETURNS NUMERIC
LANGUAGE plpgsql
AS $$
DECLARE
    v_total     NUMERIC;
    v_obtenido  NUMERIC;
    v_examen    BIGINT;
BEGIN
    SELECT examen_id INTO v_examen FROM intento_examen WHERE intento_id = p_intento;
    IF v_examen IS NULL THEN
        RAISE EXCEPTION 'El intento % no existe', p_intento USING ERRCODE = 'P0002';
    END IF;

    SELECT coalesce(sum(puntos), 0) INTO v_total FROM pregunta WHERE examen_id = v_examen;

    SELECT coalesce(sum(p.puntos), 0) INTO v_obtenido
    FROM pregunta p
    WHERE p.examen_id = v_examen
      AND NOT EXISTS (
          SELECT 1
          FROM opcion o
          LEFT JOIN respuesta r ON r.opcion_id = o.opcion_id AND r.intento_id = p_intento
          WHERE o.pregunta_id = p.pregunta_id
            AND o.es_correcta <> (r.respuesta_id IS NOT NULL));

    RETURN CASE WHEN v_total = 0 THEN 0 ELSE round(10 * v_obtenido / v_total, 2) END;
END;
$$;

-- Un examen de archivo no se contesta en línea.
CREATE OR REPLACE FUNCTION fn_intento_validar()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_examen  examen%ROWTYPE;
    v_previos INT;
BEGIN
    SELECT * INTO v_examen FROM examen WHERE examen_id = NEW.examen_id;

    IF v_examen.tipo <> 'en_linea' THEN
        RAISE EXCEPTION 'El examen % se entrega como archivo', NEW.examen_id USING ERRCODE = 'P0001';
    END IF;

    IF NEW.iniciado_en NOT BETWEEN v_examen.abre_en AND v_examen.cierra_en THEN
        RAISE EXCEPTION 'El examen % no está abierto', NEW.examen_id USING ERRCODE = 'P0001';
    END IF;

    SELECT count(*) INTO v_previos FROM intento_examen
    WHERE examen_id = NEW.examen_id AND inscripcion_id = NEW.inscripcion_id;

    IF v_previos >= v_examen.intentos_max THEN
        RAISE EXCEPTION 'Se alcanzó el máximo de % intento(s)', v_examen.intentos_max
            USING ERRCODE = 'P0001';
    END IF;

    NEW.numero := v_previos + 1;
    RETURN NEW;
END;
$$;

-- ---------------------------------------------------------------------
-- 3. Entregas de examen de archivo
--    Se fragmenta como entrega: centro_academico_id se hereda de la inscripción.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS entrega_examen (
    entrega_examen_id     BIGSERIAL PRIMARY KEY,
    examen_id             BIGINT NOT NULL REFERENCES examen (examen_id),
    inscripcion_id        BIGINT NOT NULL REFERENCES inscripcion (inscripcion_id),
    centro_academico_id   SMALLINT NOT NULL REFERENCES centro_academico (centro_academico_id),
    entregada_en          TIMESTAMPTZ NOT NULL DEFAULT now(),
    archivo_ruta          VARCHAR(255) NOT NULL,
    archivo_tamano_bytes  BIGINT NOT NULL CHECK (archivo_tamano_bytes BETWEEN 1 AND 52428800),
    archivo_tipo          VARCHAR(100),
    calificacion          NUMERIC(4, 2) CHECK (calificacion BETWEEN 0 AND 10),
    retroalimentacion     TEXT,
    UNIQUE (examen_id, inscripcion_id)
);
CREATE INDEX IF NOT EXISTS idx_entrega_examen_inscripcion ON entrega_examen (inscripcion_id);
CREATE INDEX IF NOT EXISTS idx_entrega_examen_centro      ON entrega_examen (centro_academico_id);

CREATE OR REPLACE FUNCTION fn_heredar_centro()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_TABLE_NAME = 'grupo' THEN
        SELECT c.centro_academico_id INTO NEW.centro_academico_id
        FROM materia m JOIN carrera c ON c.carrera_id = m.carrera_id
        WHERE m.materia_id = NEW.materia_id;
    ELSIF TG_TABLE_NAME = 'inscripcion' THEN
        SELECT centro_academico_id INTO NEW.centro_academico_id
        FROM grupo WHERE grupo_id = NEW.grupo_id;
    ELSIF TG_TABLE_NAME IN ('calificacion', 'entrega', 'asistencia', 'entrega_examen') THEN
        SELECT centro_academico_id INTO NEW.centro_academico_id
        FROM inscripcion WHERE inscripcion_id = NEW.inscripcion_id;
    END IF;
    RETURN NEW;   -- si el padre no existe, el NOT NULL / FK lo rechaza
END;
$$;

DROP TRIGGER IF EXISTS trg_entrega_examen_centro ON entrega_examen;
CREATE TRIGGER trg_entrega_examen_centro
BEFORE INSERT OR UPDATE OF inscripcion_id ON entrega_examen
FOR EACH ROW EXECUTE FUNCTION fn_heredar_centro();

-- Solo examen de archivo, dentro de su ventana, de una inscripción activa de
-- ese grupo. entregada_en no se puede cambiar después (como en entrega).
CREATE OR REPLACE FUNCTION fn_entrega_examen_validar()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_examen examen%ROWTYPE;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.entregada_en IS DISTINCT FROM OLD.entregada_en
           OR NEW.examen_id IS DISTINCT FROM OLD.examen_id
           OR NEW.inscripcion_id IS DISTINCT FROM OLD.inscripcion_id THEN
            RAISE EXCEPTION 'La entrega del examen no se puede mover' USING ERRCODE = 'P0001';
        END IF;
        RETURN NEW;
    END IF;

    SELECT * INTO v_examen FROM examen WHERE examen_id = NEW.examen_id;
    IF v_examen.tipo <> 'archivo' THEN
        RAISE EXCEPTION 'El examen % se contesta en línea', NEW.examen_id USING ERRCODE = 'P0001';
    END IF;
    IF NEW.entregada_en NOT BETWEEN v_examen.abre_en AND v_examen.cierra_en THEN
        RAISE EXCEPTION 'El examen % no está abierto', NEW.examen_id USING ERRCODE = 'P0001';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM inscripcion
                   WHERE inscripcion_id = NEW.inscripcion_id
                     AND grupo_id = v_examen.grupo_id AND estado = 'activa') THEN
        RAISE EXCEPTION 'La inscripción no es de ese grupo o no está activa'
            USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_entrega_examen_validar ON entrega_examen;
CREATE TRIGGER trg_entrega_examen_validar
BEFORE INSERT OR UPDATE ON entrega_examen
FOR EACH ROW EXECUTE FUNCTION fn_entrega_examen_validar();

-- ---------------------------------------------------------------------
-- 4. Permisos (mismo criterio que 05: la API no borra; el ETL solo lee)
-- ---------------------------------------------------------------------
GRANT ALL ON entrega_examen TO sigaf_admin;
GRANT USAGE ON SEQUENCE entrega_examen_entrega_examen_id_seq TO sigaf_admin, sigaf_api;
GRANT SELECT, INSERT, UPDATE ON entrega_examen TO sigaf_api;
GRANT SELECT ON entrega_examen TO sigaf_etl;
