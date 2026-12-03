# Registro de decisiones — SIGAF

Decisiones de diseño que cambian cómo se comporta el sistema y por qué se tomaron.
Una fila por decisión; si una decisión se revierte, se agrega otra fila que lo diga
(no se borra la anterior).

Las decisiones las tomamos los integrantes del equipo (Angel Ricardo Figueroa Flores,
Álvaro Alexis Acosta Villalpando, Kevin Matthew Saldívar Morales y Salvador Olivares
Mauricio). La IA (Claude) solo presentó alternativas con pros y contras y ayudó a
redactar (Lineamientos 5.1 a 5.3); queda en `docs/bitacora_ia.md`.

## Resumen

| Fecha | Issue | Decisión | Por qué | Consecuencia | Quién |
|---|---|---|---|---|---|
| 2026-11-22 | #4 | **D1.** Shard key: `centro_academico_id`. | 9 de las 10 consultas frecuentes se resuelven dentro de un solo centro. | Un alumno o grupo vive en un solo fragmento. | Equipo |
| 2026-11-22 | #4 | **D2.** Fragmentación horizontal derivada: `inscripcion`, `calificacion`, `entrega` y `asistencia` van con el centro del grupo; catálogos y usuarios se replican. | Lo académico de un grupo queda junto y no hay consultas entre fragmentos. | `entrega` y `asistencia` heredan `centro_academico_id` por trigger. | Equipo |
| 2026-11-22 | #4 | **D3.** Fragmentación vertical de `alumno`: datos académicos por un lado y personales (nombre, apellidos) en otra tabla restringida. | Separar sirve para proteger los datos personales. | La API lee datos personales solo por `fn_datos_alumno` (D12). | Equipo |
| 2026-11-22 | — | **D4.** Postura CAP mixta: CP para lo académico, eventual para avisos, mensajes y MongoDB. | Una calificación no puede tener dos valores; un aviso puede llegar tarde. | Ver D5: se ajustó al implementar. | Equipo |
| 2026-11-24 | #9 | **D5.** Ajuste de D4: **CP estricto en todo PostgreSQL** (`synchronous_mode_strict`); eventual solo en MongoDB. | Patroni configura la replicación síncrona por clúster, no por tabla; separar avisos daba más trabajo que valor. | Si se cae la réplica de un fragmento, ese fragmento no acepta escrituras (tampoco avisos) hasta que vuelva. | Álvaro |
| 2026-11-23 | #4 | **D6.** Reparto definitivo: A = CCB, CCSH, CCA · B = CCEA, CCS, CCDC. | Es el reparto más parejo con el conteo real del generador. | Agregar un centro nuevo obliga a decidir su fragmento. | Equipo |
| 2026-11-22 | — | **D7.** Nodos: 4 laptops, 2 fragmentos con primario y réplica; una laptop remota por VPN. | Los lineamientos piden nodos locales y remotos. | Ver D8. | Equipo |
| 2026-11-26 | #27 | **D8.** Ajuste de D7: por ahora los 4 nodos corren como contenedores en una PC; el nodo remoto queda pendiente (#27). | Así se pudo desarrollar y probar el failover sin depender de 4 equipos. | Falta definir qué laptop es la remota y probar la conexión por VPN. | Equipo |
| 2026-11-24 | #9 | **D9.** Alta disponibilidad con Patroni + etcd + HAProxy (en lugar de promover a mano o CockroachDB). | Failover automático y una puerta fija para la API. | etcd es un solo contenedor: si cae, Patroni no puede elegir nuevo primario. | Álvaro |
| 2026-11-22 | #11 | **D10.** Controles principales: roles con mínimo privilegio y seudonimización + cifrado (matrícula con HMAC, nombre cifrado, bcrypt). TLS obligatorio entre nodos y desde la API. | Son los que atacan los riesgos principales (alterar calificaciones, fuga de datos). | La llave HMAC vive fuera de la base. | Equipo |
| 2026-11-25 | #7 | **D11.** El enrutador busca a un alumno o grupo **en ambos fragmentos** y usa el que responda. | No confía en un dato del cliente ni obliga a cambiar los ids. | Doble consulta; si un fragmento está caído no se sabe si el dato está ahí. | Equipo |
| 2026-11-25 | #7 | **D12.** `fn_datos_alumno`: función `SECURITY DEFINER`, `EXECUTE` al rol `sigaf_api` (hoy su único miembro es `sigaf_api_svc`; lo comprueba S11), `search_path` fijo, sin `PUBLIC`. | La API nunca toca la tabla de datos personales. | Requiere `db/08` (Ricardo); sin él la ruta responde 500. | Equipo |
| 2026-11-25 | #26 | **D13.** Monitoreo con script + CSV + Matplotlib; respaldos `pg_dump` por fragmento desde la réplica, con TLS y usuario de solo lectura. | Pocos recursos y fácil de restaurar (ver `docs/monitoreo_respaldos.md`). | No hay alertas automáticas; el respaldo es lógico, no incremental. | Álvaro |
| 2026-11-26 | #28 | **D14.** La API en Docker valida el certificado de la base con `verify-ca` vía HAProxy y solo recibe `ca.crt`; escucha en `127.0.0.1:8000`. | HAProxy no está en el certificado (verify-full fallaría) y la API no necesita la llave de la CA. | Solo se entra desde la misma PC; el HTTPS de la API lo hacen Salva/Kevin. | Álvaro |
| 2026-11-21 | — | **D15.** Repositorio público en la organización AulaFlow. | GitHub Free solo protege `main` en repos públicos. | No se suben secretos ni datos reales (solo sintéticos, `.env` fuera). | Equipo |
| 2026-11-30 | #41 | **D16.** Firma Ed25519 del `.sha256` de cada respaldo; llave privada como secreto de Docker compose fuera del repo, pública en `db/respaldos/firma_respaldos.pub`; no se restaura un respaldo cuya firma no se verifica. | Respaldos, porque usábamos sha256 y si se alteraba se podría recalcular el hash. Secreto de compose, porque así la llave no aparece en las variables y queda fuera del repo. | Cada máquina que haga respaldos necesita su llave privada y su ruta en `SIGAF_LLAVE_FIRMA_RESPALDOS`; sin esa variable el compose no arranca. La llave pública del repo es la de la máquina de la demo. | Ricardo |
| 2026-12-01 | #41 | **D16 (cambio).** Cada PC que hace respaldos tiene **su propia llave**: la pública vive junto a la privada, fuera del repo, y se monta en el contenedor `respaldos` (`SIGAF_PUB_FIRMA_RESPALDOS` → `PUBLICA_FIRMA`). La del repo se queda como la de Ricardo y es el valor por defecto. Alternativas: una sola llave para el equipo; reemplazar la del repo. | `generar_llave_firma.sh` sobrescribía la `.pub` del repo en cada PC que lo corría; con una sola llave habría que pasar la privada entre personas. | Un respaldo solo se verifica con la `.pub` de la PC que lo hizo. `respaldar.sh` avisa al arrancar si la privada y la pública no son pareja. | Ricardo y alex |
| 2026-11-26 | #11 | Si el intento de inicio de sesión no se puede anotar en `bitacora_acceso`, **no hay sesión**: el error se propaga (500) y no se entrega token. | Los lineamientos piden la bitácora de accesos; es preferible que nadie entre a que alguien entre sin dejar rastro. | `db/09_bitacora_acceso.sql` debe estar cargado en la base **antes** de desplegar la API; sin la tabla ningún login funciona. | Salvador |
| 2026-11-26 | #11 | El token JWT **no se revisa contra la base** en cada petición (sin estado) y dura 60 minutos (`SIGAF_JWT_MINUTOS`, 5 a 1440). | Ninguna petición tiene que ir a la base solo para saber quién es la persona. | Si un administrador desactiva una cuenta, su token sigue sirviendo hasta que venza (máximo la vida del token). | Salvador |
| 2026-11-26 | #11 | El correo del login se pasa **a minúsculas** antes de buscarlo, y se busca por igualdad exacta. | El generador, `pruebas.sql` y la limpieza guardan siempre minúsculas (verificado); la igualdad exacta usa el índice UNIQUE de `usuario.correo`. | La base **no** obliga minúsculas (no se agregó un CHECK, a propósito): una carga futura debe guardarlas así o esa cuenta no podrá entrar. | Salvador |
| 2026-11-26 | #11 | Todos los fallos de login responden lo mismo (401 "Correo o contraseña incorrectos") y gastan el mismo trabajo de bcrypt; el motivo real solo va a la bitácora. | Que no se pueda saber qué correos existen, ni por el mensaje ni por el tiempo de respuesta. | Para depurar un login fallido hay que consultar `bitacora_acceso` (solo la lee `sigaf_admin`). | Salvador |
| 2026-11-30 | #7 | Exámenes de dos tipos (`db/10`): **en línea** (preguntas de opción múltiple; una pregunta puede tener varias correctas y vale solo si el alumno marca exactamente esas: todo o nada; un solo intento; al enviar ve su puntaje y las correctas) y **de archivo** (el profe sube el examen, el alumno sube su respuesta dentro de la ventana y el profe califica). El de archivo vive en `examen` (columna `tipo`) con su propia tabla `entrega_examen`, no reutiliza `tarea`. Alternativas: reutilizar tarea/entrega; una sola correcta por pregunta; puntos parciales. | (borrador) Todos los exámenes en una sola lista con su ventana de apertura y cierre, sin mezclarlos con las tareas; todo o nada es fácil de explicar y no premia marcar todas las casillas. | `respuesta` cambia su UNIQUE a `(intento_id, opcion_id)` y gana una FK compuesta a `opcion`; `fn_calificar_intento` se reescribe; `entrega_examen` hereda el centro como `entrega`. `db/10` se carga en los dos fragmentos. | Ricardo |
| 2026-11-30 | #7 | No se puede pasar lista con **fecha futura** ("hoy" = día en `America/Mexico_City`). La regla va en la API (422 con el campo `fecha`) **y** en la base (trigger de `db/11`). Alternativas: solo API; solo base. | Hallazgo de Salvador al revisar el #45. (borrador) En la API para que la app reciba un error claro; en la base para que tampoco se la salte un script o el administrador. | Las fechas pasadas sí se aceptan (corregir o capturar una lista atrasada). `db/11` se carga en A y B. | Ricardo |
| 2026-11-30 | #27 | **D17.** VPN del nodo remoto: **Tailscale** (túneles WireGuard; Tailscale solo coordina las llaves públicas), con cuentas personales en la misma tailnet. Mac `sigaf-mac` y Fedora `sigaf-fedora` (las IPs de la tailnet van fuera del repo, D15). | Tiene que funcionar con la Mac y la Fedora en casas distintas sin IP pública (NAT o CGNAT) y también en la misma red, sin un equipo prendido como servidor. | `pg_hba` y los comentarios usan `10.8.0.0/24` y hay que pasarlos a la subred de Tailscale (pendiente: `100.64.0.0/10` o un /32 por equipo). Dependemos del plano de control de un tercero (riesgo de disponibilidad, no de confidencialidad). En la escuela la VPN puede no levantar, por eso se muestra en video. | Ricardo |
| 2026-12-02 | #27 | **D20.** Un fragmento completo por máquina: Mac = A (`pg-a1` + `pg-a2`) + copia de B; Fedora = B (`pg-b1` + `pg-b2`) + copia de A. Cada máquina con su etcd; copias como *standby cluster* de Patroni con slot permanente. **Escrituras siempre CP; lecturas degradadas a la copia, marcadas como tales, cuando el fragmento cae.** Reemplaza a D18. | Con D18 todo dependía de la Mac; así cada máquina sigue sola con lo suyo. Escrituras CP porque una calificación no puede tener dos valores; lecturas de la copia marcadas porque un dato un poco atrasado es mejor que una pantalla vacía. | Si la VPN se corta, cada máquina sigue leyendo y escribiendo su fragmento; del otro solo lee de la copia (`X-SIGAF-Origen: copia`) y escribir en él da 503. Un dato que no está en la copia da 503, no 404. | Ricardo, con apoyo de la IA |
| 2026-12-01 | D14 | La API sale a la red **solo por HTTPS** en el puerto 8443: un HAProxy aparte hace el TLS con un certificado firmado por la **CA de SIGAF**, y la app de Android/Windows trae `ca.crt` adentro y confía solo en esa CA (más las del sistema). | No hay dominio público para Let's Encrypt; la CA ya existe (#6); Android 7+ no confía en CA instaladas por el usuario y el `network_security_config` no aplica al cliente HTTP de Dart. | Si se borran los volúmenes (`down -v`) cambia la CA y hay que recompilar la app; la web necesita `ca.crt` instalado en la PC donde se abre; HTTPS termina en el HAProxy (el tramo a `api:8000` va en claro dentro de Docker). | Salvador (borrador) |

