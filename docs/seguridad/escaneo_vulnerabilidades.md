# Escaneo de vulnerabilidades (ZAP y nmap) — SIGAF

Lineamientos IV-d: escaneo de la API publicada por HTTPS y de los puertos del sistema,
hallazgos y corrección. Responsable: **Salvador**.

> La IA levantó los hechos, buscó las fuentes y propuso valores; Salvador los revisó y aceptó (ver bitácora).

## 1. Qué se escaneó

| | |
|---|---|
| Herramienta | OWASP ZAP 2.17.1, *baseline* (`zap-baseline.py`): araña de 1 min + reglas **pasivas** (no ataca, solo revisa las respuestas) |
| Objetivo | `https://host.docker.internal:8443` — el HAProxy de HTTPS (D14) delante de la API, visto desde un contenedor como lo vería otra PC de la red |
| Fecha | 2026-12-03 06:49 UTC (2026-12-03 00:49 hora local) |
| Rutas que encontró | 4: `/`, `/docs`, `/robots.txt`, `/sitemap.xml` (todas GET) |
| Evidencia | `evidencias/zap/zap_baseline.json`, `evidencias/zap/zap_baseline.html`, `evidencias/zap/zap_baseline.yaml` (plan que corrió ZAP; ZAP lo escribe como `zap.yaml` y el segundo escaneo lo sobrescribía, así que se renombró) |

**Límite importante:** la araña solo sigue enlaces, y la API responde JSON sin enlaces, así que
no vio ninguna ruta de negocio (`/alumno/...`, `/profesor/...`, `/admin/...`, `/mensajes/...`).
Además, las reglas pasivas de encabezados (CSP, clickjacking, `nosniff`, COOP/COEP/CORP,
`Permissions-Policy`) **solo revisan respuestas HTML**: por eso en el primer escaneo solo salieron
en `/docs`. Ver sección 6.

## 2. Resumen

| Riesgo | Alertas |
|---|---|
| Alto | 0 |
| Medio | 3 |
| Bajo | 6 |
| Informativo | 3 |

Todas salen de dos causas:

1. **HAProxy no pone encabezados de seguridad** (salvo HSTS). La API (FastAPI) tampoco.
2. **`/docs` (Swagger UI) está publicado en el 8443** y carga su JavaScript y CSS desde
   `cdn.jsdelivr.net` con la versión flotante `swagger-ui-dist@5` y sin `integrity`.

## 3. Hallazgos

| # | Alerta (regla ZAP) | Riesgo (confianza) | CWE | Dónde | Causa | Corrección propuesta |
|---|---|---|---|---|---|---|
| H1 | Content Security Policy (CSP) Header Not Set (10038) | Medio (alta) | 693 | `/docs` | Ninguna respuesta trae CSP | CSP estricta en HAProxy: `default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'` |
| H2 | Missing Anti-clickjacking Header (10020) | Medio (media) | 1021 | `/docs` | Sin `X-Frame-Options` ni `frame-ancestors` | `X-Frame-Options: DENY` + `frame-ancestors 'none'` en la CSP |
| H3 | Sub Resource Integrity Attribute Missing (90003) | Medio (alta) | 345 | `/docs` (2 etiquetas: `swagger-ui.css` y `swagger-ui-bundle.js`) | FastAPI genera el HTML de Swagger UI con el CDN y sin `integrity`; con `@5` flotante ni siquiera se podría fijar un hash | Cerrar `/docs` hacia fuera (sección 4) |
| H4 | Cross-Domain JavaScript Source File Inclusion (10017) | Bajo (media) | 829 | `/docs` | Mismo origen que H3: JS de un tercero | Cerrar `/docs` hacia fuera (sección 4) |
| H5 | Cross-Origin-Embedder-Policy Missing (90004-2) | Bajo (media) | 693 | `/docs` | Sin COEP | `Cross-Origin-Embedder-Policy: require-corp` |
| H6 | Cross-Origin-Opener-Policy Missing (90004-3) | Bajo (media) | 693 | `/docs` | Sin COOP | `Cross-Origin-Opener-Policy: same-origin` |
| H7 | Cross-Origin-Resource-Policy Missing (90004-1) | Bajo (media) | 693 | `/docs` | Sin CORP | `Cross-Origin-Resource-Policy: same-origin` |
| H8 | Permissions Policy Header Not Set (10063) | Bajo (media) | 693 | `/docs` | Sin `Permissions-Policy` | Negar cámara, micrófono, ubicación, pagos, USB |
| H9 | X-Content-Type-Options Header Missing (10021) | Bajo (media) | 693 | `/docs` | Sin `nosniff` | `X-Content-Type-Options: nosniff` |
| H10 | Re-examine Cache-control Directives (10015) | Info (baja) | 525 | `/docs` | Sin `Cache-Control` | `Cache-Control: no-store` |
| H11 | Storable and Cacheable Content (10049-3) | Info (media) | 524 | `/`, `/docs`, `/robots.txt`, `/sitemap.xml` | Sin `Cache-Control`, ZAP supone que se puede guardar hasta 1 año | `Cache-Control: no-store` (las respuestas de la API traen datos personales) |
| H12 | Modern Web Application (10109) | Info (media) | — | `/docs` | Solo informa que la página usa JS | No requiere cambio |

