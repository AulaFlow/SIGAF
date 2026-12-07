# Marco legal y protección de datos personales — SIGAF

Lineamientos IV-d: marco legal que aplica a los datos que maneja SIGAF y cómo lo atienden
los controles del sistema. Responsable: **Salvador**.

> La IA levantó los hechos, buscó las fuentes y propuso valores; Salvador los revisó y aceptó (ver bitácora).

## 1. Qué ley aplica

### 1.1 LFPDPPP 2025

- El **20 de marzo de 2025** se publicó en el DOF una **nueva** Ley Federal de Protección de
  Datos Personales en Posesión de los Particulares (LFPDPPP), que entró en vigor al día
  siguiente y **abrogó la de 2010**. El mismo día se publicó también una nueva Ley General
  de Protección de Datos Personales en Posesión de Sujetos Obligados (LGPDPPSO).
- **Desapareció el INAI.** La autoridad de datos personales para los particulares pasó a la
  **Secretaría Anticorrupción y Buen Gobierno**. Ya no se le puede atribuir al INAI ninguna
  función (ni en el aviso de privacidad ni en la defensa).
- Lo que se mantiene de la ley de 2010, en esencia: los **principios** (licitud, finalidad,
  lealtad, consentimiento, calidad, proporcionalidad, información y responsabilidad), los
  **deberes de seguridad y confidencialidad**, el **aviso de privacidad** y los **derechos
  ARCO**.
- **Reglamento:** la ley define "Reglamento" (art. 2, fr. XIII) y lo remite en varios
  artículos (por ejemplo, 49 y 55), pero sus transitorios **no dicen** si el de 2011 sigue
  aplicando ni fijan plazo para uno nuevo. No se encontró un reglamento nuevo publicado.
  ⚠️ **No encontrado:** si el Reglamento de 2011 sigue aplicando; confirmar con la Secretaría.
- **Consentimiento:** por regla general basta el **tácito**: se pone el aviso a disposición y
  la persona no se opone (art. 7). Los datos financieros o patrimoniales piden consentimiento
  **expreso** (art. 7) y los **sensibles**, expreso **y por escrito** (art. 8).
- **Aviso de privacidad:** siguen las modalidades **integral** y **simplificada**; por medios
  electrónicos se da el simplificado con la liga al integral (art. 16, fr. II).

### 1.2 ¿Particular o sujeto obligado?

Depende de **quién opera** SIGAF, no del software:

| Si SIGAF lo opera… | Ley que aplica | Autoridad |
|---|---|---|
| Una escuela o universidad **privada** | LFPDPPP 2025 | Secretaría Anticorrupción y Buen Gobierno |
| Una universidad o escuela **pública** (federal) | LGPDPPSO 2025 | Secretaría Anticorrupción y Buen Gobierno (LGPDPPSO art. 3, fr. XXVI, y art. 81). ⚠️ **No encontrado** para una universidad autónoma por ley: la LGPDPPSO no menciona universidades |
| Una universidad pública **estatal** | Ley de datos personales del estado (armonizada con la LGPDPPSO) | La contraloría interna u homólogo del estado (LGPDPPSO art. 3, fr. II); mientras el estado no armonice su ley, sigue operando su organismo garante (transitorio Décimo Noveno) |

Los centros académicos del reparto (D6: CCB, CCSH, CCA, CCEA, CCS, CCDC) son de una
institución **ficticia**, y todos los datos del repositorio son **sintéticos** (D15). El
proyecto no trata datos reales de nadie hoy; este documento describe lo que haría falta
para hacerlo.

**Decisión de Salvador:** para el proyecto se supone que el responsable es una **institución
privada** (LFPDPPP 2025), porque la institución es ficticia (D6) y todo el documento ya está
escrito sobre la LFPDPPP.

## 2. Qué datos personales trata SIGAF