## Detalle (contexto, alternativas y justificación)

> **Borrador:** > Las justificaciones marcadas "(borrador)" las redactó la IA como punto de partida y las revisa el equipo en el PR.

### D1. Shard key
- **Contexto:** elegir el campo con el que se reparten los datos entre A y B.
- **Alternativas:** `carrera_id` (un profesor con grupos en varias carreras consultaría dos fragmentos); `periodo_id` (casi todo el tráfico cae en el periodo actual, un fragmento trabajaría y el otro no).
- **Justificación (borrador):** casi todo lo que hace un alumno o profesor pasa dentro de su centro, así que con el centro como llave casi nunca hay que ir a los dos fragmentos. Además el profesor sugirió centro o carrera.

### D2. Fragmentación horizontal derivada
- **Contexto:** el profesor pide al menos una tabla fragmentada.
- **Alternativas:** solo `calificacion` (separa calificación de inscripción y obliga a cruzar fragmentos); todo lo académico (más configuración para el tiempo que había).
- **Justificación (borrador):** inscripción, calificación, entrega y asistencia siempre se consultan juntas por grupo; si viven en el mismo fragmento, una boleta se arma con una sola consulta.

### D3. Fragmentación vertical de `alumno`
- **Contexto:** los lineamientos piden horizontal y/o vertical.
- **Alternativas:** solo horizontal (no protege datos personales); metadatos de entrega (solo demuestra el concepto).
- **Justificación (borrador):** separar nombre y apellidos deja que casi todo el sistema trabaje con la matrícula seudónima y que solo una función controlada vea los datos personales.

