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

## Pendiente para las 4 laptops

- Un nodo por laptop: pg-a1 y pg-b1 en dos laptops, pg-a2 y pg-b2 en otras dos,
  una de ellas remota por la VPN (hoy: réplicas pg-a3 y pg-b3 en Fedora, D18).
- etcd con 3 miembros (uno solo es punto único de falla).
- Llenar `directorio_fragmento` con `haproxy:5432` (A) y `haproxy:5434` (B) para
  el enrutador de la API (issue #6).