Las alertas H1–H9 solo salen en `/docs` porque las reglas pasivas de encabezados solo revisan
respuestas HTML; las respuestas JSON de la API tampoco traían esos encabezados (revisado con
`curl` contra `/`, `/health`, `/openapi.json` y una ruta inexistente: solo `Strict-Transport-Security`).

**Hallazgo adicional (no lo marca ZAP):** `/docs`, `/redoc` y `/openapi.json` responden 200 en
el 8443, que está abierto a la red (`db/docker-compose.yml`, servicio `https`). `/openapi.json`
entrega el mapa completo de la API: rutas, parámetros y esquemas, incluidas las 16 de `/admin`.

**Valoración de Salvador:** se mantienen los riesgos de ZAP, salvo **H2 (clickjacking), que baja a
Bajo**: una API que solo responde JSON, sin botones, apenas tiene superficie para clickjacking.
Ninguno queda como riesgo residual salvo H10 (sección 6).

## 4. Decisión: qué hacer con `/docs`, `/redoc` y `/openapi.json`

H3 y H4 no se arreglan con encabezados: vienen del HTML que genera FastAPI. Opciones:

| Opción | Qué implica | Pros | Contras |
|---|---|---|---|
| **A. Cerrarlos en HAProxy** (la que va en la propuesta) | `http-request return status 404` para esas rutas en el 8443 | Desaparecen H3, H4 y H12; una sola CSP estricta para todo; no se publica el mapa de la API; sin cambios en el código | Quien use la app desde el emulador u otra PC no ve Swagger por el 8443; lo ve en `http://127.0.0.1:8000/docs` en la PC que corre el stack (comprobado: 200) o en `api/openapi.json` del repo |
| B. Dejarlos con una CSP con excepciones para esas rutas | CSP aparte para `/docs` y `/redoc`: `script-src https://cdn.jsdelivr.net 'sha256-…'`, `style-src … 'unsafe-inline'`, `img-src … https://fastapi.tiangolo.com` | Swagger sigue en el 8443 | H3 y H4 siguen; ZAP marcará `style-src 'unsafe-inline'`; el hash del script en línea se rompe si cambia la versión de FastAPI |
| C. Servir Swagger UI desde la propia API | `docs_url=None` y una ruta propia con `get_swagger_ui_html(swagger_js_url=…, swagger_css_url=…)` apuntando a archivos estáticos fijados por versión | Sin CDN: se van H3 y H4 sin cerrar `/docs` | Cambio en `api/app/main.py`, archivos estáticos en el repo y en la imagen; sigue publicando el mapa de la API |

La opción A es la que está aplicada en `infra/https/haproxy.cfg` y la que mide el segundo
escaneo (sección 6). Si Salvador elige B o C, hay que revertir esas líneas y volver a escanear.

**Decisión de Salvador:** opción **A**, porque ya está aplicada y medida, quita H3, H4 y H12, y no
publica el mapa de `/admin`; Swagger sigue disponible en `127.0.0.1:8000` en la PC que corre el stack.

## 5. Corrección propuesta en HAProxy

En `infra/https/haproxy.cfg`, `frontend api_https`:

```haproxy
    # La documentación interactiva no se publica hacia fuera (opción A).
    acl documentacion path /docs /redoc /openapi.json
    acl documentacion path_beg /docs/
    http-request return status 404 content-type application/json string '{"detail":"Not Found"}' hdr Vary Origin if documentacion
    default_backend api

    # http-after-response (no http-response): también cubre lo que genera HAProxy (404 de arriba, 503).
    http-after-response set-header Strict-Transport-Security "max-age=31536000"
    http-after-response set-header Content-Security-Policy "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    http-after-response set-header X-Frame-Options DENY
    http-after-response set-header X-Content-Type-Options nosniff
    http-after-response set-header Referrer-Policy no-referrer
    http-after-response set-header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"
    http-after-response set-header Cross-Origin-Opener-Policy same-origin
    http-after-response set-header Cross-Origin-Embedder-Policy require-corp
    http-after-response set-header Cross-Origin-Resource-Policy same-origin
    http-after-response set-header Cache-Control no-store unless { res.hdr(cache-control) -m found }
    http-after-response del-header Server
```

Notas:

- **El 404 de `/docs` es igual al de la API** (mismo cuerpo `{"detail":"Not Found"}`, mismo
  `Content-Type`, mismos encabezados) para no confirmar que la ruta existe.
- **CORS sigue funcionando.** `Cross-Origin-Resource-Policy: same-origin` solo aplica a
  peticiones *no-cors* (`<img>`, `<script>`); la app web de Flutter usa `fetch` con CORS. Probado:
  el *preflight* desde `http://localhost:8080` (el origen de `SIGAF_CORS_ORIGENES`) responde 200 con
  `access-control-allow-origin`, y los encabezados `X-SIGAF-*` de D20 se siguen exponiendo.
- **La CSP no estorba a la app.** La CSP de una respuesta JSON no la aplica el navegador a la
  página de Flutter, que tiene su propio origen.
- **`Cache-Control: no-store`** solo se pone si la API no manda uno propio.
- `HSTS` no lleva `includeSubDomains` porque los nombres son `localhost`, IPs y `10.0.2.2`.

### Verificación hecha (antes de aplicarla al stack)

- `haproxy -c` con `haproxy:2.8` (la misma imagen del compose): `Configuration file is valid`.
- Un HAProxy de prueba con la config nueva en `127.0.0.1:18443`, en la red `sigaf_default` y con
  el volumen `sigaf_certs-api`, sin tocar el contenedor `https` que estaba corriendo:
  - `/health` 200 y `/` 404 con los 10 encabezados de arriba y sin `Server`.
  - `/docs`, `/docs/oauth2-redirect`, `/redoc`, `/openapi.json`: 404 con los mismos encabezados
    que el 404 de la API (solo cambia el orden).
  - CORS con `Origin: http://localhost:8080`: *preflight* 200 y GET 200 con `access-control-allow-origin`.

## 6. Aplicar y volver a escanear

### Aplicación

`docker compose restart https` en `db/` (el archivo está montado en el contenedor) el
2026-12-03. Después del reinicio, `https://localhost:8443/health` responde con los 10
encabezados y `/docs` da 404: `evidencias/zap/encabezados_despues.txt`.

### Segundo escaneo

```powershell
docker run --rm --add-host host.docker.internal:host-gateway `
  -v "${PWD}\docs\seguridad\evidencias\zap:/zap/wrk:rw" -t ghcr.io/zaproxy/zaproxy:stable `
  zap-baseline.py -t https://host.docker.internal:8443/health `
  -J zap_despues.json -r zap_despues.html -I
```

| | |
|---|---|
| Fecha | 2026-12-03 07:05 UTC (01:05 hora local) |
| Objetivo | `https://host.docker.internal:8443/health` (el primero fue `/docs`, que ahora da 404) |
| Rutas que encontró | 4: `/`, `/health`, `/robots.txt`, `/sitemap.xml` |
| Resultado | `FAIL-NEW: 0  WARN-NEW: 2  PASS: 66`: ningún alto, medio ni bajo; 2 informativos |
| Evidencia | `evidencias/zap/zap_despues.json`, `evidencias/zap/zap_despues.html`, `evidencias/zap/zap_despues.yaml` |

Quedan dos alertas informativas, las dos de caché:

- **Non-Storable Content (10049-1)**, Info (media), en las 4 rutas, evidencia `no-store`. Es la
  versión "buena" de H11: ZAP confirma que ya **no** se puede guardar la respuesta.
- **Re-examine Cache-control Directives (10015)**, Info (baja), en `/health`, evidencia `no-store`.
  La regla busca la combinación `no-cache, no-store, must-revalidate`. Según la RFC 9111,
  `no-store` solo ya impide guardar la respuesta, así que las otras dos directivas no cambian
  nada en navegadores actuales. **Decisión de Salvador:** se acepta como está; agregar las otras
  directivas solo callaría una alerta informativa.