### D4 y D5. Postura CAP
- **Contexto:** ante una partición de red no se puede tener a la vez consistencia y disponibilidad.
- **Alternativas:** CP para todo (tampoco se leen avisos en una falla); AP para todo (dos calificaciones distintas para un alumno); mixta por tabla (lo planeado en D4).
- **Qué cambió:** al configurar Patroni (#9) la replicación síncrona aplica a todo el clúster. Se eligió `synchronous_mode_strict`: cada escritura espera a la réplica y, si no hay réplica, no se escribe.
- **Justificación :** en este caso nuestra decidion fue preservar el cp, en este caso patroni aplica sincronio en todo el cluster, preferimos perder el servico unos minutos que perder una calificacion

### D6. Reparto A/B
- **Contexto:** asignar los 6 centros a los 2 fragmentos.
- **Alternativas:** A = CCB, CCS, CCA (520 vs 480 alumnos, menos parejo); A = CCB, CCDC, CCA (450 vs 550).
- **Justificación (borrador):** es el reparto más parejo; se confirmó el 23 nov con los conteos del generador (#4) y lo verifica el script de reparto (#8).

### D7 y D8. Distribución de nodos
- **Contexto:** se piden nodos locales y remotos, replicación y prueba de caída.
- **Alternativas:** contenedores en 1–2 máquinas (dos configuraciones que mantener); primario + 2 réplicas (6 nodos, no alcanzan 4 laptops).
- **Qué cambió:** hoy los 4 nodos (`pg-a1`, `pg-a2`, `pg-b1`, `pg-b2`) son contenedores en una PC. El nodo remoto y la VPN están en #27.
- **Justificación ):** con el uso de contenedores se simulo un failover haciendo uso de 4 contenedores y hacer pruebas de respaldos sin usr los 4 equipos
- **Pendiente:** qué laptop es la remota y de quién es cada una.

### D9. Patroni + etcd + HAProxy
- **Contexto:** se pide alta disponibilidad y prueba de pérdida de nodo.
- **Alternativas:** promover la réplica a mano (lento y depende de una persona); CockroachDB (ya se practicó antes; el equipo prefirió PostgreSQL y ver la replicación por dentro).
- **Justificación :** patroni fue nuestra mejor opcion ya que es automatico y no requiere intervencion humana, despues de 20 segundos este promueve a otro lider 

### D10. Controles de seguridad principales
- **Contexto:** elegir en qué controles poner más peso al defender.
- **Alternativas con menor peso:** TLS (se implementa, lo piden los lineamientos); auditoría e IDS (bitácora de calificaciones ya existe; IDS en Seguridad).
- **Justificación (borrador):** los riesgos más graves son que alguien altere calificaciones o se filtren datos personales; roles separados limitan quién puede escribir y la seudonimización hace que una fuga no diga de quién son los datos.
- **Ajuste:** el responsable de la seguridad de la API es Salvador (#11), no Ricardo como decía el documento del 22 nov.

### D11. Enrutador pregunta en ambos fragmentos
- **Alternativas:** la app manda el centro (se puede falsear); deducirlo del id (cambiar el generador y un alumno no podría cambiar de centro); tabla replicada (otra tabla que sincronizar).
- **Justificación (borrador):** son solo dos fragmentos, así que preguntar a los dos cuesta poco y no depende de nada que mande el cliente.

### D12. `fn_datos_alumno` con `SECURITY DEFINER`
- **Alternativas:** `GRANT` directo a la API (podría leer toda la tabla); usuario aparte (dos credenciales en el mismo proceso, aísla menos de lo que parece); `EXECUTE` directo al usuario `sigaf_api_svc` en vez del rol (sería el único `GRANT` a un usuario en todo el esquema).
- **Justificación (borrador):** la API solo puede pedir lo que la función devuelve; aunque roben su usuario no pueden leer la tabla completa.

### D13. Monitoreo y respaldos (#26)
- **Alternativas:** Prometheus + Grafana; solo `patronictl`; `pg_basebackup`; pgBackRest; script en Windows con superusuario.
- **Justificación (del equipo, Álvaro):** ver `docs/monitoreo_respaldos.md`, sección "Decisiones".

### D14. API en Docker (#28)
- **Alternativas:** `verify-full` (falla porque `haproxy` no está en el SAN del certificado; se podría agregar); montar todo el volumen de certificados (la API vería `ca.key`); publicar en `0.0.0.0:8000` (cualquiera en la red entraría sin HTTPS).
- - **Justificación:** usamos verify-ca porque la API entra por HAProxy y el certificado no dice "haproxy", así que verify-full fallaría; verify-ca igual revisa que el certificado esté firmado por nosotros. A la API solo le damos ca.crt, que sirve para revisar certificados, y no ca.key, que sirve para crearlos; si alguien entra al contenedor de la API, no puede fabricar certificados falsos. La dejamos en 127.0.0.1 porque aún no tiene HTTPS.
### D15. Repositorio público
- **Alternativas:** privado (GitHub Free no permite proteger `main` en privados de una organización).
- **Justificación (borrador):** queríamos que nadie pudiera subir a `main` sin PR y revisión; como todos los datos son sintéticos, que sea público no expone nada real.

### D16. Firma de los respaldos
- **Alternativas:** firmar las entregas de los alumnos (depende del #29, que sube el archivo); firmar un archivo de configuración (quien puede cambiar la configuración suele poder cambiar también el verificador); llave privada en un archivo montado o en un volumen generado automáticamente (este vive junto a los respaldos y se pierde con `docker compose down -v`).
- **Justificación (Ricardo):** respaldos, porque usábamos sha256 y si se alteraba se podría recalcular el hash. En secretos de compose, porque así la llave no aparece en las variables y queda fuera del repo.
- **Cambio (1 dic, Ricardo y alex):** cada PC con su propia llave. Alternativas: una sola llave (habría que compartir la privada por un canal seguro y, si se filtra, cambiarla en todas las PCs); reemplazar la `.pub` del repo por otra (los respaldos ya firmados dejarían de verificarse). Se eligió que ninguna privada salga de su PC; el costo es que un respaldo solo se verifica con la `.pub` de la PC que lo hizo.

### D17. VPN del nodo remoto (#27)
- **Contexto:** D7 pide una laptop remota por VPN y Seguridad d.2 pide acceso a los nodos remotos por túnel o VPN. La Mac (nodo local) y la Fedora (nodo remoto) van a estar en casas distintas, sin IP pública. La red de la escuela bloquea UDP y aísla a los equipos entre sí, así que, por indicación del profesor, la VPN se muestra en video.
- **Alternativas:** WireGuard a mano (un extremo tiene que ser alcanzable por UDP: redirigir un puerto en el router y no estar detrás de CGNAT); OpenVPN (el mismo problema, más una PKI que mantener); túnel SSH (el mismo problema, y Patroni y etcd necesitan varios puertos en los dos sentidos); ZeroTier (atraviesa NAT, pero usa un protocolo propio, depende sobre todo de UDP y su instalador oficial es `curl | bash`); NetBird (parecido a Tailscale). Dentro de Tailscale: una cuenta compartida del equipo (varias personas con la misma contraseña y registros que no distinguen quién conectó cada equipo) y "compartir un dispositivo" entre tailnets (el equipo compartido no puede iniciar conexiones, y Patroni necesita los dos sentidos).
- **Justificación (borrador):** Tailscale atraviesa el NAT sin abrir puertos y, si no puede conectar directo, pasa por un relay en el puerto 443, que también va cifrado de punta a punta. El túnel es WireGuard, así que el cifrado es estándar y fácil de explicar. Cada integrante entra con su cuenta, y el registro de Tailscale muestra quién conectó cada equipo.
- **Instalación:** Fedora desde el repositorio oficial `pkgs.tailscale.com` con firma GPG (huella `2596A99EAAB33821893C0A79458CA832957F5868`, Tailscale Inc.); el usuario quedó como operador, así que `tailscale up`/`down` no necesitan sudo. Mac con la app oficial.
- **Pendiente:** cambiar `10.8.0.0/24` en `pg_hba` (`infra/postgres/pg_hba.conf`, `infra/postgres/patroni_seguridad.yml`, `db/patroni/entrypoint.sh`); zona de firewalld para `tailscale0`; ACL de la tailnet; publicar HAProxy solo en la IP de la VPN (#43); agregar la dependencia de un tercero al análisis de riesgos (d.1).
- **Evidencia:** `evidencias/vpn/2026-11-30_tailscale_fedora_mac.txt` (`tailscale status`, `tailscale ping` directo por la LAN sin relay y `ping` 5/5 sin pérdida).

### D18. Nodo remoto por la VPN (#27)
- **Decisión:** réplicas `pg-a3` (fragmento A) y `pg-b3` (fragmento B) en la laptop Fedora, unidas por Tailscale (D17) al clúster de la Mac, con `nofailover` y `nosync`. Cada nodo se anuncia con la IP de la VPN de su computadora y un puerto propio; los certificados llevan esa IP en el SAN (la replicación sigue con `verify-full`). etcd con TLS mutuo, publicado solo en la IP de la VPN de la Mac. Replicación por la VPN solo desde la IP de Fedora (`/32`); se quitó la regla `10.8.0.0/24`, que era de la VPN que no se usó. Lo de la VPN va en `db/docker-compose.vpn.yml`, encima de `docker-compose.yml`, solo en la Mac y la Fedora (`pg-a3`/`pg-b3` con el perfil `remoto`).
- **Alternativas:** solo un fragmento (A o B) en Fedora; réplica que puede ser síncrona o promovida; nombres `pg-xN` con `extra_hosts` y puertos de escucha distintos; red overlay de Docker Swarm sobre Tailscale; etcd sin TLS o con un segundo miembro en Fedora (con 2 miembros, si cae cualquiera se pierde el quórum); toda la subred de Tailscale (`100.64.0.0/10`) en `pg_hba`; un compose aparte para Fedora.
- **Justificación (Ricardo):** ambos fragmentos, para que los dos tengan copia fuera de la Mac. `nofailover` porque el único etcd vive en la Mac: si la Mac cae, Fedora no tendría quórum para promoverse, y si cae solo un contenedor, no queremos que el primario quede del otro lado de la VPN. `nosync` para que, con el modo síncrono estricto, la latencia de la VPN no frene las escrituras. La forma de conectar los nodos (IPs de la VPN en lugar de Swarm) la propuso la IA a petición mía, por tener menos piezas que puedan fallar antes de la entrega y ser más fácil de explicar; la acepté. etcd con TLS porque sin él cualquiera en la tailnet podría cambiar quién es el primario. `/32` porque solo Fedora replica por la VPN. Al principio elegí el mismo compose para tener un solo archivo; en la revisión del #51 se vio que así la base exigía `SIGAF_IP_MAC` y `SIGAF_IP_FEDORA` y no levantaba sin Tailscale para el resto del equipo, y se pasó a un archivo aparte.
- **Contras aceptados:** si la VPN está apagada al arrancar, los contenedores que publican en la IP de la VPN (nodos y etcd) no levantan; si cambia la IP de Tailscale hay que cambiar el `.env` y regenerar los certificados; Fedora necesita una copia completa del `db/.env`, porque el compose pide todas las variables; `haproxy.cfg` y `haproxy.vpn.cfg` son copias que hay que mantener iguales salvo pg-a3/pg-b3. Una réplica `nofailover` + `nosync` puede ir un poco atrás del primario.
- **Hallazgo al probarlo (2026-11-30):** en la Mac, PostgreSQL ve todas las conexiones con origen `192.168.77.1` (la puerta de enlace de Docker Desktop), también las de Fedora. La regla `/32` nunca coincide ahí: la replicación entra por `192.168.0.0/16`. Lo que limita hoy quién llega es que los puertos 6432-6435 y 2379 solo se publican en la IP de la VPN de la Mac, más TLS y SCRAM: cualquier equipo de la tailnet con la contraseña del replicador podría conectarse. Pendiente de decisión: dejarlo documentado así, ACLs de Tailscale, certificado de cliente para replicar o firewall `pf` en la Mac.
- **Filtro por la VPN: ACLs de Tailscale.** La política y su evidencia se guardan fuera del repo, porque traen las IPs de la tailnet y el repo es público (D15); en el reporte van como capturas. Solo Fedora llega a la Mac (6432-6435 y 2379) y solo la Mac llega a Fedora (5432-5433, 8008-8009 y 22); lo demás se bloquea entre equipos de la tailnet, y la política trae `tests` que Tailscale revisa al guardarla. La propuso la IA a petición mía y la acepté: filtra por equipo antes de llegar a Docker (no depende de la IP que vea PostgreSQL), no toca el clúster y se revierte en un minuto. Alternativas descartadas: solo documentarlo (el hueco sigue), certificado de cliente (más fuerte, pero si falla cae toda la replicación a días de la entrega) y `pf` (Docker Desktop se lo puede saltar). Contras: vive en la consola de Tailscale, fuera del repo; otros equipos de la tailnet ya no llegan a la Mac ni a Fedora; sin ICMP no hay `ping` entre ellas. Evidencia (fuera del repo): antes, desde Fedora, abrían 6432, 6435, 2379 y el 5432 de HAProxy; después solo 6432, 6435 y 2379, y las réplicas siguen en `streaming`.
- **Aclaración (2026-12-01):** desde D19 la regla que deja pasar a Fedora en la Mac es la de `192.168.77.0/24` (el hallazgo de arriba dice `192.168.0.0/16` porque es anterior a D19). Las conexiones de Fedora llegan con origen `192.168.77.1`, la puerta de enlace de la red de Docker, porque Docker Desktop reenvía el puerto publicado. Por eso la regla con la IP de Tailscale de Fedora (`${SIGAF_IP_FEDORA}/32`, `HBA_VPN` en `db/patroni/entrypoint.sh`) no es la que la deja pasar, y una regla nueva con esa IP (por ejemplo, para `sigaf_rewind`, #64) tampoco serviría. `pg_hba` no distingue a Fedora de cualquier cliente que llegue por esos puertos: lo que de verdad limita el acceso por la VPN es que los puertos 6432-6435 solo escuchan en la IP de Tailscale de la Mac, más la ACL de Tailscale (punto anterior).
- **REST de Patroni en la Fedora (8008/8009) sin autenticación: riesgo aceptado (Ricardo).** Con las ACLs de Tailscale solo la Mac llega a él (lo usan los checks de HAProxy). Alternativas: `restapi.authentication` (un secreto más en los dos `.env` y reiniciar todos los nodos) o el REST con TLS (HAProxy tendría que revisar por HTTPS). Contra: desde la Mac, o quien la controle, se puede pedir `POST /restart` o `/reload` a las réplicas remotas sin contraseña.

### D19. Puertos de PostgreSQL y red de `pg_hba` (#43, parte 2)
- **Decisión:** HAProxy publica 5432-5435 solo en `127.0.0.1`; `db/docker-compose.vpn.yml` los publica además en la IP de la Mac en la VPN. `pg_hba` acepta replicación y respaldos solo desde la red de Docker del compose (`192.168.77.0/24`, antes `192.168.0.0/16`). La zona FedoraWorkstation de la laptop Fedora (abre 1025-65535 en la LAN) se deja como está y se documenta como riesgo.
- **Alternativas:** HAProxy solo en `127.0.0.1` y nada por la VPN (superficie mínima, pero no es lo que pedía el issue); solo en la IP de la VPN (rompe `localhost:5432`, que usan los scripts de `datos/`); dejar `192.168.0.0/16` en `pg_hba`; quitar el rango de la zona FedoraWorkstation o pasar `wlo1` a la zona `public`.
- **Justificación (Ricardo):** `127.0.0.1` cierra la LAN para todo el equipo sin romper los scripts de `datos/` ni la API y el ETL, que entran por la red de Docker; la IP de la VPN queda para el nodo remoto, como pedía el issue. `192.168.77.0/24` porque `192.168.0.0/16` también cubría la LAN de la escuela o la casa (`192.168.100.0/24` en la prueba). FedoraWorkstation se deja porque Docker publica por fuera de firewalld y cerrar el rango puede romper servicios de escritorio.
- **Contras aceptados:** si la VPN está apagada al arrancar, HAProxy no levanta en la Mac. Hoy la ACL de Tailscale no deja llegar a nadie a 5432-5435 por la VPN, así que ese bind no se usa mientras no cambie la ACL. Alguien del equipo con otra subred en su Docker tendría que ajustar `pg_hba`. En la Fedora, cualquier programa que escuche en 1025-65535 queda visible en la LAN.
- **Aclaración (2026-12-01):** «solo desde la red de Docker» no deja fuera a Fedora. En la Mac, sus conexiones por la VPN llegan con origen `192.168.77.1` (la puerta de enlace de esa red, porque Docker Desktop reenvía el puerto publicado), así que entran por la misma regla `192.168.77.0/24` que los contenedores locales (ver D18). `pg_hba` limita la red de origen, no el equipo: quién llega por la VPN lo deciden los puertos 6432-6435, publicados solo en la IP de Tailscale de la Mac, y la ACL de Tailscale.
- **Hallazgos que se documentan sin cambio:** el receptor de AirPlay de macOS sigue en el 7000 de la LAN de la Mac (no es SIGAF, ver #44). El sshd de la Fedora ya solo responde por la VPN (zona `sigaf-vpn` de firewalld, solo ssh; a FedoraWorkstation se le quitó ssh).

### D20. Un fragmento completo por máquina (#27)
- **Decisión de Ricardo, con apoyo de la IA:** la IA presentó las opciones con pros y contras y una recomendación; las revisé y las acepté porque me convencieron.
- **Contexto:** con D18 todo el clúster dependía del etcd de la Mac: si caía la Mac o la VPN, la Fedora no podía hacer nada, y sus réplicas `nofailover` solo servían de respaldo. D20 deja que cada máquina siga sola con su fragmento.
- **Decisión:**
  - **Topología:** Mac = A (`pg-a1` primario + `pg-a2` síncrona) + `pg-b-copia`; Fedora = B (`pg-b1` + `pg-b2`) + `pg-a-copia`. Cada máquina tiene su propio etcd, que no se publica. Las copias son *standby clusters* de Patroni (`Standby Leader`): replican por la VPN a través del HAProxy de la otra máquina, con slot permanente (`copia_a`/`copia_b`) y `max_slot_wal_keep_size = 2GB`, y nunca se promueven solas.
  - **Migración de B:** B se creó en la Fedora como standby de B de la Mac y se promovió (mismo `system identifier`, cero pérdida; los conteos son iguales a la línea base).
  - **Escrituras:** siempre CP. `synchronous_mode_strict` con la réplica síncrona en la misma máquina. Si un fragmento no responde, escribir en él da 503 `fragmento_no_disponible`: nunca se escribe en la copia ni se encola.
  - **Lecturas:** si el fragmento no responde en `SIGAF_DB_TIMEOUT` (3 s), se lee de la copia. La respuesta lleva `X-SIGAF-Origen: copia`, `X-SIGAF-Fragmento-Copia`, `X-SIGAF-Replicado-Hasta` (último commit aplicado) y `X-SIGAF-Ultimo-Contacto` (último mensaje del primario), y la app muestra el aviso. Si el dato no está en la copia, 503 `dato_no_en_copia`, no 404.
  - **Lectura o escritura** se decide por el método HTTP (GET/HEAD = lectura); las búsquedas del enrutador en los dos fragmentos (login, ubicar alumno o grupo) siempre son lecturas.
  - **Datos compartidos:** login, catálogos y bitácora de acceso van al fragmento local. Las escrituras en los dos fragmentos (2PC, #62) son todo o nada.
  - **Dónde corre cada cosa:** la API corre en las dos máquinas; MongoDB y los respaldos, solo en la Mac.
  - **Puertos:** los de HAProxy son iguales en las dos máquinas (5432-5437; ver `db/README.md`).
  - **Compose:** `docker-compose.yml` no cambia; cada máquina usa su capa (`docker-compose.mac.yml` / `docker-compose.fedora.yml`).
  - **Certificados:** una sola CA, en la Mac; `certificados_fedora.sh` firma los de la Fedora y se los pasa sin `ca.key`.
  - **ACL de Tailscale:** Fedora → Mac solo 5432-5433 (A primario y réplica, por HAProxy); Mac → Fedora solo 5434-5435 (B) y 22. Se quitaron los puertos de D18 (6432-6435, 2379, 8008-8009). La política y sus `tests` se guardan fuera del repo (traen las IPs de la tailnet).
- **Alternativas:**
  - Un solo etcd en la Mac (como D18): si cae la Mac o la VPN, la Fedora no puede elegir primario.
  - etcd de 3 miembros repartido: con 2 máquinas, una siempre tiene la mayoría, así que la otra no puede seguir sola.
  - Replicación lógica para las copias: más piezas, y la copia no sería idéntica.
  - Réplica síncrona en la otra máquina: la VPN frenaría cada escritura y un corte detendría el fragmento.
  - Durante el corte, escribir en la copia o encolar las escrituras: dos versiones del mismo dato, lo contrario de CP.
  - Responder 404 cuando el dato no está en la copia: miente, porque el dato podría existir.
  - Un compose aparte por máquina, en lugar de capas: duplica todo lo común.
  - Firmar los certificados de la Fedora con una CA propia: los dos lados tendrían que confiar en dos CAs.
- **Justificación (Ricardo):** Con D18 todo dependía del etcd y del clúster de la Mac: si caía la Mac o la VPN, la Fedora no servía para nada. Con un fragmento completo por máquina, cada una sigue sola con lo suyo. Las escrituras se quedan CP porque una calificación no puede tener dos valores (D4/D5). Las lecturas sí pueden venir de la copia, marcadas con la hora, porque ver un dato un poco atrasado es mejor que una pantalla vacía. Lo que no está en la copia da 503 y no 404, para no decir que algo no existe cuando solo no lo podemos ver. (Redacción propuesta por la IA a petición mía; la acepté.)
- **Contras y riesgos aceptados:**
  - Durante un corte, las lecturas del otro fragmento pueden estar atrasadas; por eso van marcadas con la hora.
  - Si una copia está desconectada mucho tiempo y su slot pasa de 2 GB, el slot se invalida y hay que recrear la copia.
  - El log de la copia muestra `pg_hba.conf rejects connection ... user "postgres"`: Patroni revisa el timeline del otro lado como `postgres` y `pg_hba` no lo deja entrar desde la VPN. No afecta a la replicación. Lo resuelve el #64 (Alex: `authentication.rewind` y `pg_hba`, en un PR aparte).
  - Si una API se pierde para siempre, sus transacciones 2PC preparadas se quedan hasta resolverlas a mano (ver `db/README.md`), porque cada API solo recupera las suyas.
  - La REST de Patroni ya no cruza la VPN (HAProxy revisa el fragmento remoto solo por TCP) y la ACL ya no deja pasar 8008/8009, así que desaparece el riesgo de D18 sobre ellos.
  - En la Fedora, firewalld no filtra los puertos que publica Docker; lo que filtra es que HAProxy solo escucha en `127.0.0.1` y en la IP de la VPN, más las ACLs de Tailscale. Se documenta, sin cambio (ver D19).
  - MongoDB solo corre en la Mac: si cae la Mac, la Fedora no tiene mensajes ni archivos.
- **2PC con dos APIs (propuesta de la IA, aceptada por Ric):**
  - **Cómo estaba:** el coordinador no guardaba registro (no vivía en Mongo); decidía con "si A ya no la tiene preparada, A confirmó". Si la VPN se cortaba justo después del PREPARE de B, la API revertía A, B quedaba preparada y al recuperar se confirmaba en B: un cambio a medias.
  - **Decisión:** el gid se registra en `sigaf.decision_2pc` de A dentro de la transacción de A (`db/14`); la fila existe si y solo si A confirmó, y `recuperar_2pc` decide con ella. El gid lleva `SIGAF_API_ID` (`mac` / `fedora`) y cada API solo recupera las suyas, al arrancar y cada minuto; si un fragmento no responde, no toca nada.
  - **Alternativas:** un registro local de cada API en un volumen (si se pierde el volumen se pierde la decisión, y la otra API no lo ve); dejarlo como estaba y aceptarlo como riesgo (queda abierto justo el caso a evitar); recuperar solo al arrancar (las filas de `usuario` quedan bloqueadas hasta reiniciar la API).
  - **Por qué:** es la única que cierra el caso en todas las combinaciones, funciona igual desde las dos APIs porque las dos ven A, y no agrega servicios.
- **Timeouts:** conexión 3 s (`SIGAF_DB_TIMEOUT`); `keepalives` y `tcp_user_timeout` de 10 s, para que un corte a media transacción (incluso en el PREPARE) dé 503 y no se cuelgue; `statement_timeout` de 10 s (`SIGAF_DB_STATEMENT_TIMEOUT`, 503 al vencer). Antes de COMMIT y PREPARE el `statement_timeout` se pone en 0: si se venciera mientras se espera a la réplica síncrona, PostgreSQL cancela la espera, deja el commit solo en el primario y la API lo ve como éxito, lo que rompe CP. Si se corta la conexión justo al confirmar A: 503 `confirmacion_pendiente` y la recuperación lo deja igual en A y B.
- **Hallazgos al probarlo:**
  - Tras un failover en A, la copia de la Fedora se quedó en el timeline viejo, con su receptor de WAL colgado a media conexión. Se corrigió con `PGCONNECT_TIMEOUT=10` en los nodos.
  - Repetida la prueba, la copia siguió al primario nuevo en segundos. Failover: A en 18 s, B en 19 s, sin pérdida.
  - Partición de la VPN de 90 s (`prueba_particion_vpn.sh`): cada máquina siguió escribiendo su fragmento, la API respondió como se esperaba (copia / 503 / 503) y al volver las dos copias tenían todo.
  - Fedora apagada por completo: A siguió escribiendo, la copia de B no se promovió y la API de la Mac respondió copia / 503 / 503. Al prenderla, todo levantó solo y la copia de B se puso al día.
  - 2PC: altas desde las dos APIs en A y B; tres transacciones preparadas a mano en B se resolvieron solas en menos de 80 s (la de la Mac sin fila se revirtió, la que tenía fila se confirmó, la de la Fedora solo la tocó la API de la Fedora); con la VPN cortada, un alta desde cada API dio 503 en 3-4 s y no quedó nada en A ni en B.
- **Evidencia:** fuera del repo, porque trae IPs de la tailnet (D15).

### D14 (segunda parte). HTTPS de la API
- **Alternativas:** Let's Encrypt (necesita dominio y puerto 80 públicos); túnel tipo Cloudflare/ngrok (certificado público, pero la demo dependería de internet y de un tercero); certificado autofirmado sin CA (habría que aceptar "cualquier certificado" en la app, que es justo lo que HTTPS debe evitar); TLS directo en uvicorn (la API tendría la llave del certificado y habría que reconstruir su imagen para cambiarlo).
- **Justificación (borrador, Salvador):** ver `docs/https_api.md`. Usamos la CA que ya firmaba los certificados de PostgreSQL; la app confía en esa CA y no en un certificado en particular, así que si cambia la IP solo se vuelve a firmar el certificado y la app no se recompila. El HAProxy es otro contenedor, separado del de la base, para que un error en uno no tumbe al otro.

