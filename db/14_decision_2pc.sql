-- =====================================================================
-- SIGAF · db/14_decision_2pc.sql  (issue #27, D20; 2PC del #62)
-- Registro de la decisión del commit en dos fases.
--
-- La API inserta aquí el gid en la MISMA transacción que prepara en el
-- primer fragmento (A). Así la fila existe si y solo si A confirmó:
--   fila en A           -> la decisión fue "confirmar": se confirma en todos
--   sin fila en A       -> nadie confirmó: se revierte en todos
-- (Antes se deducía de "A ya no la tiene preparada", y eso fallaba si la
-- VPN se cortaba justo después del PREPARE de B: A se revertía y B se
-- confirmaba al recuperar.)
--
-- Se carga en A y en B (mismo esquema en los dos), aunque solo se usa en
-- el primer fragmento. recuperar_2pc() borra las filas viejas.
-- Re-ejecutable. Orden: ... -> 13 -> 14
-- =====================================================================
SET search_path TO sigaf;

CREATE TABLE IF NOT EXISTS decision_2pc (
    gid        TEXT PRIMARY KEY,
    creada_en  TIMESTAMPTZ NOT NULL DEFAULT now()
);

REVOKE ALL ON decision_2pc FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON decision_2pc TO sigaf_api;
