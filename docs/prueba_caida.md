# Prueba de caída del primario (issue #9)

## Qué se probó

Que si el primario de un fragmento se cae de golpe, la réplica toma su lugar
sola, **sin perder datos**, y que la API sigue usando la misma dirección.

## Cómo está armado (`db/docker-compose.yml`)

| Pieza | Para qué sirve |
|---|---|
| `etcd` | Lleva el registro de quién es el primario de cada fragmento. Patroni lo consulta. |
| `pg-a1`, `pg-a2` | Fragmento A (CCB, CCSH, CCA). PostgreSQL 16 + Patroni. Uno es primario y el otro réplica síncrona. |
| `pg-b1`, `pg-b2` | Fragmento B (CCEA, CCS, CCDC). Igual que A. |
| `haproxy` | Puerta fija. 5432 = primario A, 5433 = réplica A, 5434 = primario B, 5435 = réplica B. Pregunta a Patroni (puerto 8008) quién es quién. |
| `certificados` | Genera la CA y un certificado por nodo con `infra/postgres/generar_certificados.sh`. |

Seguridad (de `infra/postgres`, issue de roles y TLS): TLS obligatorio, también
en la replicación entre nodos (`pg_stat_replication` muestra `ssl = t`, TLSv1.3),
`pg_hba` de Ricardo, usuario `sigaf_replicador` y roles de `05_seguridad.sql` /
`06_credenciales.sql`. Conectarse sin TLS es rechazado.

## Decisiones del equipo que aplica

- **CAP: CP en lo académico.** `synchronous_mode: true`: cada escritura espera a
  que la réplica la confirme, así una calificación guardada no se pierde.
- **CP estricto** (decidido por alex el 24 nov 2026): `synchronous_mode_strict: true`.
  Si la réplica de un fragmento se cae, ese fragmento **no acepta escrituras**
  hasta que vuelva. Se prefiere no escribir a escribir algo que se pueda perder.

## Cómo correrla

```bash
cd db
cp .env.example .env          # y poner contraseñas reales (mínimo 12 caracteres)
docker compose up -d --build
MSYS_NO_PATHCONV=1 docker compose exec pg-a1 patronictl -c /etc/patroni.yml list   # quién es primario (en Git Bash)
bash patroni/prueba_caida.sh      # fragmento A
bash patroni/prueba_caida.sh b    # fragmento B
```

Tablero de HAProxy: http://localhost:7070, solo desde la misma computadora (verde = ese nodo atiende ese puerto). Antes estaba en el 7000 abierto a toda la red.

## Resultado (24 nov 2026, en una máquina)

| Paso | Fragmento A | Fragmento B |
|---|---|---|
| Calificación guardada antes de la caída | 9.50, ya en la réplica | 9.50, ya en la réplica |
| Caída del primario (`docker kill`) | pg-a1 | pg-b1 |
| Tiempo hasta que la réplica es primario | **19 s** | **19 s** |
| ¿Sigue la calificación? | Sí, cero pérdida | Sí, cero pérdida |
| Escribir sin réplica | Se queda esperando (CP estricto) | Se queda esperando |
| Regresa el nodo caído | Entra como réplica síncrona | Igual |
| Escribir de nuevo | Funciona | Funciona |

Los ~19 s salen de `ttl: 20` en Patroni: es lo que espera antes de dar por
muerto al primario. Bajarlo hace el failover más rápido, pero aumenta el riesgo
de cambiar de primario por un corte de red de unos segundos.

## Resultado con el nodo remoto (30 nov 2026, Mac + Fedora por la VPN, #27)

Fragmento A con 3 miembros: pg-a1 y pg-a2 en la Mac y pg-a3 en Fedora
(`nofailover`, `nosync`, D18). Se tumbó el primario `pg-a2` con `docker kill`
mientras se intentaba un login en la API cada segundo.

| Qué | Resultado |
|---|---|
| Failover | pg-a1 promovido en 17 s (TL 2 → 3) |
| Pérdida de datos | Ninguna: la calificación de prueba sigue ahí |
| Réplica remota | pg-a3 nunca se promovió; siguió al nuevo primario sola y volvió a `streaming` en TL 3 |
| Escritura sin réplica síncrona | Se queda esperando (CP estricto): pg-a3 es `nosync`, así que no cuenta |
| Login de la API (escribe en `bitacora_acceso`) | 7 respuestas 200 y 5 sin respuesta en 3 s, mientras no hubo primario o réplica síncrona; al regresar pg-a2 volvió a responder |

Lo que muestra: la réplica remota no salva las escrituras cuando cae un nodo de
la Mac (por diseño: `nosync`); sí sobrevive al failover y queda como copia
fuera de la Mac. Evidencia (con IPs de la tailnet) fuera del repo.

