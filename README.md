# SIGAF

Sistema de gestión académica con **base de datos distribuida**: alumnos, profesores, grupos,
tareas, exámenes, calificaciones, asistencia y mensajería, repartidos entre dos fragmentos de
PostgreSQL con alta disponibilidad, más una base de análisis en MongoDB.

> Proyecto escolar de la organización **AulaFlow**. Todos los datos del repositorio son
> **sintéticos** (D15): no hay datos de personas reales ni secretos en el repo.

## Para quién es

Una institución con varios **centros académicos** (en los datos de prueba: CCB, CCSH, CCA,
CCEA, CCS y CCDC) y tres tipos de usuario:

| Rol | Qué hace en SIGAF |
|---|---|
| **Alumno** | Ve sus materias, boleta, situación académica, tareas pendientes, asistencias y exámenes; entrega tareas, contesta exámenes y escribe a sus profesores |
| **Profesor** | Administra **sus** grupos: tareas, exámenes, calificaciones, pase de lista y mensajes; ve estadísticas de sus grupos |
| **Administrador** | Da de alta alumnos, profesores, grupos y horarios; inscribe; consulta datos personales y estadísticas generales |

Se usa desde una app Flutter (Android, Windows y web) que habla con la API solo por HTTPS.

## Arquitectura

```
  App Flutter (Android / Windows / Web)
          │  HTTPS 8443 (TLS 1.2/1.3, CA de SIGAF)
          ▼
  ┌──────────────┐      ┌───────────────────────────┐
  │ https        │ ───► │ api (FastAPI, :8000 local)│ ─── MongoDB (analítica, solo lectura)
  │ HAProxy      │      │ JWT, roles, enrutador A/B │            ▲
  └──────────────┘      └─────────────┬─────────────┘            │ ETL (sigaf_etl, solo lectura)
                                      │ PostgreSQL con TLS        │
                                      ▼                           │
                        ┌──────────── haproxy ────────────┐       │
                        │ 5432/5433 = A   5434/5435 = B   │ ──────┘
                        └──────┬──────────────────┬───────┘
                               ▼                  ▼
                     Fragmento A (CP)       Fragmento B (CP)
                     pg-a1 ⇄ pg-a2          pg-b1 ⇄ pg-b2
                     CCB, CCSH, CCA         CCEA, CCS, CCDC
                     (Patroni + etcd, réplica síncrona)
```

- **Fragmentación** (D1–D3, D6): horizontal por `centro_academico_id`; lo académico de un grupo
  vive en el fragmento de su centro; catálogos y usuarios se replican en los dos. Los datos
  personales del alumno van en una tabla aparte, **cifrados** (AES-256), y la matrícula se
  guarda solo como seudónimo (HMAC-SHA256).
- **Alta disponibilidad** (D5, D9): cada fragmento es un clúster Patroni con primario y réplica
  **síncrona** (CP estricto); si cae el primario, Patroni promueve la réplica y HAProxy la sigue.
- **Dos máquinas por VPN** (D17, D20): en la demo, la Mac tiene el fragmento A y la Fedora el B,
  cada una con una copia de solo lectura del otro, unidas por Tailscale. Si se corta la VPN, las
  lecturas del otro fragmento salen de la copia (marcadas con `X-SIGAF-Origen: copia`) y las
  escrituras en él dan 503. En una sola PC, `docker compose up -d` levanta A y B completos.
