-- =====================================================================
-- SIGAF · db/08_permisos_admin.sql  (issue #7, Ricardo)
-- Decisión D12: EXECUTE de fn_datos_alumno al ROL sigaf_api (hoy su único
--   miembro es sigaf_api_svc; lo comprueba S11 de pruebas_seguridad.sql),
--   para la ruta GET /admin/alumnos/{alumno_id}/datos.
--
-- Qué cambia respecto a 05:
--   * Antes solo sigaf_admin (la base) podía descifrar a cualquier alumno.
--   * Con esto, la API también; la única barrera para que solo lo haga un
--     administrador es requiere_rol(ADMINISTRADOR) en la API.
--   * La prueba S4 de pruebas_seguridad.sql comprobaba lo contrario y se
--     actualiza en el mismo cambio.
-- Lo que NO cambia: la API sigue sin leer alumno_datos_personales directo,
-- y el ETL (sigaf_etl) sigue sin poder usar la función.
--
-- Cambio trazable sobre 05 (no lo edita). Re-ejecutable: GRANT no falla si
-- el permiso ya existe. Se corre en el primario de cada fragmento (A y B).
-- Orden de carga: 01 -> 02 -> 03 -> 05 -> 06 -> 07 -> 08 -> 09
-- =====================================================================
SET search_path TO sigaf;

GRANT EXECUTE ON FUNCTION fn_datos_alumno(BIGINT) TO sigaf_api;
