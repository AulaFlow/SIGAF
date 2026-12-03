# db

Scripts SQL (esquema, fragmentación, replicación, triggers), MongoDB y `docker-compose`.

## Orden de carga

`01_tablas` → `02_indices` → `03_funciones_triggers` → `05_seguridad` → `06_credenciales` → `07_margen_entrega` → `08_permisos_admin` → `09_bitacora_acceso` → `10_examenes` → `11_asistencia_sin_fecha_futura` → `12_mensajeria`.
`08_permisos_admin.sql` da a la API el permiso de `fn_datos_alumno` (D12); `10_examenes.sql` agrega los exámenes de archivo y de varias correctas (#7); `11_asistencia_sin_fecha_futura.sql` impide pasar lista con fecha futura (hora de México); `12_mensajeria.sql` guarda la pareja alumno–profesor de los directos y deja una sola conversación por grupo y por pareja (#7).
`pruebas.sql` (P1–P15) y luego `pruebas_seguridad.sql` (S1–S11) se corren sobre una base recién cargada.

## Cuentas para probar el inicio de sesión (`pruebas.sql`, #11)

**Solo para bases de desarrollo y pruebas. Nunca cargues `pruebas.sql` en producción.**

Las 6 cuentas de `pruebas.sql` comparten esta contraseña de desarrollo:

```
sigaf-dev-NO-PRODUCCION
```

| Correo | Rol |
|---|---|
| `admin@sigaf.test` | administrador |
| `profe1@sigaf.test` | profesor |
| `alumno1@sigaf.test` … `alumno4@sigaf.test` | alumno |

```bash
curl -s -X POST http://localhost:8000/auth/login -H "Content-Type: application/json" \
     -d '{"correo": "alumno1@sigaf.test", "contrasena": "sigaf-dev-NO-PRODUCCION"}'
```

- En la base van solo los hashes bcrypt (costo 12, una sal distinta por cuenta), no la contraseña.
- **No entran a propósito:** las cuentas del generador (`datos/generador`, hash `sintetico$...`), las que
  crea la limpieza (contraseña aleatoria que nadie conoce) y `profe2@sigaf.test` de `pruebas_seguridad.sql`.
  El login las rechaza con el mismo 401 y anota `hash_invalido` o `contrasena` en `bitacora_acceso`.
- Para crear el hash de otra cuenta de prueba (desde `api/`, con el `.venv` activo):
  `python -c "import bcrypt; print(bcrypt.hashpw(b'otra-de-prueba', bcrypt.gensalt(12)).decode())"`

## Regla: margen de entrega tardía (`07_margen_entrega.sql`)

Decisión de negocio de Ricardo, 23 nov 2026. Cada tarea tiene `margen_tardia` (48 h por defecto, 0 = sin tardías):

| Momento de la entrega | Resultado |
|---|---|
| `entregada_en <= fecha_limite` | `a_tiempo` |
| hasta `fecha_limite + margen_tardia` | `tardia` |
| después | rechazada con SQLSTATE `SG001` (la API responde 409) |

- Lo aplica el trigger `trg_estado_entrega` en INSERT y en UPDATE de `entregada_en`; las filas existentes no se revisan.
- `v_pendientes_alumno` trae `cierre_entrega`: una tarea sigue pendiente hasta límite + margen (consulta C2).
- `07` es re-ejecutable y no edita 01 ni 03.

## Nodo remoto en Fedora por la VPN (#27, D18)

`pg-a3` y `pg-b3` son réplicas de A y B en la laptop Fedora, unidas por Tailscale.
Todo lo de la VPN vive en `docker-compose.vpn.yml`, que se pone encima de
`docker-compose.yml` **solo en la Mac y en la Fedora**; los demás siguen usando
`docker compose up -d` sin VPN ni variables extra.
Nunca se promueven (`nofailover`) ni son síncronas (`nosync`). HAProxy de la Mac
las usa solo en los puertos de réplica (5433 y 5435).

| Dónde | Qué publica (solo en la IP de la VPN) |
|---|---|
| Mac | etcd `2379` (TLS mutuo); pg-a1 `6432`, pg-a2 `6433`, pg-b1 `6434`, pg-b2 `6435`; HAProxy `5432-5435` (D19) |
| Fedora | pg-a3 `5432` + REST `8008`; pg-b3 `5433` + REST `8009` |

1. En los dos `db/.env`: `SIGAF_IP_MAC` y `SIGAF_IP_FEDORA` (IPs de Tailscale) y
   `COMPOSE_FILE=docker-compose.yml:docker-compose.vpn.yml`, para que todos los
   `docker compose` (también `prueba_caida.sh`) usen los dos archivos.
   **Sin esa línea, un `docker compose up -d` en la Mac recrea los nodos solo con
   la base**: dejan de anunciarse por la VPN, etcd deja de publicarse y la réplica
   de Fedora se desconecta. Revisa con
   `docker compose config --no-interpolate --services`: deben salir `pg-a3` y `pg-b3`.
2. En la Mac, `docker compose up -d --build`: como falta `pg-b3.crt`, el servicio
   `certificados` regenera los certificados con la IP de la VPN en el SAN (la CA
   se conserva) y crea los de etcd, pg-a3 y pg-b3.
3. Copiar a Fedora **solo** `ca.crt`, `pg-a3.*` y `pg-b3.*` del volumen `sigaf_certs`
   (por la VPN o USB), meterlos en el volumen `sigaf_certs` de Fedora y borrar la copia.
   `ca.key` nunca sale de la Mac.
4. En Fedora: `docker compose --profile remoto up -d --build pg-a3 pg-b3`.
5. `docker compose exec pg-a1 patronictl list`: 3 miembros por fragmento, el remoto
   con `nofailover` y como réplica.

En la Mac, PostgreSQL ve todo con origen `192.168.77.1` (Docker Desktop), así que
la regla `/32` de `pg_hba` no filtra ahí; ver el hallazgo en D18.

Si cambia una IP de la VPN: actualizar los `.env`, borrar `pg-b3.crt` del volumen
de la Mac y repetir desde el paso 2.

### Uso diario de `docker-compose.vpn.yml`

`docker-compose.vpn.yml` no es un compose completo: es una capa que Docker
**combina** con `docker-compose.yml` (lo que repite, lo reemplaza o lo suma).
Agrega las IPs de la VPN, los puertos publicados solo en Tailscale, `pg-a3`/`pg-b3`
y `haproxy.vpn.cfg`. Por eso nunca se usa solo.

**Configurar una vez** (Mac y Fedora): en `db/.env` quitar el `#` de las tres
líneas del final de `.env.example` (`SIGAF_IP_MAC`, `SIGAF_IP_FEDORA`,
`COMPOSE_FILE`) y poner las IPs de `tailscale ip -4`.

| Para… | En la Mac | En la Fedora |
|---|---|---|
| Levantar | `tailscale status` (VPN arriba) y `docker compose up -d --build` | `tailscale status` y `docker compose --profile remoto up -d --build pg-a3 pg-b3` |
| Revisar que sí usa la VPN | `docker compose config --no-interpolate --services` muestra `pg-a3` y `pg-b3` (sin `--no-interpolate` no salen, porque son del perfil `remoto`) | igual |
| Ver el clúster | `docker compose exec pg-a1 patronictl list` (3 miembros por fragmento) | `docker compose logs -f pg-a3` |
| Prueba de caída | `bash patroni/prueba_caida.sh` (toma `COMPOSE_FILE` del `.env`) | — |
| Apagar | `docker compose down` (**nunca** `-v`: borra la CA y los datos) | `docker compose --profile remoto down` |

Sin `COMPOSE_FILE` en el `.env`, hay que escribir los dos archivos cada vez:
`docker compose -f docker-compose.yml -f docker-compose.vpn.yml up -d`.

**Problemas comunes**

- `falta en .env (IP de la Mac en la VPN)`: el `.env` tiene `COMPOSE_FILE` pero no las IPs.
- `cannot assign requested address` al levantar: Tailscale está apagado o cambió la IP;
  `tailscale up` y revisar `tailscale ip -4` contra el `.env`.
- `pg-a3`/`pg-b3` no aparecen en `patronictl list`: en la Mac falta `COMPOSE_FILE` (los
  nodos se recrearon sin la capa de la VPN) o la ACL de Tailscale no deja pasar 2379/6432-6435.
- **Volver a la base sin VPN** (por ejemplo, si Tailscale falla en la demo): comentar
  `COMPOSE_FILE` en `db/.env` y `docker compose up -d`. Los nodos de la Mac se recrean sin
  anunciarse por la VPN; Fedora queda fuera hasta volver a activarla.

## Usuario `sigaf_rewind` de Patroni (#64)

Después de un failover, Patroni revisa desde cada réplica al líder nuevo para saber si
el nodo viejo quedó en otra línea de tiempo (`remove_data_directory_on_diverged_timelines`).
Antes lo hacía como superusuario `postgres` por red y `pg_hba` lo rechazaba: el nodo viejo
se quedaba atorado (`Replica running` sin `streaming`) hasta un `patronictl reinit` a mano
y, con CP estricto, el fragmento no aceptaba escrituras mientras tanto.

Ahora usa `sigaf_rewind`: solo `LOGIN`, solo lectura, solo la base `postgres`, solo desde la
red de Docker y con TLS. No tiene permisos de `pg_rewind` porque no lo usamos
(`use_pg_rewind: false`). En una base nueva lo crea `post_bootstrap.sh`. En un cluster que
ya existe, una sola vez:

```bash
cd db
# 1. Agrega a db/.env una contraseña nueva (sin comillas ni espacios):
#    SIGAF_PASS_REWIND=...
# 2. Crea el usuario en el primario de A y de B (la contraseña no queda en el log)
bash rewind/crear_usuario.sh
# 3. Recrea los nodos uno por uno, réplica primero, para que Patroni lo use.
#    Revisa `patronictl list` entre cada uno: Leader + Sync Standby en streaming.
docker compose up -d --no-deps pg-a2      # o el que sea réplica de A
docker compose up -d --no-deps pg-a1
docker compose up -d --no-deps pg-b2      # o el que sea réplica de B
docker compose up -d --no-deps pg-b1
```

Al recrear el primario hay un failover corto y la réplica pasa a ser líder; el nodo
recreado vuelve solo como réplica. Para comprobarlo: en el log de las réplicas ya no
sale `pg_hba.conf rejects connection ... user "postgres"`.

## Commit en dos fases para las tablas replicadas (#62)

`usuario` está completa en A y en B. Cuando el administrador da de alta, edita o da de
baja a un alumno o profesor (`/admin/alumnos`, `/admin/profesores`), la API escribe en
los dos fragmentos con **commit en dos fases** (`api/app/datos/enrutador.py`):

1. `PREPARE TRANSACTION` en A y luego en B: cada uno promete que puede confirmar.
2. Si los dos prometieron, `COMMIT PREPARED` en A y luego en B. Si no, `ROLLBACK` en B y luego en A.

Si la API se cae entre los dos pasos, al arrancar revisa `pg_prepared_xacts` (las que
empiezan con `sigaf2pc-` y tienen más de 1 minuto): si A ya no la tiene, A confirmó y se
confirma en B; si A la tiene, nadie confirmó y se revierte en las dos.

PostgreSQL necesita `max_prepared_transactions > 0` (ya va en `patroni/entrypoint.sh` para
clusters nuevos). En un cluster que ya existe, una sola vez:

```bash
cd db
for c in sigaf-a:pg-a1 sigaf-b:pg-b1; do
  docker compose exec ${c#*:} patronictl -c /etc/patroni.yml edit-config ${c%%:*} \
    -p max_prepared_transactions=10 --force
  docker compose exec ${c#*:} patronictl -c /etc/patroni.yml restart ${c%%:*} --force
done
```

Sin eso, el alta responde 500 con `prepared transactions are disabled` en el log de la API.

Las réplicas necesitan un valor **igual o mayor** que el del primario. Si una réplica
remota (pg-a3/pg-b3 en la Fedora) no está conectada por Tailscale cuando se reinicia el
cluster, se queda con el valor viejo y deja de aplicar cambios hasta que se reinicie
también (`patronictl restart <cluster> <nodo> --force` cuando vuelva la VPN).
