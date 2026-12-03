# Marco legal y protección de datos personales — SIGAF

Lineamientos IV-d: marco legal que aplica a los datos que maneja SIGAF y cómo lo atienden
los controles del sistema. Responsable: **Salvador**.

> **Estado: borrador.** La IA levantó dos cosas: (1) un **resumen de la ley** como punto de
> partida, y (2) los **hechos técnicos** de lo que SIGAF ya hace (con la ruta del archivo
> que lo demuestra) y de lo que **no** hace. Las referencias a la ley las debe revisar
> Salvador contra el texto publicado en el DOF antes de citarlas: la IA no da números de
> artículo a propósito, porque la ley de 2025 renumeró casi todo y un artículo mal citado
> en la defensa es peor que ninguno. Todo lo marcado con ✍️ lo decide y redacta Salvador:
> qué ley aplica, la valoración de cada brecha y las conclusiones. Quitar este aviso cuando
> esté revisado.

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
- ✍️ Verificar en el DOF: si el Reglamento de 2011 sigue aplicando mientras no salga uno
  nuevo, y qué cambió en el consentimiento (cuándo basta el tácito) y en el aviso de
  privacidad (si siguen existiendo las modalidades integral y simplificada).

### 1.2 ¿Particular o sujeto obligado?

Depende de **quién opera** SIGAF, no del software:

| Si SIGAF lo opera… | Ley que aplica | Autoridad |
|---|---|---|
| Una escuela o universidad **privada** | LFPDPPP 2025 | Secretaría Anticorrupción y Buen Gobierno |
| Una universidad o escuela **pública** (federal) | LGPDPPSO 2025 | ✍️ verificar |
| Una universidad pública **estatal** | Ley de datos personales del estado (armonizada con la LGPDPPSO) | Órgano garante del estado ✍️ verificar si sigue existiendo tras la reforma |

Los centros académicos del reparto (D6: CCB, CCSH, CCA, CCEA, CCS, CCDC) son de una
institución **ficticia**, y todos los datos del repositorio son **sintéticos** (D15). El
proyecto no trata datos reales de nadie hoy; este documento describe lo que haría falta
para hacerlo.

✍️ **Decisión de Salvador:** para el proyecto se supone que el responsable es
___________ (privada → LFPDPPP / pública → LGPDPPSO), porque ___________.

## 2. Qué datos personales trata SIGAF

| Dato | Dónde | Cómo se guarda | ¿Sensible? |
|---|---|---|---|
| Nombre y apellidos del alumno | `alumno_datos_personales` | Cifrados AES-256 con pgcrypto (`db/05_seguridad.sql`, `fn_cifrar`) | No |
| Matrícula | `alumno.matricula` | **No se guarda**: solo su seudónimo HMAC-SHA256 con llave secreta (`fn_seudonimizar`) | No |
| Correo | `usuario.correo` | En claro (se necesita para el login) | No |
| Contraseña | `usuario.hash_contrasena` | bcrypt; la contraseña no se guarda | No |
| Datos académicos: calificaciones, asistencias, entregas, exámenes, situación académica | `calificacion`, `asistencia`, `entrega`, `intento_examen`, vistas | En claro, ligados al `alumno_id` (seudónimo interno) | ✍️ |
| Mensajes entre alumnos y profesores | `mensaje` | En claro | ✍️ (pueden contener cualquier cosa) |
| IP de cada intento de login | `bitacora_acceso.ip` | En claro, sin plazo de borrado | No |
| Datos de profesores (nombre, correo) | `profesor`, `usuario` | ✍️ revisar si el nombre del profesor va cifrado | No |
| Analítica | MongoDB | El ETL (`sigaf_etl`) **no** lee usuarios, contraseñas, datos personales, mensajes ni bitácoras (`db/05_seguridad.sql`, 3.3) | — |

**Datos académicos.** La calificación de una persona identificada es dato personal aunque no
sea sensible: su divulgación puede dañar la reputación o las oportunidades del alumno. Por
eso D10 los trata como el activo principal a proteger junto con los datos personales.

✍️ **Valoración de Salvador:** ¿algún dato académico podría considerarse **sensible**
(por ejemplo, un motivo de inasistencia por salud, o un mensaje que revele salud, religión,
preferencias)? ¿Hay que limitar lo que se escribe en los mensajes o en las observaciones?
___________

### 2.1 Datos de menores de edad

- SIGAF maneja **semestres y carreras** (`alumno.semestre` 1 a 12), así que el usuario típico
  es universitario y mayor de edad. Pero un alumno de primer semestre puede tener **17 años**.
- **Hecho técnico:** SIGAF **no guarda la fecha de nacimiento**, así que hoy **no puede saber**
  si un alumno es menor de edad.
- Lo que dice el marco (resumen para verificar ✍️): la LFPDPPP no tiene un régimen especial
  detallado para menores; el consentimiento lo da quien ejerce la patria potestad o la
  tutela, según la legislación civil. La **Ley General de los Derechos de Niñas, Niños y
  Adolescentes** reconoce su derecho a la intimidad y a la protección de sus datos
  personales, y obliga a atender el **interés superior** de la niñez.