| Dato | Dónde | Cómo se guarda | ¿Sensible? |
|---|---|---|---|
| Nombre y apellidos del alumno | `alumno_datos_personales` | Cifrados AES-256 con pgcrypto (`db/05_seguridad.sql`, `fn_cifrar`) | No |
| Matrícula | `alumno.matricula` | **No se guarda**: solo su seudónimo HMAC-SHA256 con llave secreta (`fn_seudonimizar`) | No |
| Correo | `usuario.correo` | En claro (se necesita para el login) | No |
| Contraseña | `usuario.hash_contrasena` | bcrypt; la contraseña no se guarda | No |
| Datos académicos: calificaciones, asistencias, entregas, exámenes, situación académica | `calificacion`, `asistencia`, `entrega`, `intento_examen`, vistas | En claro, ligados al `alumno_id` (seudónimo interno) | No (se tratan como confidenciales, D10) |
| Mensajes entre alumnos y profesores | `mensaje` | En claro | Pueden serlo: es texto libre (B8) |
| IP de cada intento de login | `bitacora_acceso.ip` | En claro, sin plazo de borrado | No |
| Datos de profesores (nombre, correo) | `profesor`, `usuario` | En claro: `profesor.nombre` y `apellidos` son `VARCHAR` (`db/01_tablas.sql`); solo se cifran los del alumno | No |
| Analítica | MongoDB | El ETL (`sigaf_etl`) **no** lee usuarios, contraseñas, datos personales, mensajes ni bitácoras (`db/05_seguridad.sql`, 3.3) | — |

**Datos académicos.** La calificación de una persona identificada es dato personal aunque no
sea sensible: su divulgación puede dañar la reputación o las oportunidades del alumno. Por
eso D10 los trata como el activo principal a proteger junto con los datos personales.

**Valoración de Salvador:** el riesgo de datos sensibles está en el **texto libre** (mensajes
y `retroalimentacion` de entregas y exámenes), no en la asistencia: `asistencia.estado` solo
admite `presente`, `falta`, `retardo` o `justificada`, sin motivo. El aviso de privacidad pide no
escribir datos de salud u otros sensibles en esos campos.

### 2.1 Datos de menores de edad

- SIGAF maneja **semestres y carreras** (`alumno.semestre` 1 a 12), así que el usuario típico
  es universitario y mayor de edad. Pero un alumno de primer semestre puede tener **17 años**.
- **Hecho técnico:** SIGAF **no guarda la fecha de nacimiento**, así que hoy **no puede saber**
  si un alumno es menor de edad.
- Lo que dice el marco (verificado, ver Fuentes):
  - La LFPDPPP **no tiene reglas sobre menores**. Solo dice que los derechos ARCO los ejerce la
    persona titular "o su representante legal" (arts. 21 y 27), y para lo que no prevé remite
    al Código Nacional de Procedimientos Civiles y Familiares (art. 4).
    ⚠️ **No encontrado** en la ley: quién da el consentimiento por un menor.
  - La **Ley General de los Derechos de Niñas, Niños y Adolescentes** (LGDNNA), capítulo
    Décimo Séptimo "Del Derecho a la Intimidad": tienen derecho a la intimidad y a la
    protección de sus datos personales (art. 76). El **interés superior de la niñez** es
    principio rector (art. 6, fr. I).
  - Son adolescentes las personas de 12 a menos de 18 años y, si hay duda de si alguien es
    mayor de 18, **se presume que es adolescente** (LGDNNA art. 5).
- Qué cambiaría en SIGAF si se aceptan menores: aviso de privacidad dirigido también al padre,
  madre o tutor; consentimiento de ellos donde haga falta; los derechos ARCO los ejerce el
  representante; y más cuidado con los mensajes entre profesores y alumnos menores.

