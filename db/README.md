# db

Scripts SQL (esquema, fragmentación, replicación, triggers), MongoDB y `docker-compose`.

## Orden de carga

`01_tablas` → `02_indices` → `03_funciones_triggers` → `05_seguridad` → `06_credenciales` → `07_margen_entrega` → `08_permisos_admin` → `09_bitacora_acceso` → `10_examenes` → `11_asistencia_sin_fecha_futura` → `12_mensajeria` → `13_estado_copia` → `14_decision_2pc` → `15_reglas_academicas` → `16_inscripcion_vigente` → `17_promedio_completo` → `18_choques_horario`. `19_nombres_catalogos.sql` no es de esquema: pone nombres reales a carreras y materias en una base cargada antes del #103 (el generador ya los trae); se corre con `psql -1 -v ON_ERROR_STOP=1` en el primario de A y en el de B, y es re-ejecutable.
`08_permisos_admin.sql` da a la API el permiso de `fn_datos_alumno` (D12); `10_examenes.sql` agrega los exámenes de archivo y de varias correctas (#7); `11_asistencia_sin_fecha_futura.sql` impide pasar lista con fecha futura (hora de México); `12_mensajeria.sql` guarda la pareja alumno–profesor de los directos y deja una sola conversación por grupo y por pareja (#7). `13_estado_copia.sql` le dice a la API qué tan al día está la copia de un fragmento (D20). `14_decision_2pc.sql` guarda la decisión del commit en dos fases (D20). `15_reglas_academicas.sql` agrega `bitacora_calificacion_entrega` (cada cambio de calificación de `entrega` y `entrega_examen`), hace que `bitacora_calificacion` registre también la validación (operación `V`) y guarda quién hizo el cambio con `session_user` (antes quedaba `postgres`). `16_inscripcion_vigente.sql` hace que `sp_inscribir_alumno` rechace un periodo que no está vigente y una materia ya aprobada (409 en la API). `17_promedio_completo.sql` deja el promedio de parciales en NULL hasta que estén los 3 y agrega `parciales_capturados` a `v_boleta`. `18_choques_horario.sql` rechaza que un profesor o un alumno tengan dos grupos encimados en el mismo periodo (409 en la API).
`pruebas.sql` (P1–P15), luego `pruebas_seguridad.sql` (S1–S11), `pruebas_reglas_academicas.sql` (R1–R7), `pruebas_inscripcion.sql` (I1–I6), `pruebas_promedio.sql` (R1–R5) y `pruebas_horario.sql` (H1–H7) se corren sobre una base recién cargada.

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
  intenta revisar el timeline del otro lado como `postgres`; no afecta a la replicación (ver D20;
  lo resuelve el #64).
- Sin `COMPOSE_FILE` en el `.env`, `docker compose up -d` levanta A y B completos en la máquina
  (la base del equipo): hay que poner la línea y volver a levantar.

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

1. Registro de la decisión: el gid se inserta en `sigaf.decision_2pc` de A, dentro de la
   transacción de A (`14_decision_2pc.sql`, D20). La fila existe si y solo si A confirmó.
2. `PREPARE TRANSACTION` en A y luego en B: cada uno promete que puede confirmar.
3. Si los dos prometieron, `COMMIT PREPARED` en A y luego en B. Si no, `ROLLBACK` en B y luego en A.

Si la API se cae o la VPN se corta a la mitad, `recuperar_2pc` (al arrancar y **cada
minuto**) revisa `pg_prepared_xacts` y decide con la fila: si está en A, se confirma en
todos; si no está, nadie confirmó y se revierte en todos. Solo toca las de **su** API: el
gid es `sigaf2pc-<SIGAF_API_ID>-…` (`mac`, `fedora`; `api` si no se configura). Si algún
fragmento no responde, no toca nada y lo intenta al minuto siguiente.

Con un fragmento caído, altas y cambios de usuarios responden 503
`fragmento_no_disponible` y no se escribe en ninguno. Si la conexión se corta justo al
confirmar A, responde 503 `confirmacion_pendiente`: en cuanto vuelva, queda en los dos
fragmentos o en ninguno.

Si una API se pierde para siempre, sus transacciones preparadas se quedan (bloquean esas
filas de `usuario`). A mano, como `sigaf_dba`: si el gid está en `sigaf.decision_2pc` de A,
`COMMIT PREPARED '<gid>'` en cada fragmento que la tenga; si no, `ROLLBACK PREPARED '<gid>'`.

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

Las réplicas y las copias (D20) necesitan un valor **igual o mayor** que el del primario.
Si una copia no está conectada por Tailscale cuando se cambia en el primario, deja de
aplicar cambios hasta que se le pone el mismo valor y se reinicia.
