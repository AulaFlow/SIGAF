-- =====================================================================
-- SIGAF · usuario sigaf_rewind (issue #64)
-- Patroni lo usa para revisar al líder desde las réplicas: si el nodo viejo
-- quedó en otra línea de tiempo tras un failover, lo detecta y lo reconstruye
-- solo (remove_data_directory_on_diverged_timelines) en vez de quedarse
-- atorado hasta un patronictl reinit a mano.
--
-- Mínimo privilegio: solo LOGIN, sin permisos en tablas. Con use_pg_rewind: false, Patroni solo corre
-- SELECT pg_is_in_recovery() y lee pg_control_checkpoint() con este usuario;
-- las funciones de archivos (pg_ls_dir, pg_read_binary_file...) son para
-- pg_rewind, que no usamos, y no se le dan.
--
-- Uso: psql -v pass_rewind='...' -f crear_usuario.sql   (se puede repetir)
-- =====================================================================
\set ON_ERROR_STOP on
-- La contraseña no debe quedar en el log (log_statement = ddl la escribiría).
SET log_statement = 'none';
SET log_min_error_statement = 'panic';

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sigaf_rewind') THEN
        CREATE ROLE sigaf_rewind LOGIN;
    END IF;
END
$$;

ALTER ROLE sigaf_rewind WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION
    PASSWORD :'pass_rewind';
-- SIN default_transaction_read_only: Patroni se conecta al líder con
-- target_session_attrs=read-write y libpq rechaza una sesión de solo lectura
-- ("session is read-only"). No hace falta: el rol no tiene permisos sobre
-- ninguna tabla, así que no puede escribir nada.
ALTER ROLE sigaf_rewind RESET default_transaction_read_only;
