# Análisis de tráfico (#84)

Lineamientos IV-d.6: análisis de tráfico con alguna herramienta. Se capturó con **tcpdump** en la
Fedora (nodo de B) y Salvador analizó los archivos en **Wireshark**. Se buscó responder dos
preguntas: ¿qué ve alguien en la red local? y ¿qué ve alguien dentro de la VPN?

Los `.pcap` traen IPs de la LAN y de la tailnet, así que **no están en el repositorio** (D15):
se guardan fuera y las capturas de pantalla van con las IPs anonimizadas. Aquí `<MAC>` y
`<FEDORA>` son las IPs de Tailscale de cada máquina.

## Cómo se capturó

En la Fedora, 40 s por captura, mientras se abrían conexiones TLS de prueba hacia A y B:

```
sudo timeout -s INT 40 tcpdump -U -i <interfaz> -nn -w <archivo>.pcap '<filtro>'
openssl s_client -starttls postgres -connect sigaf-mac:5432 -CAfile ca.crt -verify_return_error -brief
openssl s_client -starttls postgres -connect sigaf-fedora:5434 -CAfile ca.crt -verify_return_error -brief
```

`ca.crt` es la parte pública de la CA de SIGAF (#6). `-U` y `-s INT` hacen que tcpdump
escriba cada paquete y cierre bien el archivo al terminar.

| Captura | Interfaz | Filtro | Paquetes |
|---|---|---|---|
| Red física (antes) | `wlo1` | `udp and host <IP LAN de la Mac>` | 1,323 |
| Túnel, antes del #109 | `tailscale0` | `tcp portrange 5432-5435` | 1,148 |
| Túnel, después del #109 | `tailscale0` | `tcp portrange 5432-5435` | 1,044 |

## 1. Lo que se ve en la red local

Los 1,323 paquetes entre la Mac y la Fedora son **UDP 41641 ↔ 41641**: el túnel WireGuard de
Tailscale (D17). No aparece ningún puerto de PostgreSQL ni contenido legible. Quien esté en la
misma red solo sabe que las dos máquinas hablan, no qué se dicen.

## 2. Lo que se ve dentro de la VPN

Dentro del túnel sí se ven los puertos de SIGAF: 5432/5433 (A en la Mac) y 5434/5435 (B en la
Fedora). Hay tres tipos de tráfico:

- **Replicación de las copias (D20):** TLSv1.3 con `TLS_AES_256_GCM_SHA384`. En Wireshark se ve el
  *Server Hello* y después solo *Application Data*.
- **Revisión de HAProxy** al fragmento del otro lado: conexiones TCP que abren y cierran
  (`option tcp-check`), sin datos.
- **Conexiones de prueba con `openssl`.**

Búsqueda de texto en claro (`tcpdump -A` y `grep`):

| Búsqueda | Antes del #109 | Después del #109 |
|---|---|---|
| SQL (`select`, `insert`, `update`) | 0 | 0 |
| Mensaje de inicio de PostgreSQL sin cifrar (`user postgres`, `statement_timeout`) | **16** | **0** |

## 3. Hallazgo y corrección

Salvador encontró en la captura de antes mensajes de inicio de PostgreSQL **sin cifrar**, cada
5 s, con `user=postgres`, `database=postgres` y
`options=-c statement_timeout=2000 -c search_path=pg_catalog`.

- **Origen:** las copias de D20 (`pg-a-copia` en la Fedora y `pg-b-copia` en la Mac). Patroni
  revisa al líder del otro lado cada `loop_wait` (5 s). Como las copias no tienen `sigaf_rewind`
  (#64), lo hace con el superusuario.
- **Por qué en claro:** el bloque `superuser` del `entrypoint.sh` no tenía `sslmode`, así que
  libpq usaba `prefer`. `pg_hba` rechaza a `postgres` por red. Tras el rechazo por TLS, libpq
  **reintentaba sin TLS**, y en el log aparecía `no pg_hba.conf entry ... no encryption`.
- **Qué se exponía:** el usuario, la base y las opciones de conexión. La contraseña no, porque
  `pg_hba` rechaza antes de pedirla. El tráfico iba dentro de WireGuard, así que solo lo veía
  alguien con acceso a la tailnet.
- **Corrección (#109, actualización en D20):** `sslmode: verify-full` y `sslrootcert` en el
  bloque `superuser`. Con `verify-full`, libpq no reintenta sin TLS y además verifica el
  certificado del otro lado. Se recrearon solo las dos copias, sin failover.
- **Verificación:** 0 rechazos `no encryption` en los primarios de A y B, y la captura de después
  ya no tiene ningún mensaje de inicio en claro. El rechazo sigue apareciendo en el log cada 5 s,
  ahora por TLS (contra aceptado en D20).

## 4. Certificados

Antes, `openssl s_client` se corrió sin la CA y marcaba "self-signed certificate in certificate
chain": openssl no conoce la CA privada de SIGAF. Se repitió con `-CAfile ca.crt` y
`-verify_return_error`. Resultado de las 6 conexiones: **`Verification: OK`**, TLSv1.3,
`TLS_AES_256_GCM_SHA384`, certificados `CN=pg-a2` (A) y `CN=pg-b1` (B) firmados por
`O=SIGAF, CN=SIGAF CA`.

## Conclusión

Hay dos capas de cifrado. Por fuera, WireGuard: en la LAN no se ve nada de SIGAF. Por dentro,
TLS en todas las conexiones a PostgreSQL. El análisis encontró un hueco real (el reintento sin
TLS del superusuario en las copias) y quedó corregido y verificado con una segunda captura.

## Evidencia (fuera del repositorio)

`sigaf-evidencias/84_seguridad/`: `sigaf_fisica.pcap`, `sigaf_tailscale0.pcap` (antes),
`sigaf_tailscale0_despues.pcap`, `sigaf_tls.txt` (antes) y `sigaf_tls_despues.txt`. Las capturas
de Wireshark están abajo.

## Capturas de Wireshark (IPs y MACs anonimizadas)

En las capturas `100.64.0.3` es la Mac, `100.64.0.2` la Fedora (IPs de Tailscale cambiadas) y
`02:00:00:00:00:0x` son MACs falsas. Están en [`evidencias/wireshark/`](evidencias/wireshark/).

| # | Archivo | Qué muestra |
|---|---|---|
| 1 | [`1_jerarquia_fisica.png`](evidencias/wireshark/1_jerarquia_fisica.png) | Jerarquía de protocolos de la red física: 100 % UDP (WireGuard) |
| 2 | [`2_wireguard_cifrado.png`](evidencias/wireshark/2_wireguard_cifrado.png) | Paquete WireGuard *Transport Data* con *Encrypted Packet* |
| 3 | [`3_jerarquia_tunel.png`](evidencias/wireshark/3_jerarquia_tunel.png) | Jerarquía dentro del túnel: TLS y PGSQL |
| 4 | [`4_tls13_server_hello.png`](evidencias/wireshark/4_tls13_server_hello.png) | Server Hello con TLS 1.3 y `TLS_AES_256_GCM_SHA384` |
| 5 | [`5_cero_sql.png`](evidencias/wireshark/5_cero_sql.png) | `frame contains "SELECT"` / `"password"`: 0 paquetes |
| 6a | [`6a_startup_sin_cifrar.png`](evidencias/wireshark/6a_startup_sin_cifrar.png) | Antes: *Startup message* en claro con `user=postgres` |
| 6b | [`6b_rechazo_no_encryption.png`](evidencias/wireshark/6b_rechazo_no_encryption.png) | Antes: el servidor lo rechaza con `no encryption` |
| 6c | [`6c_despues_solo_ssl.png`](evidencias/wireshark/6c_despues_solo_ssl.png) | Después del #109: filtro `pgsql`, solo *SSL request* y *SSL response* |
| 7 | [`7_openssl_verificacion_ok.png`](evidencias/wireshark/7_openssl_verificacion_ok.png) | `openssl s_client` con `-CAfile`: `Verification: OK` en `pg-a2` y `pg-b1` |