- **Escrituras en los dos fragmentos** (usuarios): commit en dos fases (#62).
- **Analítica**: un ETL copia indicadores (sin datos personales) a MongoDB; consistencia eventual.
- **Seguridad**: roles de base con mínimo privilegio, bitácora de accesos y de calificaciones,
  TLS en todos los tramos de red, respaldos diarios firmados con Ed25519.

| Carpeta | Qué hay |
|---|---|
| [`db/`](db/README.md) | Esquema SQL (01–14), Patroni, HAProxy, `docker-compose`, respaldos, monitoreo |
| [`api/`](api/README.md) | API FastAPI: rutas por rol, servicios, repositorios, pruebas |
| [`app/`](app/) | App Flutter |
| [`datos/`](datos/) | [Generador](datos/generador/README.md) de datos sintéticos, [limpieza](datos/limpieza/README.md), [reparto](datos/reparto/README.md) en A/B y [analítica](datos/analitica/README.md) (ETL a MongoDB y gráficas) |
| [`infra/`](infra/) | Certificados de PostgreSQL (CA de SIGAF) y HAProxy de HTTPS |
| [`docs/`](docs/) | Decisiones, guías y seguridad (ver abajo) |

## Cómo levantarlo

Requisitos: Docker con Compose v2 y Git Bash en Windows (los scripts son `bash`).

### 1. Configurar

```bash
cd db
cp .env.example .env
```

En `db/.env`, cambia todas las contraseñas `cambia_esto_*` y pon llaves nuevas
(32 caracteres o más) en `SIGAF_LLAVE_DATOS`, `SIGAF_LLAVE_SEUDONIMO` y `SIGAF_JWT_LLAVE`:

```bash
openssl rand -hex 32     # una vez por llave
```

**Guarda las llaves de datos y de seudónimo**: sin ellas no se pueden leer los nombres ni
iniciar sesión con los datos ya cargados. `db/.env` no se sube a git.

Crea la llave que firma los respaldos, **fuera del repo** (una vez por PC; D16):

```bash
bash respaldos/generar_llave_firma.sh ../../sigaf-secretos/firma_respaldos.key
```

y escribe las rutas que imprime en `SIGAF_LLAVE_FIRMA_RESPALDOS` y `SIGAF_PUB_FIRMA_RESPALDOS`.

### 2. Levantar

```bash
docker compose up -d --build
docker compose exec pg-a1 patronictl list      # Leader + Sync Standby en streaming
docker compose exec pg-b1 patronictl list
```

El primer arranque crea la CA de SIGAF y los certificados, y carga el esquema y la seguridad
(`db/01` a `db/14`) en cada fragmento.

### 3. Cargar los datos sintéticos

Desde la raíz del repo (en Git Bash antepón `MSYS_NO_PATHCONV=1` a cada `docker run`):

```bash
docker build -t sigaf-reparto -f datos/reparto/Dockerfile datos
docker run --rm --network sigaf_default -v sigaf_certs:/certs:ro --env-file db/.env sigaf-reparto todo

docker build -t sigaf-analitica datos/analitica
docker run --rm --network sigaf_default -v sigaf_certs:/certs:ro --env-file db/.env sigaf-analitica etl
```

Para probar el login con cuentas conocidas en una base de desarrollo, ver
[cuentas de prueba](db/README.md#cuentas-para-probar-el-inicio-de-sesión-pruebassql-11)
(nunca en producción).

### 4. HTTPS

La API sale a la red **solo** por `https://<PC>:8443`, con un certificado firmado por la CA
de SIGAF. El puerto 8000 sin TLS solo escucha en `127.0.0.1`.

```bash
cd db
docker compose cp api:/ca/ca.crt ./ca.crt
curl --cacert ca.crt https://localhost:8443/health        # {"status":"ok"}
```

- Para entrar desde un celular u otra PC, agrega la IP de la PC en `SIGAF_API_NOMBRES` de
  `db/.env`, y corre `docker compose up -d` y `docker compose restart https`.
- La app trae `ca.crt` adentro y confía solo en esa CA; para la web hay que instalarla en la PC.
  Detalles en [`docs/https_api.md`](docs/https_api.md).

### 5. Correr la app

Copia `db/ca.crt` a `app/assets/certs/sigaf_ca.crt` y compila con la URL del servidor:

```bash
cd app
flutter run -d windows                                            # usa https://localhost:8443
flutter build apk --dart-define=API_URL=https://10.0.2.2:8443     # emulador de Android
```

### Apagar

```bash
cd db
docker compose down
```

**Nunca** `docker compose down -v`: borra los volúmenes, es decir, los datos, los respaldos y la
CA (las apps ya compiladas dejan de confiar en el servidor).

### Dos máquinas por VPN (Mac + Fedora)

Solo para la demo con el nodo remoto: en `db/.env` de cada máquina van `SIGAF_IP_MAC`,
`SIGAF_IP_FEDORA` (de `tailscale ip -4`, fuera del repo) y su `COMPOSE_FILE`. Ver
[un fragmento completo por máquina](db/README.md#un-fragmento-completo-por-máquina-27-d20).

## Equipo

| Integrante | A cargo de |
|---|---|
| Angel Ricardo Figueroa Flores | Esquema y fragmentación, seguridad de la base (roles, cifrado, TLS), datos sintéticos y analítica, VPN y nodo remoto, firma de respaldos |
| Álvaro Alexis Acosta Villalpando | Alta disponibilidad (Patroni, etcd, HAProxy), monitoreo, respaldos y API en Docker |
| Kevin Matthew Saldívar Morales | App Flutter y HTTPS en la app |
| Salvador Olivares Mauricio | Seguridad de la API (login, JWT, bitácora de accesos), HTTPS de la API, escaneo de vulnerabilidades y marco legal |

El uso de IA (Claude) está registrado en [`docs/bitacora_ia.md`](docs/bitacora_ia.md): presentó
alternativas y ayudó a redactar; las decisiones las tomó el equipo.

## Documentación

| Documento | Contenido |
|---|---|
| [`docs/decisiones.md`](docs/decisiones.md) | Registro de decisiones D1–D20 con alternativas y justificación |
| [`docs/https_api.md`](docs/https_api.md) | HTTPS de la API, certificados y configuración de la app |
| [`docs/monitoreo_respaldos.md`](docs/monitoreo_respaldos.md) | Monitoreo, respaldos firmados y prueba de recuperación |
| [`docs/prueba_caida.md`](docs/prueba_caida.md) | Prueba de caída y failover |
| [`docs/seguridad/analisis_riesgos.md`](docs/seguridad/analisis_riesgos.md) | Análisis de riesgos (C-I-A) |
| [`docs/seguridad/escaneo_vulnerabilidades.md`](docs/seguridad/escaneo_vulnerabilidades.md) | Escaneo con OWASP ZAP y nmap |
| [`docs/seguridad/marco_legal.md`](docs/seguridad/marco_legal.md) | LFPDPPP 2025, aviso de privacidad y derechos ARCO |
| [`docs/bitacora_ia.md`](docs/bitacora_ia.md) | Bitácora de uso de IA |
| [`db/README.md`](db/README.md) | Orden de carga del SQL, cuentas de prueba, operación por VPN, 2PC |
| [`api/README.md`](api/README.md) | Estructura de la API, variables de entorno y pruebas |
| [`api/openapi.json`](api/openapi.json) | Contrato de la API |
