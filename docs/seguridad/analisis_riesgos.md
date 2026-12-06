# Análisis de riesgos (CIA) — SIGAF

Lineamientos IV-d.1: activos, puntos de vulnerabilidad, tipos de amenaza y esquemas
de defensa, con la tríada confidencialidad-integridad-disponibilidad (C-I-A) y la IA
como factor de riesgo. Responsable: **Salvador**.

> La IA levantó los hechos técnicos y propuso valores; Salvador los revisó y aceptó (ver bitácora).

## 1. Activos

| Activo | Dónde vive | C | I | A | Razón |
|---|---|---|---|---|---|
| Datos personales de alumnos (cifrados, D3/D12) | PostgreSQL A y B | Alta | Media | Baja | Son datos personales de menores (LFPDPPP); un error se corrige, y sin ellos la operación sigue. |
| Calificaciones y su bitácora | PostgreSQL A y B | Media | Alta | Media | Su valor es que no se alteren; la disponibilidad solo importa en periodo de captura. |
| Configuración del clúster (primario, modo síncrono) | etcd + REST de Patroni | Baja | Alta | Alta | No tiene datos, pero un `PATCH /config` o un switchover pierde escrituras, y sin etcd no hay primario. |
| Secretos: `db/.env` (contraseñas, `SIGAF_LLAVE_DATOS`, `SIGAF_JWT_LLAVE`) | Mac y Fedora, fuera del repo | Alta | Media | Alta | Abren todo; si se pierde `SIGAF_LLAVE_DATOS`, los nombres cifrados no se recuperan. |
| `ca.key` de la CA de SIGAF | volumen `sigaf_certs` de la Mac | Alta | Media | Media | Con ella se firman certificados falsos; perderla obliga a reemitir certificados, pero no se pierden datos. |
| Llave privada de firma de respaldos (D16) | `sigaf-secretos/`, fuera del repo | Alta | Media | Media | Permitiría firmar un respaldo falso; perderla solo impide firmar respaldos nuevos. |
| Respaldos firmados | volumen `respaldos` | Media | Alta | Alta | Traen los nombres cifrados; son la única forma de recuperar los datos tras un desastre, y la firma detecta alteraciones. |
| Tokens JWT | app y peticiones a la API | Alta | Alta | Baja | Quien tiene uno actúa como la persona hasta su `exp`; si se pierde, basta con volver a iniciar sesión. |
| MongoDB analítica | contenedor `mongo` | Baja | Baja | Baja | Es una copia sin nombres que el ETL regenera, y no la usa la operación. |
| App Flutter | dispositivos de alumnos y profesores | Media | Media | Media | Guarda el token en el dispositivo; si falla, la API sigue funcionando. |

Escala: Alta / Media / Baja (qué tanto importa ese aspecto del activo).

**Valoración de activos.** Lo más valioso son las calificaciones y el historial académico
(integridad alta), los datos personales de alumnos (confidencialidad alta, porque son datos
personales) y las cuentas y tokens JWT. La disponibilidad importa en periodo de captura.

## 2. Riesgos

Formato de cada riesgo: activo afectado, vulnerabilidad, amenaza, qué se pierde (C-I-A),
controles que ya hay, controles propuestos, y la valoración.

### R-DOCKER. Usuarios con acceso a Docker = root en el equipo

- **Activo:** todos los de la tabla 1 que viven en la Mac o en Fedora (secretos, `ca.key`, datos).
- **Vulnerabilidad:** en Fedora, estar en el grupo `docker` (o poder usar `sudo docker`) da
  control total del equipo: `docker run -v /:/host ...` monta todo el disco del anfitrión
  como root. En la Mac, Docker Desktop deja el socket al usuario que lo instaló. Con eso se
  puede: leer el volumen `sigaf_certs` (incluida `ca.key`), ver las contraseñas con
  `docker inspect` o `docker compose config` (las variables de `db/.env` quedan en el
  contenedor), entrar a cualquier nodo con `docker compose exec` y usar `patronictl`.
- **Amenaza:** una cuenta del equipo comprometida (contraseña débil, sesión abierta, malware
  que corre como ese usuario) o un integrante que se equivoca (`docker compose down -v`
  borra los volúmenes, incluida la CA y los datos).