**Decisión de Salvador:** ¿SIGAF acepta menores? Opciones: (a) no, y el aviso lo dice;
(b) sí, con consentimiento del tutor capturado en la inscripción (habría que agregar fecha de
nacimiento o una casilla "es menor", lo que es **más** dato personal); (c) se deja fuera del
alcance del proyecto y se documenta como límite. Elegida: **(a)**: SIGAF no acepta menores y el
aviso lo dice, porque SIGAF no guarda la edad y, si hay duda de si alguien es mayor de 18, la
LGDNNA (art. 5) presume que es adolescente.

## 3. Aviso de privacidad

**Hecho técnico:** SIGAF **no tiene** aviso de privacidad hoy: la app no lo muestra ni en el
login ni en la primera sesión, y la API no registra que el usuario lo haya visto.

Lo que debe decir el aviso (LFPDPPP art. 15, fr. I a VI; verificado). La fracción IV de la ley es
"las opciones y medios para limitar el uso o divulgación"; las transferencias (punto 4) no
aparecen en el art. 15 y se dejan como información adicional:

1. Identidad y domicilio del **responsable** (la institución, no el equipo de SIGAF).
2. **Datos** que se tratan (tabla de la sección 2) y si hay sensibles.
3. **Finalidades**, separando las necesarias para la relación (gestión académica,
   calificaciones, asistencia, mensajería escolar) de las que no lo son (estadísticas
   agregadas en MongoDB, aunque no lleven datos personales, conviene declararlas).
4. **Transferencias:** no hay. Los servidores son del equipo; Tailscale (D17) no es encargado
   porque no ve el contenido (WireGuard cifra de extremo a extremo), y el CDN de `/docs` ya no
   se publica (opción A del escaneo ZAP).
5. **Medios para ejercer los derechos ARCO** y para revocar el consentimiento.
6. Cómo se avisará de **cambios** al aviso.

Propuesta técnica (no implementada):

- Pantalla de aviso **simplificado** en la app antes del primer login, con enlace al integral.
- Columna `usuario.aviso_aceptado_en TIMESTAMPTZ` y versión del aviso, para demostrar que se
  informó (principio de responsabilidad).

**Decisión de Salvador:** solo se entrega el texto del aviso; la pantalla en la app queda como
brecha B1, porque implementarla toca Flutter y la base a días de la defensa.

**Texto del aviso simplificado:**

> [Institución], con domicilio en [domicilio de la institución], trata tu nombre, correo,
> matrícula seudonimizada y datos académicos para la gestión escolar: calificaciones,
> asistencia, entregas y mensajería con tus profesores. Con datos sin nombre se hacen
> estadísticas. No se transfieren a terceros. SIGAF no está dirigido a menores de 18 años.
> Para limitar el uso o la divulgación de tus datos, escribe a [medio]. Consulta el aviso
> integral y cómo ejercer tus derechos ARCO en [medio].

Cubre lo que pide el art. 16, fr. II para medios electrónicos: identidad y domicilio (art. 15,
fr. I), datos (fr. II), finalidades (fr. III), opciones para limitar el uso o divulgación
(fr. IV) y el sitio del aviso integral.

## 4. Derechos ARCO

Acceso, Rectificación, Cancelación y Oposición. La ley obliga a comunicar la respuesta en un
máximo de **20 días** desde que se recibe la solicitud y, si procede, a hacerla efectiva en los
**15 días** siguientes; los dos plazos se pueden ampliar una vez por un periodo igual (art. 31).
Los días son **hábiles** (art. 2, fr. VIII). El ejercicio es gratuito, salvo costos de
reproducción o envío (art. 34). Hace falta un medio para recibir las solicitudes. Qué permite
SIGAF hoy:

| Derecho | Qué hay en SIGAF | Qué falta |
|---|---|---|
| **Acceso** | El alumno ve sus datos personales (`GET /alumno/datos` → `fn_mis_datos()`, que toma el `alumno_id` del token, nunca de la petición), su boleta, asistencias, entregas, exámenes y situación académica. | No ve su **bitácora de accesos** (IP y fechas de sus logins) ni la bitácora de cambios de sus calificaciones; solo el administrador las lee. No hay "descargar todos mis datos". |
| **Rectificación** | El administrador corrige nombre, apellidos, correo y semestre (`PATCH /admin/alumnos/{id}`); el nombre se vuelve a cifrar (`sp_guardar_datos_personales`). Las calificaciones las corrige el profesor y cada cambio queda en `bitacora_calificacion`. | El alumno no puede pedirla desde la app; se haría por fuera (correo o ventanilla). |
| **Cancelación** | **No hay borrado.** La API no tiene permiso `DELETE` en ninguna tabla (`db/05_seguridad.sql`, 3.2); la baja es `activo = false`. | Un procedimiento de cancelación (bloqueo y luego supresión o anonimización), solo para `sigaf_admin`. Además, los respaldos conservan los datos hasta **7 días** después (`SIGAF_RESPALDO_GUARDAR`) y las bitácoras **sin plazo**. |
| **Oposición** | — | No hay finalidades opcionales que se puedan apagar (ver sección 3, punto 3). |

**Tensión a resolver:** cancelar choca con la obligación de conservar el historial académico
(un kárdex no se puede borrar mientras la institución deba conservarlo) y con la bitácora
de calificaciones, que existe para que nadie pueda alterar una calificación sin dejar rastro.
La ley prevé que la cancelación no procede cuando hay una obligación legal de conservar; en
ese caso se **bloquea** el dato durante el plazo y después se suprime.

**Decisión de Salvador:** (a) las calificaciones se conservan mientras la institución deba
conservar el historial académico; (b) la IP de `bitacora_acceso` se conserva **12 meses** y
después se pone en `NULL`; (c) **solo se documenta** el procedimiento manual: ni el admin puede
alterar `bitacora_acceso` (`db/pruebas_seguridad.sql`, S10), así que anonimizar la IP exige
`postgres`.

## 5. Cómo SIGAF atiende el deber de seguridad

La ley pide medidas de seguridad **administrativas, físicas y técnicas** proporcionales al
riesgo, y avisar a los titulares si hay una vulneración que los afecte de forma significativa.
Lo técnico que ya hay, con su evidencia:

### 5.1 Roles y mínimo privilegio (D10, D12)

- **En la base** (`db/05_seguridad.sql`, `db/09_bitacora_acceso.sql`):
  - `PUBLIC` no tiene nada en el esquema `sigaf`.
  - `sigaf_api`: lee y escribe lo operativo, **no** lee `alumno_datos_personales` (solo por
    funciones `SECURITY DEFINER` que devuelven lo justo), **no** borra, **no** escribe en las
    bitácoras salvo insertar en `bitacora_acceso`.
  - `sigaf_etl`: solo lectura de lo académico, sin nombres, sin llaves.
  - `sigaf_respaldo`: solo `pg_read_all_data` y sesión de solo lectura.
  - `sigaf_admin`: todo, incluido descifrar datos personales.
- **En la API** (`api/app/rutas/`): tres roles de aplicación (`alumno`, `profesor`,
  `administrador`) con rutas separadas. El profesor solo ve nombres de alumnos de **sus**
  grupos activos (`fn_alumnos_de_profesor`); el alumno solo los suyos (`fn_mis_datos`).
- **Relación con la ley:** proporcionalidad y confidencialidad (cada quien ve solo lo que
  necesita para su función).
- **Prueba:** `db/pruebas_seguridad.sql`.

### 5.2 Cifrado y seudonimización (D3, D10)

- Nombre y apellidos cifrados con AES-256; matrícula reemplazada por HMAC-SHA256. Las llaves
  (`SIGAF_LLAVE_DATOS` y la de seudónimo) viven en `db/.env`, fuera del repo y fuera de la base.
- **Relación con la ley:** si se filtra una copia de la base sin las llaves, los nombres y
  matrículas no se pueden leer; reduce el daño de una vulneración.