### Cuidado al leer los PASS

Como el segundo escaneo solo vio respuestas JSON, el `PASS` de las reglas de encabezados
(10020, 10021, 10038, 10063, 90004) **no prueba por sí solo** que los encabezados estén: esas
reglas no revisan JSON y también habrían pasado sin la corrección. La prueba de H1, H2 y H5–H9
es `encabezados_despues.txt` (los 10 encabezados en 200 y 404, también en los 404 que genera
HAProxy). Lo que sí muestra el escaneo es que ya no hay HTML con JS de un CDN (H3, H4, H12) y
que cambió la caché (H10, H11).

### Antes y después

| Hallazgo | Antes (`zap_baseline.json`) | Después | Cómo se comprueba |
|---|---|---|---|
| H1 CSP | Medio | Corregido | `encabezados_despues.txt` |
| H2 Clickjacking | Medio | Corregido | `encabezados_despues.txt` (`X-Frame-Options` y `frame-ancestors`) |
| H3 SRI | Medio | Ya no aplica: `/docs` cerrado en el 8443 | `zap_despues.json` (PASS 90003) y 404 en `encabezados_despues.txt` |
| H4 JS de otro dominio | Bajo | Ya no aplica: `/docs` cerrado | `zap_despues.json` (PASS 10017) |
| H5–H7 COEP / COOP / CORP | Bajo | Corregido | `encabezados_despues.txt` |
| H8 Permissions-Policy | Bajo | Corregido | `encabezados_despues.txt` |
| H9 X-Content-Type-Options | Bajo | Corregido | `encabezados_despues.txt` |
| H10 Re-examine Cache-control | Info (baja) | Sigue, Info (baja), evidencia `no-store` | `zap_despues.json` (10015); aceptado |
| H11 Storable and Cacheable | Info (media) | Corregido: ahora "Non-Storable Content" | `zap_despues.json` (10049-1) |
| H12 Modern Web App | Info | Ya no aplica: `/docs` cerrado | `zap_despues.json` (PASS 10109) |
| Adicional: `/openapi.json` y `/redoc` expuestos | — | Corregido: 404 en el 8443 | `encabezados_despues.txt` |

### Límite: escaneo de las rutas de negocio

Ninguno de los dos escaneos vio las rutas de negocio (límite de la sección 1). Para eso sirve un
escaneo de API con el contrato del repo, que además corre reglas activas:

```powershell
docker run --rm --add-host host.docker.internal:host-gateway -v "${PWD}:/zap/wrk:rw" `
  -t ghcr.io/zaproxy/zaproxy:stable `
  zap-api-scan.py -t /zap/wrk/api/openapi.json -f openapi `
  -O https://host.docker.internal:8443 `
  -J docs/seguridad/evidencias/zap/zap_api.json -r docs/seguridad/evidencias/zap/zap_api.html
```

Sin token, casi todas las rutas responderán 401/403; para revisar lo que hay detrás del login hay
que pasarle un JWT de una cuenta de prueba (`-z "-config replacer..."`). **Decisión de Salvador:**
queda fuera del alcance y se documenta como límite: las reglas activas mandan escrituras a la
base de la demo, y además hace falta un JWT.

### Límite: el 8444 de Funnel no se escaneó

Los dos escaneos son del 3 dic, contra el 8443. El 5 dic en la noche entró el #90, que publica en Internet
el HAProxy del 8444 con Tailscale Funnel. Ese frontend repite los encabezados de seguridad del
8443 en las respuestas de la API y cierra `/docs`, `/redoc` y `/openapi.json`, pero la CSP
estricta y COEP no se ponen en la app web (romperían Flutter), así que ZAP sí marcaría ahí la
falta de CSP. Queda como mejora un baseline contra la URL pública:

```powershell
docker run --rm -v "${PWD}:/zap/wrk:rw" -t ghcr.io/zaproxy/zaproxy:stable `
  zap-baseline.py -t https://<URL de Funnel>/api/health `
  -J docs/seguridad/evidencias/zap/zap_funnel.json -r docs/seguridad/evidencias/zap/zap_funnel.html
