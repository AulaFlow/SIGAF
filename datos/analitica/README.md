# Análisis con MongoDB y gráficas (issues #14 y #15)

Copia indicadores de los fragmentos de PostgreSQL a MongoDB (ETL por lotes,
consistencia eventual) y genera las 3 gráficas que eligió el equipo con Matplotlib, más 2 de la
alerta de riesgo (`4_semaforo_por_centro.png` y `5_promedio_vs_incumplidas.png`, leen `riesgo_alumno`).

```
PostgreSQL fragmento A ─┐                       ┌─ 1_distribucion_calificaciones.png
                        ├─ ETL (sigaf_etl_svc) ─► MongoDB ─┼─ 2_promedio_por_materia.png
PostgreSQL fragmento B ─┘     solo lectura       └─ 3_entregas_a_tiempo_vs_tardias.png
```

## Colecciones

| Colección | `_id` | Qué guarda |
|---|---|---|
| `resumen_grupo` | `periodo:grupo_id` | alumnos, promedio, % aprobados y % asistencia por grupo |
| `actividad_alumno` | `periodo:alumno_id` | entregas a tiempo, tardías, no entregadas y faltas (sin datos personales) |
| `historico_calificaciones` | `calificacion_id` | cada calificación con materia, periodo, tipo y centro |
| `riesgo_alumno` | `periodo:alumno_id` | semáforo de riesgo (rojo, amarillo, verde) con promedio, % de entregas incumplidas, faltas y motivos; lo escribe `python -m analitica riesgo`, no el ETL |

El `_id` es estable: volver a correr el ETL **reemplaza** los documentos, no los duplica.
El ETL usa la cuenta `sigaf_etl_svc`, que no puede leer nombres, usuarios ni mensajes.

## Diseño (POO)

- `modelos.py`: `Documento` (clase base abstracta) y sus subclases `ResumenGrupo`, `ActividadAlumno`, `RegistroCalificacion`.
- `fuentes.py`: `FuentePostgres`, un administrador de contexto (`with`) de solo lectura que lee por lotes con DB-API.
- `repositorio.py`: `RepositorioAnalitico` (interfaz) y `RepositorioMongo` (pymongo). El ETL y las gráficas dependen de la interfaz, no de pymongo.
- `etl.py`: `ProcesoETL` recorre los fragmentos y escribe en lotes; si un fragmento falla, lanza `ETLError` indicando cuál.
- `graficas.py`: `Grafica` (plantilla) y una subclase por gráfica (polimorfismo). Cada una define su consulta de agregación en MongoDB y cómo dibujarla. `SemaforoPorCentro` y `DispersionRiesgo` usan los colores de estado (rojo, ámbar, verde) siempre con etiqueta, y en la dispersión también con una forma distinta, para que no dependa solo del color (daltonismo).
- `riesgo.py`: alerta temprana. `AnalisisRiesgo` lee `actividad_alumno` e `historico_calificaciones`, calcula con pandas y asigna el semáforo con `clasificar()` (función pura); los umbrales son constantes al inicio del archivo. Solo usa `alumno_id`.
  - **Rojo:** promedio menor a 6.0 (reprobando, por sí solo), o 8 faltas o más en el periodo.
  - **Amarillo:** promedio menor a 7.0, o más del 15 % de entregas incumplidas (tardías + no entregadas), o 4 faltas o más.
  - **Verde:** ninguna de las anteriores. Un alumno sin calificaciones no puede ser rojo por promedio; se clasifica por entregas y faltas.
  - Las entregas incumplidas no dan rojo por sí solas. Las faltas son un conteo absoluto: `actividad_alumno` no trae el total de clases.

## Uso

```bash
cd datos/analitica
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
docker run --name sigaf-mongo -p 27017:27017 -d mongo:7      # MongoDB local

export SIGAF_DSN="postgresql://sigaf_etl_svc@localhost:5432/postgres"
export PGPASSWORD=<contraseña de sigaf_etl_svc>
python -m analitica etl
python -m analitica riesgo --periodo 2026-AGO-DIC            # riesgo_alumno + reportes/riesgo_2026-AGO-DIC.csv
python -m analitica graficas --periodo 2026-AGO-DIC          # PNG en graficas/ (sin 'riesgo' antes, se salta las 2 de riesgo con un aviso)
```

Con los dos fragmentos:
`export SIGAF_FRAGMENTOS="A=postgresql://sigaf_etl_svc@laptop1/postgres;B=postgresql://sigaf_etl_svc@laptop2/postgres"`

## Con Docker y los fragmentos reales A y B (issue #8)

MongoDB ya viene en `db/docker-compose.yml` (servicio `mongo`, con usuario `sigaf` y la
contraseña `SIGAF_PASS_MONGO` del `db/.env`; solo escucha en `127.0.0.1:27017`).
El contenedor del ETL lee A por `haproxy:5432` y B por `haproxy:5434`, con TLS (`verify-ca`).