### 5.3 Bitácoras

- **`bitacora_acceso`** (`db/09`): cada intento de login, bueno o malo, con motivo, IP y hora.
  No guarda contraseña ni el correo tecleado. La API solo inserta (sin `SELECT`); el admin solo
  lee. Si no se puede anotar, **no hay sesión** (decisión del 26 nov).
- **`bitacora_calificacion`** (`db/01`, trigger en `db/03`): cada alta, cambio o baja de una
  calificación con valor anterior y nuevo. La escribe un trigger `SECURITY DEFINER`; la API no
  la puede tocar.
- **Relación con la ley:** principio de responsabilidad (poder demostrar qué pasó) y detección
  de vulneraciones.
- **Límite (hecho técnico):** hoy `bitacora_calificacion.usuario_bd` guarda **`postgres`**: el
  trigger es `SECURITY DEFINER` y ahí `current_user` es el dueño de la función. Con el PR
  AulaFlow/SIGAF#86 (`fix/reglas-academicas`) pasa a `session_user` (`sigaf_api_svc`) y se
  agregan `bitacora_calificacion_entrega` (cambios de calificación de entregas y de exámenes
  de archivo) y la operación `V` (validación de la final). Aun así no guarda el profesor de la app.
- **Decisión de Salvador:** se acepta y se documenta. El profesor se deduce del grupo: solo el
  profesor del grupo puede cambiar calificaciones (el `WHERE` lo exige y el admin no tiene esa
  ruta). Pasar el usuario con `set_config` queda como mejora.

### 5.4 HTTPS y TLS (D14)

- La API sale a la red **solo por HTTPS** (puerto 8443, TLS 1.2/1.3, HAProxy con certificado de
  la CA de SIGAF); el 8000 solo escucha en `127.0.0.1` (`docs/https_api.md`).
- **HSTS** y encabezados de seguridad en `infra/https/haproxy.cfg`; escaneo ZAP sin alertas
  altas, medias ni bajas después del cambio (`docs/seguridad/escaneo_vulnerabilidades.md`).
- TLS obligatorio entre nodos, desde la API (`verify-ca`) y en los respaldos (`verify-full`).
- Entre la Mac y la Fedora, además, todo va por la VPN (D17, D20).
- **Relación con la ley:** confidencialidad en tránsito; las contraseñas y los tokens nunca
  viajan en claro por la red.
- **Límite:** el tramo HAProxy → `api:8000` va en claro **dentro** de la red de Docker de la
  misma PC (D14).

### 5.5 Respaldos firmados (D13, D16)

- `pg_dump` diario de cada fragmento, con usuario de solo lectura y TLS; archivos con permisos
  600; se guardan los últimos 7 (`docs/monitoreo_respaldos.md`).
- El `.sha256` de cada respaldo se **firma con Ed25519**; la llave privada es un secreto de
  compose fuera del repo y cada PC tiene la suya. **No se restaura** un respaldo cuya firma no
  se verifica (`verificar_respaldo.sh`, `probar_firma.sh`).
- La restauración se prueba en un contenedor **sin red** y se comparan los conteos de las tablas.
- **Relación con la ley:** integridad y disponibilidad de los datos (que no se pierdan ni se
  alteren), parte del deber de seguridad.
- **Límite (hecho técnico):** firmar **no es cifrar**. El `.dump` trae en claro el correo, el
  hash de la contraseña, las calificaciones y los mensajes (los nombres siguen cifrados porque
  así están en la base). Quien saque una copia del volumen `respaldos` los puede leer.

## 6. Brechas encontradas

Resumen de lo que **no** cumple hoy (hechos; la valoración es de Salvador):