```

## 7. Escaneo de puertos (nmap, #43 y D19)

ZAP solo revisa la API por HTTP. Para ver **qué puertos del sistema quedan alcanzables desde
la red** se usó nmap en el #43 (requisito 7 de Seguridad). Lo hizo Ricardo el 2026-11-30, en
dos partes; las decisiones están en `docs/decisiones.md` (D19) y la evidencia en
`docs/bitacora_ia.md` (filas del 30 nov).

**Sin IPs reales.** Las salidas de nmap se guardaron **fuera del repo** porque traen las IPs de
la LAN y de Tailscale (D15, D17). Aquí se escriben como `<IP LAN de la Mac>`,
`<IP VPN de la Mac>`, etc. Solo aparecen tal cual dos rangos que ya están en D19:
`192.168.77.0/24` (la red interna de Docker del compose) y `192.168.0.0/16` (la regla vieja
de `pg_hba`). Ninguno es la IP de un equipo.

### 7.1 Qué se escaneó

| Desde | Contra | Para ver |
|---|---|---|
| La Fedora | `<IP LAN de la Mac>` | Qué publica la Mac a cualquiera de la misma red (casa o escuela) |
| La Fedora | `<IP VPN de la Mac>` | Qué deja pasar la ACL de Tailscale |
| La Mac | `<IP LAN de la Fedora>` y `<IP VPN de la Fedora>` | El sshd de la Fedora en la LAN y por la VPN (repetido el 6 dic, ver 7.4) |

Puertos de interés: 5432-5435 (HAProxy de la base, un puerto por fragmento y papel), 7000
(tablero de HAProxy), 22 (sshd de la Fedora).

### 7.2 Hallazgos y corrección

| # | Hallazgo (antes) | Riesgo | Corrección | Después | Commit |
|---|---|---|---|---|---|
| N1 | **Tablero de HAProxy en `0.0.0.0:7000` sin contraseña**: cualquiera en la LAN veía qué nodo es el primario de cada fragmento y el estado de las réplicas | Reconocimiento: dice a quién atacar | Publicarlo solo en `127.0.0.1:7070` (alternativas: contraseña por HTTP o quitarlo) | Desde la red el 7070 está cerrado; desde la misma PC responde HTTP 200 | `e046b1b` |
| N2 | **5432-5435 abiertos en la LAN** de la Mac: la base aceptaba conexiones TCP de cualquier equipo de la red (aunque luego pidiera TLS y contraseña) | Fuerza bruta de contraseñas y exposición de PostgreSQL a la LAN | HAProxy publica 5432-5435 solo en `127.0.0.1` y en la IP de la VPN, ya no en `0.0.0.0` (D19) | Desde la LAN, 5432-5435 pasaron de abiertos a **cerrados**; por la VPN, igual que antes (lo limita la ACL) | `cdf3dae` |
| N3 | `pg_hba` aceptaba replicación y respaldos desde `192.168.0.0/16`, que también cubre las LAN domésticas y la de la escuela | Una regla más amplia de lo necesario | Acotar a `192.168.77.0/24` (la red de Docker del compose) | Los 6 miembros de los clústeres siguieron en `streaming` | `cdf3dae` |
| N4 | **sshd de la Fedora abierto en la LAN** (puerto 22) | Fuerza bruta contra SSH desde cualquier equipo de la red | Zona `sigaf-vpn` de firewalld (solo ssh) y quitar ssh de FedoraWorkstation | El 22 pasó de abierto a **bloqueado en la LAN**; sigue abierto por la VPN | ver PR del #43 |
| N5 | 7000 abierto en la LAN de la Mac **después** de N1 | — | Ninguna: es el receptor de **AirPlay de macOS**, no SIGAF (#44) | Sigue abierto; ajeno a SIGAF | — |
| N6 | Zona FedoraWorkstation abre **1025-65535** en la LAN de la Fedora | Cualquier programa que escuche en ese rango queda visible en la LAN | Ninguna (D19): Docker publica por fuera de firewalld y cerrar el rango puede romper servicios del escritorio | Documentado como riesgo | — |

Por la VPN, en los dos escaneos solo se vio lo que permite la ACL de Tailscale (riesgo
R-TAILSCALE en `analisis_riesgos.md`).

### 7.3 Estado actual de los puertos (según los compose, después de D20)

D20 (2 dic) cambió la topología **después** de los escaneos: se quitó `docker-compose.vpn.yml`
y cada máquina publica su fragmento en la VPN con su propia capa. Lo que publica cada compose hoy:

| Puerto | Servicio | Escucha en | Archivo |
|---|---|---|---|
| 8443 | HTTPS de la API (HAProxy) | **Todas las interfaces** (a propósito: es la puerta de la app, D14) | `db/docker-compose.yml` |
| 8000 | API sin TLS | `127.0.0.1` | `db/docker-compose.yml` |
| 5432-5435 | HAProxy de la base | `127.0.0.1` | `db/docker-compose.yml` |
| 5432-5433 | Fragmento A (primario y réplica) | `<IP VPN de la Mac>` | `db/docker-compose.mac.yml` |
| 5434-5435 | Fragmento B (primario y réplica) | `127.0.0.1` y `<IP VPN de la Fedora>` | `db/docker-compose.fedora.yml` |
| 7070 | Tablero de HAProxy | `127.0.0.1` | `db/docker-compose.yml`, `db/docker-compose.fedora.yml` |
| 27017 | MongoDB (analítica) | `127.0.0.1` | `db/docker-compose.yml` |

La tabla de arriba sale de los archivos; el escaneo con la topología de D20 está en 7.4. El 8443 es el único puerto de SIGAF pensado para la LAN, y es el que revisó
ZAP (secciones 1 a 6).

Para repetirlo (desde otra PC de la misma red; las IPs van en la línea de comandos, no en el repo):

```bash
# Puertos de SIGAF contra la IP LAN de cada máquina
nmap -Pn -p 22,5432-5435,6432-6435,7000,7070,8000,8008,8009,8443,27017 <IP LAN de la Mac>
nmap -Pn -p 22,5432-5435,6432-6435,7000,7070,8000,8008,8009,8443,27017 <IP LAN de la Fedora>
# Versión y cifrados del 8443
nmap -Pn -sV --script ssl-enum-ciphers -p 8443 <IP LAN de la Mac>
```

Antes de guardar la salida en `evidencias/nmap/`, reemplazar las IPs por los marcadores de
arriba (por ejemplo, con `sed`), o dejarla fuera del repo como en el #43.

### 7.4 nmap con la topología de D20 (6 dic 2026)

Ricardo repitió nmap el 6 dic a las 16:17 (antes) y a las 16:38 (después), con los mismos 14
puertos de arriba, en las dos direcciones (Fedora → Mac y Mac → Fedora), por la LAN (IPv4 e IPv6)
y por la VPN. Las salidas siguen fuera del repo porque traen IPs reales; las analizó Salvador.

| Destino | Antes (16:17) | Después (16:38) |
|---|---|---|
| Mac por LAN (IPv4 e IPv6) | Abiertos: 3307 (MySQL), 33060 (MySQL X), 5000 y 7000 (AirPlay), 8443 | Abierto solo 8443; el resto `closed` |
| Mac por VPN | Abiertos 5432 y 5433; el resto `filtered` | Igual |
| Fedora por LAN (IPv4) | Abierto solo 8443 | Igual |
| Fedora por LAN (IPv6) | Abierto solo 8443; el resto `filtered` | Igual |
| Fedora por VPN | Abiertos 22, 5434 y 5435; el resto `filtered` | Igual |

- El cambio fue solo en la Mac: se cerraron MySQL y AirPlay hacia la LAN (N5 ya no aplica).
- Por la VPN cada máquina expone solo sus puertos de PostgreSQL (y la Fedora el 22), como dice la
  ACL de Tailscale de D20.
- En la Fedora el 22 por la LAN sale `closed` y no `filtered` porque firewalld responde con
  REJECT; la bitácora del firewall (`docs/seguridad/analisis_trafico.md`) muestra esos rechazos.
- El 8443 sigue abierto en la LAN de las dos máquinas a propósito hasta la defensa (#90). La URL
  pública de Funnel entra por el 8444, que solo escucha en `localhost`.

**Valoración de Salvador:** N5 se acepta (es AirPlay de macOS, ajeno a SIGAF; se apaga en la Mac
para la demo). N6 se acepta y queda documentado (D19). El 8443 abierto en todas las interfaces
es aceptable: es la única puerta de la app, con TLS, encabezados de seguridad y JWT.

## 8. Conclusiones

Las revisiones de seguridad me ayudaron a encontrar cosas que no eran tan evidentes al usar el sistema normalmente. ZAP señaló aspectos que tuvimos que corregir y Wireshark permitió detectar información que aparecía en una conexión sin cifrar. Después de los cambios, volvimos a revisar para comprobar que el problema ya no aparecía. Esto me enseñó que hay que revisar el sistema desde distintos puntos y que un resultado favorable no significa que ya se haya revisado todo.
