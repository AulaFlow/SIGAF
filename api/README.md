# api

API de SIGAF con FastAPI (issue #7).

## Estructura

```
app/
  main.py              crear_app(): CORS, lifespan (abre/cierra el pool), rutas
  config.py            variables de entorno (nada de secretos en el código)
  dependencias.py      BD = conexión para las rutas (Depends)
  dominio/personas.py  Persona (abstracta) -> Alumno, Profesor, Administrador
  dominio/excepciones.py  errores de negocio (sin HTTP)
  datos/postgres.py    DB-API 2.0 (psycopg 3) + pool: una transacción por operación
  datos/errores.py     SQLSTATE de PostgreSQL -> excepción de negocio
  dominio/reglas.py    reglas puras (calificación 0-10, máx. 2 decimales)
  esquemas/            Pydantic: entrada con extra="forbid" y tipos estrictos; salida para OpenAPI
  repositorios/        el ÚNICO lugar con SQL (siempre con parámetros %s)
  servicios/           casos de uso por rol: alumno, profesor, inscripciones, estadísticas
  datos/mongo.py       lectura de MongoDB (pymongo): consultas y pipelines fijos
  rutas/               capa HTTP (#23): alumno, profesor, estadísticas; solo llaman servicios
  seguridad.py         usuario_actual() y requiere_rol() (la persona sale del token JWT, #11)
scripts/exportar_openapi.py  genera openapi.json para la app de Flutter
```

### Estadísticas (MongoDB)

Lee lo que dejó el ETL de `datos/analitica` en `sigaf_analitica`
(consistencia **eventual**: cada respuesta trae `actualizado_en`).

| Servicio | Quién | Colección |
|---|---|---|
| `mi_actividad` | el alumno (solo la suya) | `actividad_alumno` |
| `resumen_de_grupo` | el profesor (solo sus grupos; se verifica en PostgreSQL) | `resumen_grupo` |
| `distribucion` (rangos 0–10) | profesor y administrador | `historico_calificaciones` |
| `promedio_por_materia` | profesor y administrador | `resumen_grupo` |
| `entregas_por_centro` | profesor y administrador | `actividad_alumno` |

Si MongoDB no responde, la API sigue funcionando y solo estas operaciones dan
`ServicioNoDisponibleError` (503).

Reglas que aplican los servicios:

- `alumno_id`, `profesor_id` y `centro_academico_id` salen del usuario autenticado (objeto `Alumno`/`Profesor`), nunca de la petición. El centro decide el fragmento (A o B) con el enrutador del #6; sin centro se usa el primer fragmento.
- El profesor solo ve y modifica SUS grupos; si no es suyo responde "no existe" (no revela datos ajenos).
- La entrega no recibe `entregada_en`: la pone la base y el trigger decide `a_tiempo`, `tardia` o `SG001`.
- Pendientes = tareas que todavía se pueden entregar (`cierre_entrega > now()`); `solo_tardia` avisa si ya pasó la fecha límite.
- Tarea sin `margen_tardia_horas` usa el DEFAULT de la base (48 h); con margen, 0 a 8760 h.

## Variables de entorno

Copia `.env.example` como `.env` (git lo ignora) y llénalo. La API entra
**siempre** como `sigaf_api_svc` y **siempre con TLS**, también en desarrollo
(decisión del equipo).

| Variable | Obligatoria | Uso |
|---|---|---|
| `SIGAF_PASS_API` | sí | Contraseña de `sigaf_api_svc` (12+ caracteres) |
| `SIGAF_LLAVE_DATOS` | sí | Llave AES-256 de datos personales (32+) |
| `SIGAF_LLAVE_SEUDONIMO` | sí | Llave HMAC de la matrícula (32+) |
| `SIGAF_JWT_LLAVE` | sí | Llave que firma los tokens de sesión, HS256 (32+) |
| `SIGAF_JWT_MINUTOS` | no | Vida del token en minutos, 5 a 1440 (default 60) |
| `SIGAF_DB_HOST` / `SIGAF_DB_PORT` / `SIGAF_DB_NOMBRE` | no | `localhost` / `5432` / `postgres` |
| `SIGAF_DB_SSLMODE` | no | `require` (default), `verify-ca` o `verify-full`. Nunca sin TLS |
| `SIGAF_DB_SSLROOTCERT` | con `verify-*` | Ruta a `ca.crt` de `infra/postgres/certs` |
| `SIGAF_DB_POOL_MAX` | no | Conexiones máximas del pool (default 10) |
| `SIGAF_MONGO_URI` / `SIGAF_MONGO_DB` | no | `mongodb://localhost:27017` / `sigaf_analitica` |
| `SIGAF_CORS_ORIGENES` | no | Orígenes del cliente web separados por coma (no se permite `*`) |
| `SIGAF_DIR_ENTREGAS` | no | Carpeta de los archivos de las entregas (default `/datos/entregas`, el volumen `entregas` en Docker) |

## Errores de la base y cómo se traducen

| SQLSTATE | Origen | Excepción |
|---|---|---|
| `SG001` | `trg_estado_entrega` (db/07): entrega después de `fecha_limite + margen_tardia` (48 h por defecto) | `EntregaFueraDeTiempoError` |
| `P0002` | registro inexistente en procedimientos | `NoEncontradoError` |
| `P0001` | reglas (`RAISE`); "ya está inscrito" | `InscripcionDuplicadaError` / `ReglaDeNegocioError` |
| `23505` | UNIQUE (en `inscripcion`) | `InscripcionDuplicadaError` / `RegistroDuplicadoError` |
| `23514` | CHECK de calificación / otros | `CalificacionInvalidaError` / `DatoInvalidoError` |
| otro | conexión, permisos, llaves | no se traduce: se deja pasar |

## Errores HTTP (`app/errores_http.py`)

Todas las respuestas de error de negocio tienen la forma `{"error": "<código>", "mensaje": "<texto>"}`.
`error` es estable (para el código de la app); `mensaje` es para la persona y nunca lleva SQL,
nombres de tablas ni trazas.

| Excepción | HTTP | `error` |
|---|---|---|
| `NoEncontradoError` | 404 | `no_encontrado` |
| `PermisoDenegadoError` | 403 | `permiso_denegado` |
| `EntregaFueraDeTiempoError` | 409 | `entrega_fuera_de_tiempo` |
| `InscripcionDuplicadaError` | 409 | `inscripcion_duplicada` |
| `RegistroDuplicadoError` | 409 | `registro_duplicado` |
| `ReglaDeNegocioError` | 409 | `regla_de_negocio` |
| `CalificacionInvalidaError` | 422 | `calificacion_invalida` |
| `DatoInvalidoError` | 422 | `dato_invalido` |
| `ArchivoMuyGrandeError` | 413 | `archivo_muy_grande` |
| `TipoDeArchivoNoPermitidoError` | 415 | `tipo_de_archivo_no_permitido` |
| `ServicioNoDisponibleError` | 503 | `servicio_no_disponible` (mensaje fijo) |
| cualquier otra | 500 | `error_interno` (mensaje fijo; el detalle solo va al log) |

- Un solo manejador para `SigafError`: busca la traducción recorriendo la jerarquía de la
  excepción, así una subclase nueva hereda el código de su padre.
- Los 422 de validación de FastAPI (body o URL mal formados) conservan su formato `{"detail": [...]}`.

## Rutas HTTP (issue #23)

Cada ruta une la persona (`seguridad.py`), un servicio y sus esquemas. No hay SQL ni
consultas a MongoDB en `app/rutas/`. Documentación interactiva en `/docs`.

| Método y ruta | Servicio | Rol |
|---|---|---|
| `GET /alumno/datos` | `ServicioAlumno.mis_datos` | alumno |
| `GET /alumno/boleta` | `ServicioAlumno.boleta` | alumno |
| `GET /alumno/pendientes` | `ServicioAlumno.pendientes` | alumno |
| `GET /alumno/situacion` | `ServicioAlumno.situacion` | alumno |
| `POST /alumno/tareas/{tarea_id}/entregas` (201) | `ServicioAlumno.entregar` | alumno |
| `POST /alumno/tareas/{tarea_id}/entregas/archivo` (201, multipart) | `ServicioAlumno.entregar_archivo` | alumno |
| `POST /alumno/inscripciones` (201) | `ServicioInscripciones.inscribir` | alumno |
| `GET /alumno/actividad` | `ServicioEstadisticas.mi_actividad` | alumno |
| `GET /profesor/grupos` | `ServicioProfesor.grupos` | profesor |
| `GET /profesor/grupos/{grupo_id}/alumnos` | `ServicioProfesor.alumnos_de_grupo` | profesor |
| `POST /profesor/grupos/{grupo_id}/tareas` (201) | `ServicioProfesor.crear_tarea` | profesor |
| `PUT /profesor/entregas/{entrega_id}/calificacion` | `ServicioProfesor.calificar_entrega` | profesor |
| `GET /profesor/entregas/{entrega_id}/archivo` | `ServicioProfesor.archivo_de_entrega` | profesor |
| `POST /profesor/calificaciones` (201) | `ServicioProfesor.registrar_calificacion` | profesor |
| `GET /profesor/grupos/{grupo_id}/resumen` | `ServicioEstadisticas.resumen_de_grupo` | profesor |
| `GET /estadisticas/distribucion?periodo=&tipo=` | `ServicioEstadisticas.distribucion` | profesor, admin |
| `GET /estadisticas/promedio-por-materia?periodo=&cuantas=` | `ServicioEstadisticas.promedio_por_materia` | profesor, admin |
| `GET /estadisticas/entregas-por-centro?periodo=` | `ServicioEstadisticas.entregas_por_centro` | profesor, admin |
| `POST /admin/inscripciones` (201) | `ServicioAdministrador.inscribir` | admin |
| `GET /admin/alumnos/{alumno_id}/datos` | `ServicioAdministrador.datos_alumno` | admin |

- Sin token: **401**. Rol equivocado: **403** (se revisa antes de llamar al servicio).
- Ids en la URL: enteros positivos que caben en BIGINT; si no, **422**.
- Hasta que llegue el login del #11, `usuario_actual()` responde siempre 401: no hay usuario falso en la app.
- Contrato para la app: `python scripts/exportar_openapi.py` genera `api/openapi.json`.

### Archivos de las entregas (#29)

La app manda la foto (o un PDF) en `POST /alumno/tareas/{tarea_id}/entregas/archivo`
como `multipart/form-data` con el campo `archivo`. La ruta JSON de siempre sigue igual
(entrega sin archivo o solo metadatos), para no romper la app.

- **Tipo por contenido:** se aceptan JPEG, PNG y PDF según sus primeros bytes ("firma
  mágica"); el nombre y el `Content-Type` del cliente se ignoran. Otro tipo: **415**.
- **Tamaño:** máximo 50 MB, igual que el `CHECK` de `entrega`. Si el cliente manda
  `Content-Length` mayor, se rechaza con **413** antes de leer el cuerpo; si no lo manda,
  el límite se aplica al copiar el archivo.
- **Nombre:** `<tarea_id>/<uuid>.<ext>`, lo pone la API. Nunca el del cliente (sin `../`
  ni datos personales en disco). Esa ruta es la que queda en `entrega.archivo_ruta`.
- **Sin huérfanos:** primero se revisa que la tarea sea del alumno (si no, ni se toca el
  disco), luego se guarda y al final el `INSERT`. Si la base rechaza la entrega (fuera
  de tiempo, ya entregada) se borra el archivo.
- **Descarga:** `GET /profesor/entregas/{entrega_id}/archivo` solo para el profesor del
  grupo; 404 igual si no existe, si es de otro grupo o si no tiene archivo (las entregas
  de antes del #29 solo tienen metadatos). Va con `X-Content-Type-Options: nosniff`.
- **Dónde viven:** `app/datos/archivos.py` (`AlmacenDeArchivos`), en el volumen
  `entregas` del contenedor de la API. No se replican como la base ni los cubre
  `respaldar.sh` (que es `pg_dump`): limitación conocida.

### Administrador (#7)

El administrador no tiene centro, así que su token no dice a qué fragmento ir.
`ServicioAdministrador` primero busca el centro del grupo (inscribir) o del alumno
(datos personales) y luego abre la transacción solo en ese fragmento.

- **Provisional, pendiente de decisión del equipo:** el centro se busca preguntando en
  todos los fragmentos (`BaseDistribuida.en_todos`). Cambiar de estrategia solo toca
  `ServicioAdministrador._ubicar`.
- Si el alumno es de otro centro que el grupo, en ese fragmento no existe y
  `sp_inscribir_alumno` responde 404.
- `GET /admin/alumnos/{alumno_id}/datos` usa `fn_datos_alumno` y necesita
  `db/08_permisos_admin.sql` (decisión de seguridad pendiente); sin él, la base niega el
  permiso y la API responde 500.

## Correr con Docker (issue #28)

La API es un servicio más de `db/docker-compose.yml`. Las variables salen de
`db/.env` (copia `db/.env.example`): además de las contraseñas de la base hacen
falta `SIGAF_LLAVE_DATOS` y `SIGAF_LLAVE_SEUDONIMO`, **las mismas** con las que
se cargaron los datos.

```bash
cd db
docker compose up -d --build          # levanta todo, también la API
curl http://localhost:8000/health     # {"status":"ok"}; docs en http://localhost:8000/docs
curl --cacert ca.crt https://localhost:8443/health   # por HTTPS (ver docs/https_api.md)
docker compose logs -f api
```

Cómo queda:

- Imagen `python:3.12-slim`, usuario `sigaf` (no root), sin secretos: `.env`,
  pruebas y llaves no entran (`api/.dockerignore`). pytest y httpx viven en
  `requirements-dev.txt`, así la imagen solo trae lo que la app usa.
- Entra como `sigaf_api_svc` a A por `haproxy:5432` y, con `directorio_fragmento`,
  a B por `haproxy:5434`. **TLS obligatorio** con `verify-ca`: revisa que el
  certificado lo firmó la CA de SIGAF. No es `verify-full` porque los
  certificados dicen `pg-a1`, `pg-b1`... y no `haproxy` (igual que el ETL).
- Solo monta el volumen `ca-publica`, que tiene únicamente `ca.crt`; nunca ve
  `ca.key` ni las llaves de los nodos.
- El puerto 8000 (HTTP) solo escucha en `127.0.0.1`, para depurar en la misma PC.
  Desde la red (emulador, celular, otra PC) se entra **solo por HTTPS** en el
  8443, por el servicio `https` del compose (D14). Detalles y cómo darle el
  certificado a la app: `docs/https_api.md`.
- `restart: unless-stopped`: si la base aún no está lista, la API falla al
  arrancar y Docker la vuelve a levantar sola. El healthcheck pega a `/health`.

## Correr sin Docker (desarrollo)

```bash
cd api
pip install -r requirements-dev.txt
uvicorn app.main:crear_app --factory --env-file .env --reload   # http://localhost:8000/docs
ruff check . && bandit -r app -c pyproject.toml && pip-audit -r requirements.txt && pytest
```

Las pruebas de `tests/test_integracion_postgres.py` usan la base real y se
omiten si no está definida `SIGAF_PASS_API` (por eso el CI no las corre).
Requieren `db/07_margen_entrega.sql` aplicado y TLS activo en `sigaf-db`:

```bash
set -a; source .env; set +a
pytest tests/test_integracion_postgres.py -v --no-cov
```

`tests/test_integracion_auth.py` (login, #11) además necesita `db/09_bitacora_acceso.sql` y
`db/pruebas.sql` cargados, con `SIGAF_LLAVE_DATOS` y `SIGAF_LLAVE_SEUDONIMO` iguales a las de
`pruebas.sql`. Entra con la contraseña de desarrollo de `db/README.md` y no deja renglones en
`bitacora_acceso` (cada transacción termina en rollback).

En Windows usa `SIGAF_DB_HOST=127.0.0.1` y no `localhost`: `localhost` puede resolverse a
`::1` y la conexión se queda esperando si Docker solo publica el puerto en IPv4.