## Partición de la VPN (30 nov 2026, Mac + Fedora, #27)

`db/patroni/prueba_particion_vpn.sh` (modo `mac` en la Mac, modo `fedora` en la
Fedora). Complementa `prueba_particion.sh`, que parte la red dentro de la Mac:
aquí se corta la VPN entera con `tailscale down` en la Fedora durante 90 s.

| Qué | Resultado |
|---|---|
| Réplicas remotas durante el corte | pg-a3 y pg-b3 siguieron en recuperación (solo lectura) en las 9 revisiones: nunca hubo dos primarios (`nofailover`) |
| La Mac durante el corte | A y B siguieron con su primario y su réplica síncrona; pg-a3 y pg-b3 desaparecieron de `patronictl list` |
| Escrituras en la Mac | Se escribió en el primario de A sin esperar a la réplica remota (`nosync`) |
| API | 3 de 3 logins respondieron 200 durante el corte |
| Vuelta | pg-a3 y pg-b3 regresaron a `streaming` solas, 95 s después de `tailscale up` (unos 27 s fueron de Tailscale reconectando) |
| Pérdida de datos | Ninguna: la fila escrita en la Mac durante el corte llegó a pg-a3 |

Lo que muestra: si se corta la VPN, la Mac sigue atendiendo sin cambios y la
Fedora no intenta quedarse con el primario; al volver, se pone al día sola.
Evidencia (con IPs de la tailnet) fuera del repo.

## Plan original de 4 laptops (lo reemplazó D20)

- Un nodo por laptop: pg-a1 y pg-b1 en dos laptops, pg-a2 y pg-b2 en otras dos,
  una de ellas remota por la VPN (hoy: réplicas pg-a3 y pg-b3 en Fedora, D18).