```bash
cd db && docker compose up -d && cd ..                                   # Patroni + HAProxy + MongoDB
docker run --rm --network sigaf_default -v sigaf_certs:/certs:ro --env-file db/.env sigaf-reparto todo
docker build -t sigaf-analitica datos/analitica
docker run --rm --network sigaf_default -v sigaf_certs:/certs:ro --env-file db/.env sigaf-analitica etl
docker run --rm --network sigaf_default --env-file db/.env -v "$PWD/graficas:/app/graficas" \
    sigaf-analitica graficas --periodo 2026-AGO-DIC
```

En Git Bash (Windows) antepón `MSYS_NO_PATHCONV=1` a los `docker run`.

Resultado esperado con los datos del generador: `historico_calificaciones` = 30,000
(14,700 de A + 15,300 de B), los 6 centros presentes y el mismo promedio por centro que en
PostgreSQL. Volver a correr el ETL no duplica (reemplaza por `_id`).

Para la API: `SIGAF_MONGO_URI=mongodb://sigaf:<SIGAF_PASS_MONGO>@mongo:27017/?authSource=admin`.

## Pruebas

```bash
pytest     # ETL y gráficas con MongoDB en memoria (mongomock)

# además, ETL real desde PostgreSQL (tarda ~1 min por mongomock)
SIGAF_DSN_ETL_PRUEBAS="postgresql://sigaf_etl_svc@localhost:5432/postgres" PGPASSWORD=... pytest
```

## Extras de ingeniería de datos

### 1. Validación con pandera (`analitica/validacion.py`)

Antes de escribir en MongoDB, el ETL arma un DataFrame por colección con lo que leyó del
fragmento y lo valida contra un `DataFrameSchema`:

| Colección | Reglas |
|---|---|
| `resumen_grupo` | tipos; `grupo_id` único; `promedio` 0–10 o nulo; porcentajes 0–100 o nulos; `alumnos` ≥ 0 |
| `actividad_alumno` | tipos; (`alumno_id`, `periodo`) único; conteos ≥ 0 sin nulos |
| `historico_calificaciones` | tipos; `calificacion_id` único; `valor` de 0 a 10 sin nulos; `tipo` ∈ parcial1/2/3, final |

Todas: `periodo` con formato `2026-AGO-DIC`, textos no vacíos, sin columnas de más (`strict`).
Se valida con `lazy=True` (junta todos los errores). Si algo falla, el ETL se detiene con
`ValidacionETLError`, **no escribe nada de ese fragmento** y el CLI imprime el reporte y sale con 1 (ejemplo):

```
Error: Validación de datos FALLÓ en el fragmento B: 1 problema(s). No se escribió nada de este fragmento en MongoDB.
  historico_calificaciones (15300 filas):
    - valor: fuera de rango [in_range(0, 10)] -> 1 fila(s); ejemplos: 10.5 (calificacion_id=1000000042)
```

### 2. DuckDB leyendo PostgreSQL (`analitica/columnar.py`, `analitica/comparar.py`)

`AnaliticaDuckDB.desde_postgres(dsn)` hace `ATTACH '<dsn>' AS pg (TYPE postgres, READ_ONLY)` y consulta
`pg.sigaf.*` con SQL de DuckDB (asistencia y entregas por materia, distribución de calificaciones).
Usa la cuenta de solo lectura del ETL; la contraseña llega por `PGPASSWORD`. La primera vez descarga
la extensión `postgres` de DuckDB (necesita internet una vez; queda en `~/.duckdb/extensions`).

```bash
export SIGAF_DSN="postgresql://sigaf_etl_svc@localhost:5432/postgres" PGPASSWORD=...
python -m analitica.comparar --repeticiones 5
```

Mide (mediana de N corridas) DuckDB + ATTACH contra pandas (leer con psycopg + merge/groupby),
separa lectura y cálculo, corre DuckDB sobre los mismos DataFrames y revisa que los dos motores
den los mismos resultados (sale con 2 si no).

### 3. Tablero en Streamlit (`tablero_app.py`, datos en `analitica/tablero.py`)

```bash
export SIGAF_MONGO_URI="mongodb://sigaf:<SIGAF_PASS_MONGO>@localhost:27017/?authSource=admin"
streamlit run tablero_app.py
```

Solo lee las colecciones que llena el ETL: asistencia por materia (`resumen_grupo`, ponderada por
alumnos), entregas tardías por centro (`actividad_alumno` no guarda materia) y distribución de
calificaciones (`historico_calificaciones`), con filtros de periodo y tipo de calificación.
Las gráficas son las mismas de `graficas.py` (matplotlib, con `st.pyplot`), así el tablero y los PNG
del CLI se ven igual; `AsistenciaPorMateria` existe solo para el tablero.

La sección **Alumnos en riesgo** lee `riesgo_alumno` (hay que correr antes `python -m analitica riesgo`):
conteo por color, las dos gráficas de riesgo, la tabla filtrable por centro (el periodo es el filtro de
arriba) y un botón para descargar el CSV. Solo muestra `alumno_id`.
Las pruebas usan mongomock y `streamlit.testing.v1.AppTest`.