- Qué cambiaría en SIGAF si se aceptan menores: aviso de privacidad dirigido también al padre,
  madre o tutor; consentimiento de ellos donde haga falta; los derechos ARCO los ejerce el
  representante; y más cuidado con los mensajes entre profesores y alumnos menores.

✍️ **Decisión de Salvador:** ¿SIGAF acepta menores? Opciones: (a) no, y el aviso lo dice;
(b) sí, con consentimiento del tutor capturado en la inscripción (habría que agregar fecha de
nacimiento o una casilla "es menor", lo que es **más** dato personal); (c) se deja fuera del
alcance del proyecto y se documenta como límite. Elegida: ___ porque ___________.

## 3. Aviso de privacidad

**Hecho técnico:** SIGAF **no tiene** aviso de privacidad hoy: la app no lo muestra ni en el
login ni en la primera sesión, y la API no registra que el usuario lo haya visto.

Lo que debe decir un aviso integral (resumen para verificar ✍️ contra la ley 2025):

1. Identidad y domicilio del **responsable** (la institución, no el equipo de SIGAF).
2. **Datos** que se tratan (tabla de la sección 2) y si hay sensibles.
3. **Finalidades**, separando las necesarias para la relación (gestión académica,
   calificaciones, asistencia, mensajería escolar) de las que no lo son (estadísticas
   agregadas en MongoDB, aunque no lleven datos personales, conviene declararlas).
4. **Transferencias**, si las hay. ✍️ ¿Hay alguna? Tailscale (D17) solo coordina llaves y no
   ve los datos; los servidores son del propio equipo. Revisar si eso cuenta como encargado.
5. **Medios para ejercer los derechos ARCO** y para revocar el consentimiento.
6. Cómo se avisará de **cambios** al aviso.

Borrador de propuesta técnica (no implementado):

- Pantalla de aviso **simplificado** en la app antes del primer login, con enlace al integral.
- Columna `usuario.aviso_aceptado_en TIMESTAMPTZ` y versión del aviso, para demostrar que se
  informó (principio de responsabilidad).

✍️ **Decisión de Salvador:** ¿se implementa la pantalla del aviso (y quién: Kevin en la app),
o solo se entrega el texto del aviso como documento? ___________

✍️ **Texto del aviso simplificado (lo redacta Salvador):**

> ___________

## 4. Derechos ARCO

Acceso, Rectificación, Cancelación y Oposición. La ley obliga a responder en plazos
definidos (✍️ verificar los días en la ley 2025) y a tener un medio para recibir las
solicitudes. Qué permite SIGAF hoy:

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

✍️ **Decisión de Salvador:** (a) cuánto tiempo se conservan las calificaciones después de la
baja, (b) cuánto tiempo se conserva la IP en `bitacora_acceso` (por ejemplo, 6 o 12 meses, y
después se pone en `NULL`), (c) si se implementa algo o solo se documenta el procedimiento
manual. ___________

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
- **Límite (hecho técnico):** `bitacora_calificacion.usuario_bd` guarda el usuario de la
  **base** (`sigaf_api_svc`), no el profesor que hizo el cambio; se sabe **qué** cambió y
  **cuándo**, pero no **quién** de la app. ✍️ ¿Se corrige (pasar el usuario de la sesión con
  `set_config` como ya se hace con el alumno) o se acepta? ___________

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

| # | Brecha | Sección | Valoración ✍️ | ¿Se corrige? ✍️ |
|---|---|---|---|---|
| B1 | No hay aviso de privacidad ni registro de que se mostró | 3 | | |
| B2 | No se sabe si un alumno es menor de edad | 2.1 | | |
| B3 | No hay procedimiento de cancelación (ni bloqueo ni supresión) | 4 | | |
| B4 | IP de `bitacora_acceso` sin plazo de conservación | 4 | | |
| B5 | El alumno no ve su bitácora de accesos (acceso incompleto) | 4 | | |
| B6 | `bitacora_calificacion` no registra qué persona hizo el cambio | 5.3 | | |
| B7 | Respaldos firmados pero no cifrados | 5.5 | | |
| B8 | Mensajes en claro en la base | 2 | | |
| B9 | No hay procedimiento escrito para avisar a los titulares de una vulneración | 5 | | |
| B10 | Un token sigue sirviendo hasta 60 min después de dar de baja la cuenta (decisión del 26 nov) | — | | |

## 7. Conclusiones ✍️

(Las escribe Salvador: qué tan cerca está SIGAF de cumplir, qué brechas importan más y por qué,
y qué se haría primero si el sistema se usara con datos reales.)

___________

## Fuentes para verificar

- DOF, 20 de marzo de 2025: decreto que expide la nueva LFPDPPP y la nueva LGPDPPSO (y extingue
  el INAI). ✍️ Agregar la liga del DOF y los artículos que se citen.
- Ley General de los Derechos de Niñas, Niños y Adolescentes (capítulo de intimidad y datos
  personales). ✍️ Verificar artículos.
- En el repo: `docs/decisiones.md` (D3, D10, D12–D17, D20 y las del 26 nov),
  `docs/seguridad/analisis_riesgos.md`, `docs/https_api.md`, `docs/monitoreo_respaldos.md`,
  `db/05_seguridad.sql`, `db/09_bitacora_acceso.sql`.