| # | Brecha | Sección | Valoración | ¿Se corrige? |
|---|---|---|---|---|
| B1 | No hay aviso de privacidad ni registro de que se mostró | 3 | Alta | No (se entrega el texto) |
| B2 | No se sabe si un alumno es menor de edad | 2.1 | Media | No: el aviso dice que no se aceptan menores |
| B3 | No hay procedimiento de cancelación (ni bloqueo ni supresión) | 4 | Media | No (procedimiento manual) |
| B4 | IP de `bitacora_acceso` sin plazo de conservación | 4 | Baja | No (plazo documentado: 12 meses) |
| B5 | El alumno no ve su bitácora de accesos (acceso incompleto) | 4 | Baja | No |
| B6 | `bitacora_calificacion` no registra qué persona hizo el cambio | 5.3 | Baja | Parcial: `session_user` con el PR #86 |
| B7 | Respaldos firmados pero no cifrados | 5.5 | Alta | No (mejora: cifrar el dump) |
| B8 | Mensajes en claro en la base | 2 | Media | No |
| B9 | No hay procedimiento escrito para avisar a los titulares de una vulneración | 5 | Media | Sí (solo un documento) |
| B10 | Un token seguía sirviendo hasta 60 min después de dar de baja la cuenta (decisión del 26 nov) | — | Baja | **Sí (#102):** cada petición revisa que la cuenta siga activa; si no, 401 |

## 7. Conclusiones

Al revisar el marco legal entendí que cuidar los datos también implica explicar para qué se usan y atender las solicitudes de las personas. Aunque SIGAF no guarda algunos datos directamente, todavía puede relacionar cierta información académica con cada alumno. Por eso, antes de usarlo con datos reales, habría que completar el aviso de privacidad y dejar claro cómo se atenderían las solicitudes de acceso, corrección o cancelación. También sería importante proteger mejor los respaldos y definir cuánto tiempo se conserva la información.

## Fuentes para verificar

Textos leídos el 2026-12-04 (versión vigente de la Cámara de Diputados):

- **LFPDPPP 2025**, última reforma DOF 14-11-2025:
  <https://www.diputados.gob.mx/LeyesBiblio/ref/lfpdppp.htm> (texto en
  <https://www.diputados.gob.mx/LeyesBiblio/doc/LFPDPPP.doc>). Artículos citados: 2 (fr. VIII,
  XIII y XV), 4, 7, 8, 15, 16, 21, 27, 31 y 34. La autoridad es la "Secretaría: Secretaría
  Anticorrupción y Buen Gobierno" (art. 2, fr. XV).
- **LGPDPPSO 2025**, última reforma DOF 14-11-2025:
  <https://www.diputados.gob.mx/LeyesBiblio/pdf/LGPDPPSO.pdf>. Artículos citados: 3 (fr. II y
  XXVI), 81 y transitorio Décimo Noveno.
- **LGDNNA**, última reforma DOF 15-01-2026:
  <https://www.diputados.gob.mx/LeyesBiblio/pdf/LGDNNA.pdf>. Artículos citados: 5, 6 (fr. I) y 76
  (capítulo Décimo Séptimo, "Del Derecho a la Intimidad").
- **Transparencia para el Pueblo** (Secretaría Anticorrupción y Buen Gobierno):
  <https://www.transparencia.gob.mx/transparencia-para-el-pueblo.html>. Es un órgano
  desconcentrado de esa Secretaría, creado el 21 de marzo de 2025 tras la extinción del INAI.
- **DOF, 20 de marzo de 2025** (decreto que expide las dos leyes):
  <https://dof.gob.mx/nota_detalle.php?codigo=5752569&fecha=20%2F03%2F2025>. ⚠️ Liga encontrada en
  la búsqueda, pero no se abrió; los artículos se tomaron del texto vigente de Diputados.
- En el repo: `docs/decisiones.md` (D3, D10, D12–D17, D20 y las del 26 nov),
  `docs/seguridad/analisis_riesgos.md`, `docs/https_api.md`, `docs/monitoreo_respaldos.md`,
  `db/05_seguridad.sql`, `db/09_bitacora_acceso.sql`.
