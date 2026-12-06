-- =====================================================================
-- SIGAF · db/13_estado_copia.sql  (issue #27, D20)
-- Cuando un fragmento no responde, la API lee de su copia (standby cluster
-- en la otra máquina) y le dice a la app qué tan al día está esa copia:
--   replicado_hasta  hora del último commit que la copia ya aplicó
--                    (pg_last_xact_replay_timestamp)
--   ultimo_contacto  última vez que la copia supo del primario
--                    (pg_stat_wal_receiver.last_msg_receipt_time)
-- Las dos juntas: si el fragmento no escribe nada en un rato, la primera
-- se ve vieja aunque la copia esté al día; la segunda lo aclara.
--
-- pg_stat_wal_receiver solo muestra sus columnas a roles con
-- pg_read_all_stats. En lugar de darle ese rol a la API (vería las
-- consultas de todos), esta función SECURITY DEFINER regresa solo esas dos
-- horas (mismo patrón que D12). En un primario regresa NULL en ambas.
--
-- Se corre en el primario de cada fragmento (A y B); la copia la recibe por
-- la replicación. Re-ejecutable. Orden: ... -> 11 -> 12 -> 13
-- =====================================================================
SET search_path TO sigaf;

CREATE OR REPLACE FUNCTION fn_estado_copia()
RETURNS TABLE (replicado_hasta TIMESTAMPTZ, ultimo_contacto TIMESTAMPTZ)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT pg_last_xact_replay_timestamp(),
           (SELECT last_msg_receipt_time FROM pg_stat_wal_receiver LIMIT 1);
$$;

REVOKE ALL ON FUNCTION fn_estado_copia() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION fn_estado_copia() TO sigaf_api;
