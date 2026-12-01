-- =====================================================================
-- SIGAF · db/12_mensajeria.sql  (issue #7, Ricardo)
-- Mensajería: chat de grupo y directo alumno-profesor sobre las tablas de
-- 01 (conversacion, participante_conversacion, mensaje).
--
-- Decisiones de Ricardo (2026-12-01):
--   * Una sola conversación por grupo y una sola por pareja alumno-profesor,
--     garantizado por la base con índices únicos (aunque lleguen dos
--     peticiones al mismo tiempo, la segunda no crea otra).
--   * Escriben y leen solo inscritos activos y su profesor; el directo, solo
--     mientras compartan un grupo activo (eso lo revisa la API).
--   * Texto plano protegido por los permisos de rol y TLS.
--   * Leídos: solo el contador de no leídos con ultimo_leido_en.
--
-- La directa guarda alumno_id y profesor_id para poder exigir la pareja
-- única; participante_conversacion queda para el estado de lectura.
--
-- Cambio trazable: no edita 01 ni 02. Re-ejecutable.
-- Orden de carga: 01 -> 02 -> 03 -> 05 -> 06 -> 07 -> 08 -> 09 -> 10 -> 11 -> 12
-- =====================================================================
SET search_path TO sigaf;
SET client_min_messages = warning;

-- ---------------------------------------------------------------------
-- 1. La pareja de la conversación directa
-- ---------------------------------------------------------------------
ALTER TABLE conversacion
    ADD COLUMN IF NOT EXISTS alumno_id   BIGINT REFERENCES alumno (alumno_id),
    ADD COLUMN IF NOT EXISTS profesor_id BIGINT REFERENCES profesor (profesor_id);

-- Las directas que ya existían (las del generador) toman la pareja de sus
-- participantes, solo si en este fragmento existen el alumno y el profesor.
UPDATE conversacion c
SET alumno_id = par.alumno_id, profesor_id = par.profesor_id
FROM (SELECT pa.conversacion_id, a.alumno_id, p.profesor_id
      FROM participante_conversacion pa
      JOIN alumno a                     ON a.usuario_id = pa.usuario_id
      JOIN participante_conversacion pp ON pp.conversacion_id = pa.conversacion_id
      JOIN profesor p                   ON p.usuario_id = pp.usuario_id) par
WHERE par.conversacion_id = c.conversacion_id
  AND c.tipo = 'directa' AND c.alumno_id IS NULL;

-- Directa: alumno y profesor, sin grupo. De grupo: ninguno de los dos.
-- (El CHECK de 01 ya exige grupo_id solo en las de grupo.)
-- NOT VALID (decisión de Ricardo): no revisa las filas que ya existían. Las
-- directas viejas del fragmento A cuyo alumno vive en B no pueden tener su
-- pareja; se quedan así y nadie las ve (la API pide la pareja). Toda fila
-- nueva o modificada sí cumple la regla.
ALTER TABLE conversacion DROP CONSTRAINT IF EXISTS conversacion_pareja_check;
ALTER TABLE conversacion ADD CONSTRAINT conversacion_pareja_check CHECK (
    (tipo = 'directa') = (alumno_id IS NOT NULL)
    AND (alumno_id IS NULL) = (profesor_id IS NULL)
) NOT VALID;

-- ---------------------------------------------------------------------
-- 2. Una por grupo y una por pareja
-- ---------------------------------------------------------------------
CREATE UNIQUE INDEX IF NOT EXISTS uq_conversacion_grupo
    ON conversacion (grupo_id) WHERE tipo = 'grupo';
CREATE UNIQUE INDEX IF NOT EXISTS uq_conversacion_directa
    ON conversacion (alumno_id, profesor_id) WHERE tipo = 'directa';

-- Para la lista de conversaciones de un profesor (las del alumno usan el
-- índice único, que empieza por alumno_id).
CREATE INDEX IF NOT EXISTS idx_conversacion_profesor
    ON conversacion (profesor_id) WHERE tipo = 'directa';

-- Los permisos de sigaf_api sobre estas tablas ya están en 05_seguridad.sql
-- (SELECT, INSERT, UPDATE; sin DELETE).
