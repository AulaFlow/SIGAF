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
