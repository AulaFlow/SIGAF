# Escaneo de vulnerabilidades (ZAP) — SIGAF

Lineamientos IV-d: escaneo de la API publicada por HTTPS, hallazgos y corrección.
Responsable: **Salvador**.

> **Estado: borrador.** La IA levantó los **hechos** del reporte de ZAP (qué alerta, dónde y
> por qué) y propuso la corrección en HAProxy. Lo marcado con ✍️ lo decide y redacta
> Salvador: la valoración de cada hallazgo, la decisión sobre `/docs` (sección 4) y las
> conclusiones. Quitar este aviso cuando esté revisado.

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

✍️ Valoración: confirmar o ajustar el riesgo de cada hallazgo para SIGAF (p. ej., el clickjacking
en una API que solo responde JSON pesa menos que en una página con botones) y si alguno se
acepta como riesgo residual.

## 4. Decisión ✍️: qué hacer con `/docs`, `/redoc` y `/openapi.json`

H3 y H4 no se arreglan con encabezados: vienen del HTML que genera FastAPI. Opciones:

| Opción | Qué implica | Pros | Contras |
|---|---|---|---|
| **A. Cerrarlos en HAProxy** (la que va en la propuesta) | `http-request return status 404` para esas rutas en el 8443 | Desaparecen H3, H4 y H12; una sola CSP estricta para todo; no se publica el mapa de la API; sin cambios en el código | Quien use la app desde el emulador u otra PC no ve Swagger por el 8443; lo ve en `http://127.0.0.1:8000/docs` en la PC que corre el stack (comprobado: 200) o en `api/openapi.json` del repo |
| B. Dejarlos con una CSP con excepciones para esas rutas | CSP aparte para `/docs` y `/redoc`: `script-src https://cdn.jsdelivr.net 'sha256-…'`, `style-src … 'unsafe-inline'`, `img-src … https://fastapi.tiangolo.com` | Swagger sigue en el 8443 | H3 y H4 siguen; ZAP marcará `style-src 'unsafe-inline'`; el hash del script en línea se rompe si cambia la versión de FastAPI |
| C. Servir Swagger UI desde la propia API | `docs_url=None` y una ruta propia con `get_swagger_ui_html(swagger_js_url=…, swagger_css_url=…)` apuntando a archivos estáticos fijados por versión | Sin CDN: se van H3 y H4 sin cerrar `/docs` | Cambio en `api/app/main.py`, archivos estáticos en el repo y en la imagen; sigue publicando el mapa de la API |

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
  nada en navegadores actuales. ✍️ Decidir si se acepta como está o si se pone la combinación
  completa en HAProxy para que desaparezca.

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
| H10 Re-examine Cache-control | Info (baja) | Sigue, Info (baja), evidencia `no-store` | `zap_despues.json` (10015) ✍️ |
| H11 Storable and Cacheable | Info (media) | Corregido: ahora "Non-Storable Content" | `zap_despues.json` (10049-1) |
| H12 Modern Web App | Info | Ya no aplica: `/docs` cerrado | `zap_despues.json` (PASS 10109) |
| Adicional: `/openapi.json` y `/redoc` expuestos | — | Corregido: 404 en el 8443 | `encabezados_despues.txt` |

### Pendiente: escaneo de las rutas de negocio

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
que pasarle un JWT de una cuenta de prueba (`-z "-config replacer..."`). ✍️ Decidir si entra en el
alcance.

## 7. Conclusiones ✍️

(Riesgo residual aceptado, qué queda pendiente y relación con `analisis_riesgos.md`.)