- etcd con 3 miembros (uno solo es punto único de falla).
- Llenar `directorio_fragmento` con `haproxy:5432` (A) y `haproxy:5434` (B) para
  el enrutador de la API (issue #6).

---

# Prueba de partición de red (issue #27)

## Qué se probó

En la prueba de arriba el nodo **se apaga**. Aquí el nodo **sigue prendido pero
sin red** (`docker network disconnect`): ya no ve a etcd ni a su compañero.
Es el caso peligroso del *split brain*: ¿pueden quedar dos primarios
escribiendo cosas distintas? Script: `db/patroni/prueba_particion.sh`.

| Escenario | Qué se corta |
|---|---|
| 1. `primario` | La red del primario del fragmento A |
| 2. `replica` | La red de la réplica del fragmento A |
| 3. `fragmento` | La red de los dos nodos de A (B se queda conectado) |

En cada uno se cuentan las filas de todas las tablas de `sigaf` antes y
después, y se guardan filas de prueba en `public.prueba_particion` en cada
momento (antes, durante y después del corte).

## Cómo correrla

```bash
cd db
docker compose up -d
bash patroni/prueba_particion.sh todos         # los 3 escenarios (~6 min)
bash patroni/prueba_particion.sh primario      # o uno solo
bash patroni/prueba_particion.sh primario b    # en el fragmento B
```

Para cortar y regresar la red a mano (por ejemplo, para la captura del tablero
de HAProxy en http://localhost:7000):

```bash
docker network disconnect sigaf_default sigaf-pg-a1-1
docker network connect --alias pg-a1 sigaf_default sigaf-pg-a1-1   # el --alias es obligatorio
```

Sin `--alias pg-a1`, el nodo regresa a la red pero nadie lo encuentra por su
nombre (etcd, HAProxy y su réplica lo buscan como `pg-a1`).

## Qué pasa en cada escenario

**1. Se aísla el primario.** El primario aislado no puede renovar su "candado"
en etcd. A los `retry_timeout` (5 s) Patroni lo **baja solo a réplica**, aunque
nadie le avise. A los ~`ttl` (20 s) el candado vence y la réplica, que sí ve a
etcd, **se vuelve primario**. Nunca hay dos primarios. Una escritura que llega
al aislado **nunca se confirma** (no tiene réplica que la acepte) y se descarta
al volver. El nuevo primario tampoco confirma escrituras, porque se quedó sin
réplica (CP estricto): esperan y se guardan cuando el nodo regresa.

**2. Se aísla la réplica.** El primario sigue viendo a etcd, así que sigue de
primario (no hay cambio). Pero sin réplica no confirma escrituras: se quedan
esperando y se guardan en cuanto la réplica regresa. La réplica se pone al
corriente sola.

**3. Se aísla el fragmento A completo.** Los dos nodos de A pierden etcd y se
bajan a réplica: A no acepta escrituras. **B sigue escribiendo normal**: los
fragmentos son independientes. Al regresar la red, A elige primario y réplica
solo.

## Resultado (29 nov 2026, en la PC de alex, con los datos del reparto cargados)

| | Esc. 1: primario | Esc. 2: réplica | Esc. 3: fragmento A |
|---|---|---|---|
| ¿Dos primarios a la vez? | No: pg-a1 se bajó solo | No | No: A se queda sin primario |
| Cambio de primario | **30 s** (pg-a1 → pg-a2) | No hace falta | — |
| Escribir durante el corte | No se confirma (CP estricto) | No se confirma (CP estricto) | A no; **B sí** (1 escritura) |
| Escritura hecha en el aislado | Se descarta (nunca se confirmó) | — | — |
| Escritura que esperaba a la réplica | Se guardó al volver | Se guardó al volver | — |
| Al regresar la red | Hizo falta `patronictl reinit` (ver abajo) | Volvió solo | Volvió solo* |
| Filas en `sigaf` (A) antes → después | 75 243 → 75 243 en los dos nodos | 75 243 → 75 243 en los dos nodos | 75 243 → 75 243 |
| Filas en `sigaf` (B) antes → después | — | — | 75 802 → 75 802 |
| Resultado | **Cero pérdida** | **Cero pérdida** | **Cero pérdida** |

En la nube (Linux) el cambio de primario tardó 17–20 s; en la PC con Docker
en Windows, 30 s. Sale del `ttl: 20` de Patroni más lo que tarda cada máquina.

\* Solo si se regresa la red **después** de que venza en etcd el candado del
primario viejo (`ttl` = 20 s); el script lo espera. Si se regresa antes, el
nodo que era primario puede quedar atorado igual que en el escenario 1 y el
script le hace `reinit`.

## Resuelto (#64, 3 dic 2026): el primario viejo ya se resincroniza solo

Con el usuario `sigaf_rewind` (`authentication.rewind` de Patroni, solo `LOGIN`, solo la
base `postgres`, solo la red de Docker y con TLS), Patroni ya puede revisar al nuevo
primario. Corrida de nuevo `prueba_particion.sh primario` en A y en B (3 dic, PC de alex):

| | Fragmento A | Fragmento B |
|---|---|---|
| Cambio de primario | 23 s (pg-a2 → pg-a1) | 28 s (pg-b1 → pg-b2) |
| Al regresar la red | **Volvió solo** | **Volvió solo** |
| ¿Hizo falta `reinit`? | No | No |
| Resultado | Cero pérdida | Cero pérdida |

En el log del nodo viejo: `reinitializing due to diverged timelines` y luego
`replica has been created using basebackup`, sin intervención. Los rechazos de
`pg_hba` al usuario `postgres` desaparecieron. El script conserva el `reinit` solo
como respaldo por si un nodo no vuelve en 45 s. Antes de este cambio (3 dic, 02:06 UTC)
el fragmento A estuvo ~28 min sin escrituras tras un failover, hasta el `reinit` a mano.

Lo que sigue documenta la situación anterior.

## Antes del #64: el primario viejo no se resincronizaba solo

En el escenario 1, cuando el primario viejo regresa queda como
`Replica running` con la **línea de tiempo (TL) vieja** y no copia nada.
Pasa porque, al bajarse, escribió un último registro (el *checkpoint* de
apagado) que el nuevo primario no tiene: sus historias se separaron.

Patroni sí sabe arreglarlo (`remove_data_directory_on_diverged_timelines: true`),
pero antes se conecta al nuevo primario para revisarlo, y lo hace con el
usuario `postgres`. El `pg_hba` del equipo **no deja entrar a `postgres` por la
red** (mínimo privilegio), así que la revisión falla y el nodo se queda
esperando. En el log se ve:

```
FATAL:  pg_hba.conf rejects connection for host "192.168.77.2", user "postgres"
```

**Decisión (alex, 29 nov 2026; cambiada el 3 dic por el #64):** no cambiar la configuración de seguridad.
El script detecta que el nodo se atoró y corre:

```bash
docker compose exec pg-a2 patronictl -c /etc/patroni.yml reinit sigaf-a pg-a1 --force
```

`reinit` borra la copia del nodo viejo y la vuelve a copiar del primario actual.
No se pierde nada confirmado, porque con CP estricto todo lo confirmado ya
estaba en el nuevo primario. Opciones descartadas: un usuario `sigaf_rewind`
solo para esta revisión (Patroni lo soporta en `authentication.rewind`), o
dejar entrar a `postgres` por la red con TLS.
