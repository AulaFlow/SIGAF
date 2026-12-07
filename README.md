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
| Salvador Olivares | Seguridad en Sistemas de Cómputo I | Login con JWT y bcrypt, bitácora de accesos, análisis de riesgos, escaneos nmap/ZAP, encabezados de seguridad en HAProxy, marco legal (LFPDPPP) |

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

- Documentación interactiva de la API: <http://localhost:8000/docs> (solo en la misma PC: por HTTPS y por Funnel `/docs`, `/redoc` y `/openapi.json` responden 404; el contrato está en [api/openapi.json](api/openapi.json)).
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
| [`docs/seguridad/analisis_trafico.md`](docs/seguridad/analisis_trafico.md) | Análisis de tráfico con tcpdump y Wireshark (antes y después del #109) |
| [`docs/seguridad/hardening/hardening.md`](docs/seguridad/hardening/hardening.md) | Hardening del nodo B (Fedora) |
| [`docs/seguridad/hardening/ids_fail2ban.md`](docs/seguridad/hardening/ids_fail2ban.md) | IDS del nodo B con fail2ban |
| [`docs/guion_demo.md`](docs/guion_demo.md) | Guion de la demostración |
| [`docs/bitacora_ia.md`](docs/bitacora_ia.md) | Bitácora de uso de IA |
| [`db/README.md`](db/README.md) | Orden de carga del SQL, cuentas de prueba, operación por VPN, 2PC |
| [`api/README.md`](api/README.md) | Estructura de la API, variables de entorno y pruebas |
| [`api/openapi.json`](api/openapi.json) | Contrato de la API |

## Uso de IA

El equipo usó asistentes de IA con carta de uso firmada. Cada commit asistido termina con
`IA: asistido` y queda registrado en [docs/bitacora_ia.md](docs/bitacora_ia.md).
