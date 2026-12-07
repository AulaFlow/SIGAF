# SIGAF

**Sistema Integral de Gestión Académica Funcional.** Proyecto integrador del Equipo 04 – U44
(UAA, 7º semestre). Alumnos, profesores y administradores manejan grupos, inscripciones,
asistencia, tareas, exámenes, calificaciones, avisos y mensajes desde una app Flutter
(Android, web y escritorio) que habla con una API en FastAPI sobre una base PostgreSQL
distribuida. Todos los datos son **sintéticos** (~150 mil registros generados).

## Equipo y responsabilidades

Cada integrante defiende como suyo lo que aparece en su fila. El reparto sale de los autores de
los commits de cada pull request (`git log`); los números entre paréntesis son los PRs.

| Integrante | Materias | Qué hizo |
|---|---|---|
| **Figueroa Flores Ángel Ricardo** | Ingeniería de Datos I, Python, Seguridad y Móviles | **Base de datos:** esquema relacional, índices, funciones, triggers y procedimiento (#2); generador de ~150 mil registros (#12, #16); roles con mínimo privilegio, cifrado AES-256, seudonimización HMAC y TLS entre nodos (#13); nodo remoto por la VPN (#51) y prueba de partición de la VPN (#55); D18 y D19, puertos y `pg_hba` (#52, #73); **D20, un fragmento completo por máquina**, con copias cruzadas y commit en dos fases (#78, #80). **Python:** limpieza con pandas (#14); ETL a MongoDB con POO y las gráficas del análisis (#15); API REST: pool DB-API con TLS y errores (#24, #31, #39), permisos (#38), rutas de profesor (#40), asistencias (#45), materias del alumno (#46), exámenes (#49, #57), mensajería (#61), contrato OpenAPI (#65), horario del administrador (#75), avisos (#111), usuario desactivado (#102) y nombres de catálogos (#104). **Seguridad:** firma Ed25519 de los respaldos (#42, #67, #68); hallazgos de nmap y tablero de HAProxy (#44); VPN con Tailscale (#50); bitácoras de conexiones de la red (#94); despliegue con Tailscale Funnel (#95, #96, #107); TLS obligatorio del superusuario de Patroni (#109); análisis de tráfico con tcpdump (#110). **Móviles:** pantallas de exámenes (#58), entrega de cualquier archivo y tareas entregadas (#59), mensajería (#60), HTTPS en el 8443 (#66), fechas de exámenes y tareas (#101) y la compilación web desplegada |
| **Acosta Villalpando Álvaro Alexis** | Ingeniería de Datos I, Python, Seguridad y Móviles | **Base de datos:** Docker de la base distribuida (#18); Patroni + etcd + HAProxy con failover y prueba de caída (#20); enrutador por centro (#19); reparto de los datos en A y B (#21); MongoDB en Docker con el ETL de los dos fragmentos (#22); monitoreo de nodos, conexiones y tamaño, con respaldos programados (#32); prueba de partición de red dentro de una máquina (#54); usuario `sigaf_rewind` para `pg_rewind` (#79). **Python:** estructura inicial y CI (#1, #37); API en Docker (#34); rutas HTTP y sus pruebas (#24, #25); CRUD del administrador (#63); subida de foto o PDF en las entregas y descarga para el profesor (#87); registro de decisiones (#35). **Seguridad:** hardening del nodo B (#99, #105) e IDS con fail2ban (#100). **Móviles:** pantallas de profesor (#70) y de administrador (#72), aviso de dato de la copia (#83), guion de la demo (#82) |
| **Olivares Mauricio Salvador** | Seguridad y Python | **Seguridad:** inicio de sesión con JWT y bcrypt, `usuario_actual()` y bitácora de accesos (#33); HTTPS de la API en el 8443 con la CA de SIGAF (D14, #48); análisis de riesgos CIA con la IA como factor y riesgos de Docker, SSH, Tailscale y Funnel (#53, #108); escaneo con OWASP ZAP y nmap, encabezados de seguridad en HAProxy, y marco legal (LFPDPPP) (#88); hallazgo del tráfico sin TLS en las capturas (#109). **Python y datos:** validación con pandera, DuckDB y tablero en Streamlit (#47); alerta temprana de alumnos en riesgo con semáforo (#81); reglas académicas: calificación final, periodo vigente, promedio de parciales y choques de horario (#86, #106); arreglo de la CI (#85) |
| **Saldívar Morales Kevin Matthew** | Móviles | **App Flutter:** proyecto para Android, web y Windows; cliente HTTP con sesión JWT; persistencia local con SQLite; login, panel del alumno, boleta, tareas pendientes, cámara y galería para evidencias; pruebas de widgets (#36). Integración final: Mi aula con materias, horarios y asistencias; manejo de errores 422; entregas tardías; módulo de administrador (#77). Subida y descarga real de archivos, situación académica con MongoDB y evidencias en las tres plataformas (#89) |

El detalle de cada cambio está en los PRs, en `git log` y en la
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