- **C-I-A:** C (secretos y `ca.key`), I (firmar certificados falsos con la CA, cambiar datos), A (`down -v`).
- **Controles que ya hay:** `ca.key` nunca sale de la Mac (D18); la API solo monta `ca-publica`
  (#28) y corre con usuario no root; la llave de firma de respaldos es un secreto de compose
  fuera del repo (D16); respaldos firmados para restaurar.
- **Controles propuestos:**
  - En Fedora, solo el usuario que administra la base en el grupo `docker` (revisar con `getent group docker`).
  - Docker *rootless* o `userns-remap` en Fedora (no antes de la defensa: puede romper los permisos de los volúmenes; con limitar el grupo `docker` basta por ahora).
  - Bloqueo de pantalla y sesión con contraseña en la Mac y la Fedora (va con el hardening de Alexis).
  - No usar `down -v` en la Mac de la demo (ya está anotado en la guía de HTTPS).
- **Valoración:** probabilidad Baja · impacto Alto · prioridad Media · riesgo residual aceptado:
  sí, si en Fedora solo el admin está en `docker`. Razón: son dos equipos personales con pocos
  usuarios, pero quien entra al grupo `docker` controla `ca.key` y puede borrar con `down -v`.

### R-SSH. `sshd` de Fedora alcanzable por la VPN

- **Activo:** el nodo remoto (Fedora) y, a través de él, `pg-a3`/`pg-b3` y la copia de `db/.env`.
- **Vulnerabilidad:** la ACL de Tailscale (D18) deja pasar de la Mac al puerto **22** de Fedora.
  La configuración de fábrica de Fedora acepta contraseña (`PasswordAuthentication yes`) y deja
  entrar a root con llave (`PermitRootLogin prohibit-password`). **Por verificar con Ricardo:** confirmar en la Fedora con
  `sudo sshd -T | grep -Ei 'passwordauth|permitroot|pubkeyauth'` antes de escribirlo como hecho.
  Aparte, la zona FedoraWorkstation abre 1025-65535 en la LAN (riesgo documentado en D19).
- **Amenaza:** fuerza bruta o contraseña robada desde la Mac, o desde cualquier equipo que la ACL
  deje pasar si se cambia.
- **C-I-A:** C, I y A del nodo remoto completo; si el usuario está en `docker`, se suma R-DOCKER.
- **Controles que ya hay:** ACL de Tailscale (solo la Mac llega al 22 por la VPN); el sshd de la
  Fedora solo responde por la VPN: zona `sigaf-vpn` de firewalld con solo ssh, y a
  FedoraWorkstation se le quitó ssh (D19).
- **Controles propuestos (los aplica Alexis, lista de Ricardo del 1 dic):** solo llaves
  (`PasswordAuthentication no`), sin root (`PermitRootLogin no`), `AllowUsers` con el usuario
  del equipo, detección de intentos con
  fail2ban o Suricata (IV-d.6). Evidencia: `ssh -o PubkeyAuthentication=no` rechazado.
- **Valoración:** probabilidad Baja · impacto Alto · prioridad Media · riesgo residual aceptado:
  sí, con solo llaves y sin root. Razón: la ACL deja llegar solo a la Mac, pero si alguien entra
  controla el nodo remoto completo; el control es barato.

### R-TAILSCALE. Depender de las ACLs de Tailscale (un tercero)

- **Activo:** etcd (2379), la replicación (6432-6435, 5432-5433), el REST de Patroni de Fedora
  (8008-8009) y SSH de Fedora (22).
- **Vulnerabilidad:**
  1. Hoy la ACL es **el único filtro por equipo** de esos puertos: en la Mac todo llega a
     PostgreSQL con origen `192.168.77.1` (hallazgo de D18), así que `pg_hba` no distingue a Fedora,
     y el REST de Patroni en Fedora no tiene contraseña. Eso último es **riesgo aceptado** por el
     equipo (D18): solo la Mac llega a él por la ACL; contra: desde la Mac, o quien la controle, se
     puede pedir `POST /restart` o `/reload` a las réplicas remotas.
  2. La política vive en la consola de Tailscale, **fuera del repo** (D18, por ser público, D15):
     un cambio ahí no deja rastro en git ni pasa por revisión de PR.
  3. Quien administre la tailnet puede cambiarla o agregar equipos; la cuenta de esa persona es un activo más.
  4. Si el servicio de coordinación de Tailscale falla, los túneles ya abiertos siguen, pero un
     equipo que se reinicie puede no volver a conectarse; si la VPN está apagada al arrancar,
     los contenedores que publican en su IP no levantan (contras de D18).
  5. Las llaves de los equipos caducan (180 días por defecto). **Por verificar con Ricardo:** revisar en la consola que
     `sigaf-mac` y `sigaf-fedora` no caduquen antes de las defensas (7–11 dic).
- **Amenaza:** cuenta del administrador de la tailnet comprometida, un cambio por error en la
  ACL, o caída del servicio el día de la demo.
- **C-I-A:** C e I si la ACL se abre (cualquier equipo de la tailnet llega a etcd, replicación y
  REST); A si Tailscale no conecta.
- **Controles que ya hay:** etcd con TLS mutuo (sin certificado de la CA no entra); replicación
  con TLS `verify-full` + SCRAM; la ACL trae `tests` que Tailscale revisa al guardar; evidencia de
  nmap antes y después (fuera del repo); WireGuard cifra todo el túnel.
- **Riesgo residual que no cubre D18 (aceptado y documentado):** el REST de los nodos **de la Mac** (`pg-a1` …
  `pg-b2`) tampoco tiene contraseña y no pasa por la ACL: cualquier contenedor de la red Docker
  (`api`, `mongo`, `respaldos`) llega a `http://pg-a1:8008`. Si alguien toma el contenedor de la API,
  podría hacer `PATCH /config` (por ejemplo, apagar `synchronous_mode_strict`) o `/switchover`.
  Alternativas que D18 ya menciona: `restapi.authentication` (solo pide contraseña en las rutas de
  escritura; HAProxy y `patronictl -c /etc/patroni.yml` siguen igual) o el REST con TLS.
  Se acepta: para usarlo primero hay que tomar el contenedor de la API, que corre sin root;
  `restapi.authentication` queda como mejora.
- **Controles propuestos:** zona `sigaf-vpn` de firewalld en Fedora (ya está, D19); 2FA en las cuentas de Tailscale; captura de la ACL y de `tailscale status` en el
  reporte con fecha, y repetir nmap si se toca la política; video de respaldo de la VPN (D17 ya lo prevé).
- **Valoración:** probabilidad Baja · impacto Alto · prioridad Media · riesgo residual aceptado:
  sí, con 2FA y video de respaldo. Razón: cambiar la ACL requiere la cuenta de administración;
  lo más probable es una falla de conexión el día de la demo.

### R-CALIF. Alteración de calificaciones

El riesgo es que alguien cambie una calificación sin dejar rastro. Lo mitigué así:

- Solo el profesor del grupo puede capturar o corregir. Si no es su grupo, responde 404 para
  no revelar que existe.
- Una final validada ya no se puede cambiar (409).
- Cada cambio queda en la bitácora con valor anterior, nuevo, quién y cuándo. Uso
  `session_user` porque `current_user` siempre decía "postgres".
- Las entregas y exámenes también tienen bitácora, y la API no puede leerla, solo el admin.

**Riesgo residual:** alguien con acceso directo a la base como `postgres`.

### R-IA. La IA como factor de riesgo

- **Riesgo:** que meta código inseguro o mal probado, o que se use sin entenderlo.
- **Mitigación:** todo pasa por pruebas (100 % de cobertura), ruff, bandit y pip-audit, y
  revisión en PR. Cada uso está en la bitácora de IA. Desde el 1 dic la IA no hace commits;
  los hacemos nosotros.
- **Ejemplo real:** la IA detectó el bug de `current_user`, pero también puede equivocarse,
  por eso se revisa.

### Otros riesgos

- **Fuerza bruta en el login:** cada intento, bueno o malo, queda en `bitacora_acceso` (#11) y
  la respuesta es el mismo 401 para correo inexistente, contraseña mala o cuenta inactiva.
  **No hay bloqueo de intentos** (no está implementado).
- **Inyección SQL:** todas las consultas van parametrizadas con psycopg (`%s`); lo único que
  se concatena en `repositorios/mensajes.py` son constantes del mismo archivo.
- **Inyección NoSQL:** la API sí lee MongoDB (`datos/mongo.py`, rutas de estadísticas), pero
  con filtros fijos y valores validados: `periodo` con patrón, `tipo` como `Literal`, `cuantas`
  entero con límites y `alumno_id` del token. Nunca llega un objeto como `{"$ne": ...}`.
- **Pérdida de un nodo:** Patroni con réplica síncrona (`synchronous_mode` y
  `synchronous_mode_strict`); se prueba con `db/patroni/prueba_caida.sh`.
- **Respaldos alterados:** firma Ed25519 (D16) en `db/respaldos/respaldar.sh`, revisada con
  `verificar_respaldo.sh` antes de restaurar.

## 3. Matriz resumen

| Riesgo | C | I | A | Probabilidad | Impacto | Prioridad | Control principal |
|---|---|---|---|---|---|---|---|
| R-DOCKER | ✓ | ✓ | ✓ | Baja | Alto | Media | Solo el admin en el grupo `docker` y nunca `down -v` |
| R-SSH | ✓ | ✓ | ✓ | Baja | Alto | Media | ACL de Tailscale y solo llaves |
| R-TAILSCALE | ✓ | ✓ | ✓ | Baja | Alto | Media | ACL con `tests`, TLS en etcd y en la replicación, y 2FA |
| R-CALIF. Alteración de calificaciones | – | ✓ | – | Media | Alto | Alta | Permisos, bloqueo de la final validada y bitácora; queda bajo |
| Robo de token | ✓ | ✓ | – | Media | Alto | Alta | HTTPS con expiración |
| Fuga de datos personales | ✓ | – | – | Baja | Alto | Media | Cifrado y seudónimos |
| Dependencia rota | – | – | ✓ | Media | Medio | Media | Fijar la versión (pasó hoy con opentelemetry) |

## 4. Conclusiones

El riesgo más fuerte, alterar calificaciones, quedó controlado con permisos, bloqueo y
bitácora. Queda pendiente proteger el acceso directo a la base y el tablero sin login.
