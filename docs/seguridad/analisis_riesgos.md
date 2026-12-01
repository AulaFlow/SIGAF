# Análisis de riesgos (CIA) — SIGAF

Lineamientos IV-d.1: activos, puntos de vulnerabilidad, tipos de amenaza y esquemas
de defensa, con la tríada confidencialidad-integridad-disponibilidad (C-I-A) y la IA
como factor de riesgo. Responsable: **Salvador**.

> **Estado: borrador.** Los lineamientos (5.2) no permiten delegar a la IA el análisis
> de riesgos sin análisis propio. La IA solo levantó los **hechos técnicos** de los
> riesgos R-DOCKER, R-SSH y R-TAILSCALE (lo que hay en el repo y cómo se podría
> explotar). Todo lo marcado con ✍️ lo decide y redacta Salvador: la valoración
> (probabilidad, impacto, prioridad), el riesgo residual aceptado y las conclusiones.
> Quitar este aviso cuando esté revisado.

## 1. Activos

| Activo | Dónde vive | C | I | A |
|---|---|---|---|---|
| Datos personales de alumnos (cifrados, D3/D12) | PostgreSQL A y B | ✍️ | ✍️ | ✍️ |
| Calificaciones y su bitácora | PostgreSQL A y B | ✍️ | ✍️ | ✍️ |
| Configuración del clúster (primario, modo síncrono) | etcd + REST de Patroni | ✍️ | ✍️ | ✍️ |
| Secretos: `db/.env` (contraseñas, `SIGAF_LLAVE_DATOS`, `SIGAF_JWT_LLAVE`) | Mac y Fedora, fuera del repo | ✍️ | ✍️ | ✍️ |
| `ca.key` de la CA de SIGAF | volumen `sigaf_certs` de la Mac | ✍️ | ✍️ | ✍️ |
| Llave privada de firma de respaldos (D16) | `sigaf-secretos/`, fuera del repo | ✍️ | ✍️ | ✍️ |
| Respaldos firmados | volumen `respaldos` | ✍️ | ✍️ | ✍️ |
| ✍️ (agregar los que falten: tokens JWT, MongoDB analítica, app Flutter…) | | | | |

✍️ Escala sugerida para llenar: Alta / Media / Baja (qué tanto importa ese aspecto del activo).

## 2. Riesgos

Formato de cada riesgo: activo afectado, vulnerabilidad, amenaza, qué se pierde (C-I-A),
controles que ya hay, controles propuestos, y la valoración ✍️.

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
  - Docker *rootless* o `userns-remap` en Fedora (✍️ evaluar si da tiempo; puede romper permisos de volúmenes).
  - Bloqueo de pantalla y sesión con contraseña en la Mac y la Fedora (va con el hardening de Alexis).
  - No usar `down -v` en la Mac de la demo (ya está anotado en la guía de HTTPS).
- **Valoración ✍️:** probabilidad ___ · impacto ___ · prioridad ___ · riesgo residual aceptado: ___

### R-SSH. `sshd` de Fedora alcanzable por la VPN

- **Activo:** el nodo remoto (Fedora) y, a través de él, `pg-a3`/`pg-b3` y la copia de `db/.env`.
- **Vulnerabilidad:** la ACL de Tailscale (D18) deja pasar de la Mac al puerto **22** de Fedora.
  La configuración de fábrica de Fedora acepta contraseña (`PasswordAuthentication yes`) y deja
  entrar a root con llave (`PermitRootLogin prohibit-password`). ✍️ Confirmar en la Fedora con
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
- **Valoración ✍️:** probabilidad ___ · impacto ___ · prioridad ___ · riesgo residual aceptado: ___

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
  5. Las llaves de los equipos caducan (180 días por defecto): ✍️ revisar en la consola que
     `sigaf-mac` y `sigaf-fedora` no caduquen antes de las defensas (7–11 dic).
- **Amenaza:** cuenta del administrador de la tailnet comprometida, un cambio por error en la
  ACL, o caída del servicio el día de la demo.
- **C-I-A:** C e I si la ACL se abre (cualquier equipo de la tailnet llega a etcd, replicación y
  REST); A si Tailscale no conecta.
- **Controles que ya hay:** etcd con TLS mutuo (sin certificado de la CA no entra); replicación
  con TLS `verify-full` + SCRAM; la ACL trae `tests` que Tailscale revisa al guardar; evidencia de
  nmap antes y después (fuera del repo); WireGuard cifra todo el túnel.
- **Riesgo residual que no cubre D18 ✍️ (evaluar):** el REST de los nodos **de la Mac** (`pg-a1` …
  `pg-b2`) tampoco tiene contraseña y no pasa por la ACL: cualquier contenedor de la red Docker
  (`api`, `mongo`, `respaldos`) llega a `http://pg-a1:8008`. Si alguien toma el contenedor de la API,
  podría hacer `PATCH /config` (por ejemplo, apagar `synchronous_mode_strict`) o `/switchover`.
  Alternativas que D18 ya menciona: `restapi.authentication` (solo pide contraseña en las rutas de
  escritura; HAProxy y `patronictl -c /etc/patroni.yml` siguen igual) o el REST con TLS.
- **Controles propuestos:** zona `sigaf-vpn` de firewalld en Fedora (ya está, D19); 2FA en las cuentas de Tailscale; captura de la ACL y de `tailscale status` en el
  reporte con fecha, y repetir nmap si se toca la política; video de respaldo de la VPN (D17 ya lo prevé).
- **Valoración ✍️:** probabilidad ___ · impacto ___ · prioridad ___ · riesgo residual aceptado: ___

### Otros riesgos ✍️

Pendientes de escribir por Salvador (no los redactó la IA): alteración de calificaciones,
fuga de datos personales (D10), robo del token JWT, fuerza bruta en el login, inyección
SQL/NoSQL, pérdida de un nodo (prueba de caída), respaldos robados o alterados, y **la IA
como factor de riesgo** (U. I): código generado sin revisar, secretos o datos pegados en un
chat, dependencias sugeridas que no existen.

## 3. Matriz resumen ✍️

| Riesgo | C | I | A | Probabilidad | Impacto | Prioridad | Control principal |
|---|---|---|---|---|---|---|---|
| R-DOCKER | ✓ | ✓ | ✓ | ✍️ | ✍️ | ✍️ | ✍️ |
| R-SSH | ✓ | ✓ | ✓ | ✍️ | ✍️ | ✍️ | ✍️ |
| R-TAILSCALE | ✓ | ✓ | ✓ | ✍️ | ✍️ | ✍️ | ✍️ |

## 4. Conclusiones ✍️

Las escribe Salvador, sin IA (lineamientos 5.2).
