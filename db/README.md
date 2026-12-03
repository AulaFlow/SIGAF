# db

Scripts SQL (esquema, fragmentación, replicación, triggers), MongoDB y `docker-compose`.

## Orden de carga

`01_tablas` → `02_indices` → `03_funciones_triggers` → `05_seguridad` → `06_credenciales` → `07_margen_entrega` → `08_permisos_admin` → `09_bitacora_acceso` → `10_examenes` → `11_asistencia_sin_fecha_futura` → `12_mensajeria` → `13_estado_copia`.
`08_permisos_admin.sql` da a la API el permiso de `fn_datos_alumno` (D12); `10_examenes.sql` agrega los exámenes de archivo y de varias correctas (#7); `11_asistencia_sin_fecha_futura.sql` impide pasar lista con fecha futura (hora de México); `12_mensajeria.sql` guarda la pareja alumno–profesor de los directos y deja una sola conversación por grupo y por pareja (#7). `13_estado_copia.sql` le dice a la API qué tan al día está la copia de un fragmento (D20).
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

## Un fragmento completo por máquina (#27, D20)

Cada máquina tiene **un fragmento completo** (primario + réplica síncrona, su propio
etcd) y una **copia de solo lectura** del otro fragmento (standby cluster de Patroni):

| Máquina | Fragmento (CP) | Copia del otro (asíncrona) | `COMPOSE_FILE` en `db/.env` |
|---|---|---|---|
| Mac | A: `pg-a1` + `pg-a2` | `pg-b-copia` (de B) | `docker-compose.yml:docker-compose.mac.yml` |
| Fedora | B: `pg-b1` + `pg-b2` | `pg-a-copia` (de A) | `docker-compose.yml:docker-compose.fedora.yml` |

Los demás del equipo siguen con `docker compose up -d` (A y B en una PC, sin VPN):
`docker-compose.yml` no cambió. Las capas `docker-compose.mac.yml` y
`docker-compose.fedora.yml` apagan el fragmento que no va (perfil `otra-maquina`),
agregan la copia y cambian el HAProxy (`haproxy.mac.cfg` / `haproxy.fedora.cfg`).

**Puertos de HAProxy, iguales en las dos máquinas** (en `127.0.0.1` y en la IP de la VPN):
5432/5433 = A primario/réplica, 5434/5435 = B primario/réplica, 5436 = copia de A
(Fedora), 5437 = copia de B (Mac). El fragmento de la otra máquina se alcanza por su
HAProxy, por la VPN. En la Fedora no se publica `127.0.0.1:5432/5433` (los usa el
PostgreSQL del sistema).

**Cómo se comporta la API** (`api/app/datos/disponibilidad.py`):
- Si un fragmento no responde en `SIGAF_DB_TIMEOUT` s (3 por defecto) y la petición es
  de lectura (GET), lee de la copia y lo marca: `X-SIGAF-Origen: copia`,
  `X-SIGAF-Fragmento-Copia`, `X-SIGAF-Replicado-Hasta` y `X-SIGAF-Ultimo-Contacto`
  (de `sigaf.fn_estado_copia`, `13_estado_copia.sql`). La app muestra una barra
  amarilla con eso.
- Si el dato no está en la copia: **503** `dato_no_en_copia` (no 404: podría existir en el fragmento).
- Escribir en un fragmento que no responde: **503** `fragmento_no_disponible`. Nunca
  se escribe en la copia ni se encola.
- Escrituras en los dos fragmentos (2PC, #62): todo o nada; si uno no responde, 503.

**Configurar** (`db/.env` de cada máquina): `SIGAF_IP_MAC`, `SIGAF_IP_FEDORA` (de
`tailscale ip -4`) y `COMPOSE_FILE` según la tabla. Certificados: la CA vive solo en
la Mac; desde la Mac, `bash patroni/certificados_fedora.sh <IP de la Fedora> fedora`
firma los de la Fedora y se los pasa por ssh sin `ca.key`.

| Para… | Comando (en `db/`, en cada máquina) |
|---|---|
| Levantar | `tailscale status` y `docker compose up -d --build` |
| Ver el fragmento | Mac `docker compose exec pg-a1 patronictl list` · Fedora `docker compose exec pg-b1 patronictl list` |
| Ver la copia | Mac `docker compose exec pg-b-copia patronictl list` · Fedora `docker compose exec pg-a-copia patronictl list` (debe decir `Standby Leader` y `streaming`) |
| Prueba de caída | Mac `bash patroni/prueba_caida.sh` · Fedora `bash patroni/prueba_caida.sh b` |
| Prueba de partición de la VPN | En la Mac: `bash patroni/prueba_particion_vpn.sh todo 90` |
| Apagar | `docker compose down` (**nunca** `-v`: borra la CA y los datos) |

**Problemas comunes**
- `cannot assign requested address`: Tailscale apagado o cambió la IP (`tailscale ip -4` contra el `.env`).
- La copia dice `running` y no `streaming`: la otra máquina o la VPN no responden; vuelve sola al
  regresar (el slot permanente `copia_a`/`copia_b` guarda el WAL, hasta 2 GB por
  `max_slot_wal_keep_size`). Si se pasa de 2 GB hay que recrear la copia.
- En el log de la copia aparece `pg_hba.conf rejects connection ... user "postgres"`: Patroni
  intenta revisar el timeline del otro lado como `postgres`; no afecta a la replicación (ver D20).
- Sin `COMPOSE_FILE` en el `.env`, `docker compose up -d` levanta A y B completos en la máquina
  (la base del equipo): hay que poner la línea y volver a levantar.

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
