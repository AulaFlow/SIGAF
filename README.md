# SIGAF

**Sistema Integral de Gestión Académica Funcional.** Proyecto integrador del Equipo 04 – U44
(UAA, 7º semestre). Alumnos, profesores y administradores manejan grupos, inscripciones,
asistencia, tareas, exámenes, calificaciones, avisos y mensajes desde una app Flutter
(Android, web y escritorio) que habla con una API en FastAPI sobre una base PostgreSQL
distribuida. Todos los datos son **sintéticos** (~150 mil registros generados).

## Equipo y responsabilidades

| Integrante | Materias | De qué se encargó |
|---|---|---|
| Alex (Álvaro Alexis Acosta) | Ingeniería de Datos I y Python | Docker de la base distribuida, Patroni y failover, `pg_rewind`, enrutador de la API, rutas HTTP, CRUD del administrador, API en Docker, subida de archivos, MongoDB y gráficas, monitoreo y respaldos, prueba de partición de red, registro de decisiones, pantallas de profesor y administrador, guion de la demo, hardening de los servidores Linux y detección de intrusos (IDS) |
| Ricardo Figueroa | Ingeniería de Datos I y Python | Esquema SQL, triggers y funciones, generador de datos, reparto A/B, roles y TLS entre nodos, limpieza con pandas, exámenes y mensajería, D20 (un fragmento por máquina), commit en dos fases |
| Kevin Saldivar | Programación de Dispositivos Móviles | App Flutter (login, panel, boleta, cámara, SQLite local), pruebas de widgets, releases APK / escritorio / web |
| Salvador Olivares | Seguridad en Sistemas de Cómputo I | Login con JWT y bcrypt, bitácora de accesos, análisis de riesgos, escaneos nmap/ZAP |

El detalle de quién hizo cada cambio está en los PRs, en `git log` y en la
[bitácora de IA](docs/bitacora_ia.md).

## Arquitectura

```
 App Flutter (Android / web / Windows)
        │ HTTPS :8443
        ▼
 API FastAPI ── enrutador ──┬── Fragmento A: CCB, CCA, CCSH   (pg-a1 primario + pg-a2 réplica síncrona)
 (corre en las 2 máquinas)  └── Fragmento B: CCEA, CCS, CCDC  (pg-b1 primario + pg-b2 réplica síncrona)
        │
        └── ETL de solo lectura ──► MongoDB ──► gráficas (Matplotlib)
```

- **Fragmentación horizontal** por centro: cada centro vive en un fragmento y la tabla
  `directorio_fragmento` le dice a la API dónde buscar.
- **Patroni + etcd + HAProxy** en cada fragmento: si cae el primario, la réplica toma su
  lugar sola y el nodo viejo regresa como réplica (`pg_rewind`).
- **Un fragmento completo por máquina (D20):** la Mac tiene A y una copia de solo lectura de B
  (`pg-b-copia`); la Fedora tiene B y una copia de A (`pg-a-copia`). Se conectan por VPN.
  Si un fragmento no responde, los GET se leen de la copia (la app muestra el aviso
  "dato de la copia") y las escrituras responden 503. Nunca se escribe en una copia.
- **Commit en dos fases** para lo que se escribe en A y B a la vez, con la decisión guardada en A.
- **Seguridad:** TLS entre todos los nodos y desde la API, cuentas de mínimo privilegio,
  matrículas seudonimizadas (HMAC), nombres cifrados, contraseñas con bcrypt, JWT,
  API expuesta solo por HTTPS.

Las decisiones y su justificación están en [docs/decisiones.md](docs/decisiones.md) (D1–D20).

## Cómo levantarlo (una sola PC)

Necesitas Docker con Compose, Python 3.12 y Flutter.

```bash
cd db
cp .env.example .env        # pon contraseñas y llaves propias (nunca se suben)
docker compose up -d --build
docker compose exec pg-a1 patronictl list      # fragmento A: Leader + Sync Standby
docker compose exec pg-b1 patronictl list      # fragmento B: igual
curl http://localhost:8000/health              # {"status":"ok"}
```

- Documentación interactiva de la API: <http://localhost:8000/docs>.
- Desde otra PC, el emulador o un celular se entra solo por HTTPS en el 8443: [docs/https_api.md](docs/https_api.md).
- Cargar los datos sintéticos: [datos/reparto](datos/reparto/README.md).
- Las dos máquinas de D20 (Mac y Fedora) usan las capas `docker-compose.mac.yml` y
  `docker-compose.fedora.yml`: [db/README.md](db/README.md).
- La app: [app/README.md](app/README.md).

Cuentas de prueba (solo en bases de desarrollo): ver
[db/README.md](db/README.md#cuentas-para-probar-el-inicio-de-sesión-pruebassql-11).

## Estructura

| Carpeta | Qué hay |
|---|---|
| `api/` | API FastAPI, enrutador de fragmentos y pruebas (100 % de cobertura en CI) |
| `app/` | App Flutter |
| `db/` | Scripts SQL, Docker Compose, Patroni, monitoreo y respaldos |
| `datos/` | Generador, reparto A/B, limpieza con pandas y análisis con MongoDB |
| `infra/` | Certificados de PostgreSQL y de la API |
| `docs/` | Decisiones, bitácora de IA, HTTPS, monitoreo, prueba de caída, seguridad, guion de la demo |

## Demo

Paso a paso de la demostración (administrador, profesor, alumno y caída de un fragmento):
[docs/guion_demo.md](docs/guion_demo.md).

## Uso de IA

El equipo usó asistentes de IA con carta de uso firmada. Cada commit asistido termina con
`IA: asistido` y queda registrado en [docs/bitacora_ia.md](docs/bitacora_ia.md).
