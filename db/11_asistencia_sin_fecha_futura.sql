-- =====================================================================
-- SIGAF · db/11_asistencia_sin_fecha_futura.sql  (issue #7, Ricardo)
-- Hallazgo de Salvador en la revisión del #45: se podía pasar lista con una
-- fecha futura. Decisión de Ricardo: la regla va en la API (422 con el campo)
-- Y en la base (este trigger), para que tampoco se la salte un script o el admin.
--
-- "Hoy" es el día en Aguascalientes (America/Mexico_City), no el del servidor:
-- los contenedores corren en UTC y en la noche UTC ya es el día siguiente.
-- Las fechas pasadas se permiten (corregir o capturar una lista atrasada).
--
-- Cambio trazable: no edita 01 ni 03. Re-ejecutable.
-- Orden de carga: 01 -> 02 -> 03 -> 05 -> 06 -> 07 -> 08 -> 09 -> 10 -> 11
-- =====================================================================
SET search_path TO sigaf;
SET client_min_messages = warning;

CREATE OR REPLACE FUNCTION fn_asistencia_sin_fecha_futura()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.fecha > (now() AT TIME ZONE 'America/Mexico_City')::date THEN
        RAISE EXCEPTION 'No se puede pasar lista de una fecha futura (%)', NEW.fecha
            USING ERRCODE = 'P0001';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_asistencia_sin_fecha_futura ON asistencia;
CREATE TRIGGER trg_asistencia_sin_fecha_futura
BEFORE INSERT OR UPDATE OF fecha ON asistencia
FOR EACH ROW EXECUTE FUNCTION fn_asistencia_sin_fecha_futura();
