# HTTPS de la API (D14)

La API de SIGAF sale a la red **solo por HTTPS**, en el puerto **8443**.

```
 App Android / Windows / Web
        │  HTTPS (TLS 1.2 o 1.3)            puerto 8443, abierto a la red
        ▼
 ┌───────────────────────────┐
 │ servicio "https"          │  HAProxy 2.8, IP fija 192.168.77.250
 │ certificado: api.pem      │  (firmado por la CA de SIGAF)
 └───────────────────────────┘
        │  HTTP, solo dentro de la red de Docker
        ▼
 ┌───────────────────────────┐
 │ servicio "api" :8000      │  FastAPI; el 8000 solo en 127.0.0.1 de la PC
 └───────────────────────────┘
        │  PostgreSQL con TLS (verify-ca), igual que antes
        ▼
   haproxy (base) → pg-a1/a2, pg-b1/b2
```

## Cómo funciona

1. **La CA de SIGAF.** `infra/postgres/generar_certificados.sh` (Ricardo, #6) ya creaba
   una autoridad certificadora propia (`ca.crt` público, `ca.key` secreto) para los nodos
   de PostgreSQL. Usamos la misma.
2. **El certificado de la API.** En cada `docker compose up`, el servicio `certificados`
   corre `infra/https/generar_certificado_api.sh`, que firma con esa CA un certificado
   para los nombres de `SIGAF_API_NOMBRES` (por defecto `localhost`, `127.0.0.1` y
   `10.0.2.2`, que es como el emulador de Android ve a la PC). Llave ECDSA P-256, válido
   365 días, solo para servidor (`serverAuth`, `CA:FALSE`). Solo lo vuelve a firmar si
   cambió la lista, si vence en menos de 30 días o si la CA cambió.
3. **HAProxy hace el TLS.** `infra/https/haproxy.cfg`: solo TLS 1.2 y 1.3, cifrados con
   ECDHE (secreto hacia adelante) y GCM/ChaCha20; encabezado HSTS; quita el encabezado
   `Server`. Pasa la petición como HTTP a `api:8000` dentro de Docker.
4. **La IP real en la bitácora de accesos.** HAProxy **reemplaza** `X-Forwarded-For` con
   la IP de quien se conectó, y uvicorn solo le cree ese encabezado a la IP del HAProxy
   (`FORWARDED_ALLOW_IPS=192.168.77.250`). Si alguien manda un `X-Forwarded-For` falso,
   se ignora.
5. **La app confía en la CA de SIGAF.** `app/lib/servicios/cliente_http_io.dart` carga
   `assets/certs/sigaf_ca.crt` en el `SecurityContext` de Dart (Android y Windows). En
   web, el navegador valida con los certificados de Windows, por eso ahí se instala
   `ca.crt` en la PC.

### Qué monta cada contenedor (principio de menor privilegio)

| Contenedor | Ve | No ve |
|---|---|---|
| `certificados` | `ca.key` (la necesita para firmar) | — |
| `https` | `api.pem` (su certificado y su llave), solo lectura | `ca.key`, llaves de los nodos |
| `api` | `ca.crt` | `ca.key`, `api.pem` |

## Levantarlo

```powershell
cd db
docker compose up -d --build
docker compose cp api:/ca/ca.crt .\ca.crt          # la parte pública de la CA
curl.exe --cacert ca.crt https://localhost:8443/health   # {"status":"ok"}
```

Para un celular físico o la VPN, agrega la IP de la PC (`ipconfig`) en `db/.env`:

```
SIGAF_API_NOMBRES=localhost,127.0.0.1,10.0.2.2,192.168.1.50
```

y luego `docker compose up -d` y `docker compose restart https` (HAProxy lee el
certificado al arrancar). **La app no se recompila**: confía en la CA, no en el
certificado.

## Para la app (Kevin)

1. Copia el `ca.crt` **de la computadora que va a correr el servidor en la demo** a
   `app/assets/certs/sigaf_ca.crt` (no se sube a git).
2. Compila con la URL HTTPS (agrega `--dart-define=DEMO=true` si es la versión demo):

   | Plataforma | URL |
   |---|---|
   | APK en el emulador | `--dart-define=API_URL=https://10.0.2.2:8443` |
   | Windows | `--dart-define=API_URL=https://localhost:8443` |
   | Web en la misma PC | `--dart-define=API_URL=https://localhost:8443` |
   | Celular físico | `--dart-define=API_URL=https://<IP de la PC>:8443` (la IP debe estar en `SIGAF_API_NOMBRES`) |

   Sin `API_URL`, la app usa `https://localhost:8443` (`app/lib/config.dart`), así que
   en Windows y en web en la misma PC el define es opcional. Ya no hay valor por
   defecto en HTTP: un olvido hace que la app falle con "Conexión no segura" o
   "Sin conexión", nunca que mande datos sin cifrar.

3. **Web:** instala la CA en Windows una vez y reinicia el navegador (Chrome y Edge
   usan el almacén de Windows; Firefox no):

   ```powershell
   certutil -user -addstore Root ca.crt
   ```

   El origen desde donde se sirve la web debe estar en `SIGAF_CORS_ORIGENES`
   (por defecto `http://localhost:8080`).

Si la app dice "Conexión no segura: el certificado no es de SIGAF", el `sigaf_ca.crt`
de la app no es el de ese servidor o la URL usa un nombre que no está en
`SIGAF_API_NOMBRES`.

## Cuidado

- `docker compose down -v` borra los volúmenes: se crea **otra** CA y las apps ya
  compiladas dejan de confiar. Para la demo, no uses `-v` en la PC del servidor.
- El tramo HAProxy → API va en HTTP, pero solo dentro de la red de Docker de la misma PC.
- En Docker Desktop (Windows/Mac) los puertos publicados pasan por un proxy de Docker,
  así que una conexión desde otra máquina puede llegar con la IP interna de Docker
  (`192.168.77.1`) en vez de la del celular. En Linux se ve la IP real.
- `ca.key` sigue en el volumen `certs` (riesgo conocido: lo ideal es sacarla de la PC de los nodos).

## Cómo se probó

Con todo el compose arriba (Linux, Docker 29):

| Prueba | Resultado |
|---|---|
| `curl --cacert ca.crt https://localhost:8443/health` | 200, HTTP/2, TLS 1.3, con HSTS |
| Igual sin `--cacert` | falla: "unable to get local issuer certificate" |
| Nombre que no está en el certificado | falla: "no alternative certificate subject name matches" |
| Cliente con TLS 1.1 como máximo | rechazado |
| Login por HTTPS desde un contenedor con IP 192.168.77.123 y `X-Forwarded-For: 6.6.6.6` | la bitácora guarda `192.168.77.123` |
| Login directo al 8000 con `X-Forwarded-For: 6.6.6.6` | la bitácora guarda la IP de conexión, no la inventada |
| Agregar una IP a `SIGAF_API_NOMBRES` | se vuelve a firmar el certificado con la misma CA |
| Cliente Dart 3.14 con `SecurityContext` + `IOClient` (misma lógica que la app) | 200 con la CA de SIGAF; `HandshakeException` sin ella |

## Preguntas que pueden hacer en la defensa

- **¿Por qué no Let's Encrypt?** Pide un dominio público y que internet llegue a la PC.
  En el salón no hay ninguno de los dos.
- **¿Por qué no aceptar cualquier certificado en la app?** Así cualquiera en la misma
  red podría ponerse en medio (ataque *man in the middle*) y leer contraseñas y tokens.
  Confiar solo en nuestra CA lo evita.
- **¿Por qué no instalar la CA en el teléfono?** Desde Android 7 las apps ignoran las CA
  que instala el usuario, y el `network_security_config` de Android no aplica al cliente
  HTTP de Dart. Meter la CA en la app funciona en Android y Windows por igual.
- **¿Por qué HAProxy y no TLS en uvicorn?** La API no tiene la llave del certificado; si
  alguien la compromete, no se lleva la llave. Y cambiar el certificado no obliga a
  reconstruir la imagen de la API.
- **¿Por qué otro HAProxy y no el de la base?** Si uno falla, el otro sigue: la API
  sigue llegando a la base aunque el HTTPS se caiga, y al revés.
