# Guion de la demo: profesor y administrador

Responsable: Álvaro Alexis Acosta. Lo usa Kevin para tomar las capturas sobre este mismo
flujo. Probado paso a paso contra la API el 2 de diciembre de 2026 (ver "Comprobado").

El flujo **no depende de datos previos**: el administrador crea al profesor, al alumno y
al grupo durante la demo. Así funciona igual en la base de cualquier integrante.

## Antes de empezar (10 min antes)

1. Levantar el clúster con tiempo y revisar que cada fragmento tenga primario y réplica
   síncrona:
   ```bash
   cd db
   docker compose exec pg-a1 patronictl -c /etc/patroni.yml list   # Leader + Sync Standby, streaming
   docker compose exec pg-b1 patronictl -c /etc/patroni.yml list
   ```
   Con D20 (Mac y Fedora), revisar también las copias:
   `docker compose exec pg-b-copia patronictl -c /etc/patroni.yml list` en la Mac y
   `docker compose exec pg-a-copia patronictl -c /etc/patroni.yml list` en la Fedora
   (deben decir `Standby Leader` y `streaming`).
2. La API responde: `curl --cacert ca.crt https://localhost:8443/health` → `{"status":"ok"}`.
3. Que la computadora **no se suspenda** durante la demo: si Docker pierde etcd hay
   failover (con `sigaf_rewind`, #64, el nodo viejo regresa solo en unos 30 s).
4. La app abierta en la pantalla de inicio de sesión.
5. Elegir correos que **no existan** en esa base (si se repite la demo, cambiar el número:
   `demo2.profe@sigaf.test`, etc.). La contraseña de las cuentas nuevas es libre (8 a 72
   caracteres); aquí se usa `demo-sigaf-2026`.

## Cuentas

| Quién | Correo | Contraseña |
|---|---|---|
| Administrador | `admin@sigaf.test` | la de desarrollo (`db/README.md`, "Cuentas para probar") |
| Profesor (se crea en la demo) | `demo.profe@sigaf.test` | `demo-sigaf-2026` |
| Alumno (se crea en la demo) | `demo.alumno@sigaf.test` | `demo-sigaf-2026` |

## Parte 1. Administrador (unos 6 min)

| # | Acción en la app | Qué mostrar / decir | Captura |
|---|---|---|---|
| 1 | Entrar como `admin@sigaf.test` | Llega a "Administración" con pestañas Alumnos, Profesores, Grupos y Catálogos | 1-inicio-admin |
| 2 | Catálogos | Carreras, materias y periodos (solo consulta): p. ej. CCB-2 · Ingeniería en Sistemas Computacionales, M02-10 · Bases de Datos Distribuidas. El centro se ve por su clave (CCB, CCEA…) | 2-catalogos |
| 3 | Profesores → Nuevo profesor: Laura Demo, `demo.profe@sigaf.test`, número `DEMO-01`, centro **CCB** | El centro decide en qué fragmento queda. Su usuario se escribe en A **y** en B con commit en dos fases | 3-alta-profesor |
| 4 | Alumnos → Nuevo alumno: Mario Demo, `demo.alumno@sigaf.test`, matrícula `DEMO0001`, carrera **CCB-1** (Licenciatura en Matemáticas Aplicadas), semestre 3 | La matrícula se guarda seudonimizada y el nombre cifrado | 4-alta-alumno |
| 5 | (Opcional) Repetir el alta con el mismo correo | Mensaje "Ya existe un registro igual" (409); no queda nada a medias | 5-correo-repetido |
| 6 | Abrir al alumno | Nombre descifrado por la base (solo el admin lo ve). Anotar su **id** (sale en la lista) | 6-ficha-alumno |
| 7 | Grupos → Nuevo grupo: materia de CCB-1 (p. ej. "Cálculo Diferencial", M01-01), periodo actual, profesor Laura Demo, clave `DEMO`, cupo 30, horario martes 10:00–12:00 aula D-1 | El grupo va al fragmento de su materia | 7-alta-grupo |
| 8 | En el grupo → Inscribir alumno con el id del paso 6 | Inscritos 1 de 30 | 8-inscribir |
| 9 | (Opcional) Editar el grupo y poner cupo 0 o menor que los inscritos | Rechazo: el cupo no puede quedar por debajo de los inscritos (409) | 9-cupo-409 |
| 10 | Cerrar sesión | | |

## Parte 2. Profesor (unos 6 min)

| # | Acción en la app | Qué mostrar / decir | Captura |
|---|---|---|---|
| 11 | Entrar como `demo.profe@sigaf.test` | "Mis grupos": Cálculo Diferencial · Grupo DEMO · 1 de 30 inscritos | 11-inicio-profe |
| 12 | Abrir el grupo → Alumnos | Mario Demo con sus parciales vacíos | 12-alumnos |
| 13 | Asistencia → día de **ayer** → marcar **Falta** → Guardar lista | Solo se manda lo que cambió | 13-falta |
| 14 | Cambiar al día de **hoy** → marcar **Retardo** → Guardar lista | No deja elegir fechas futuras | 14-retardo |
| 15 | Tareas → Nueva tarea "Práctica demo", fecha límite en 2 días, entrega tardía activada (48 h) | | 15-nueva-tarea |
| 16 | Alumnos → Mario Demo → registrar **Parcial 1 = 8.5** | Si se intenta registrar otra vez, la API lo rechaza (cada calificación una sola vez) | 16-parcial |
| 17 | Cerrar sesión | | |

## Parte 3. Alumno (Kevin, "Mi aula") (unos 3 min)

| # | Acción en la app | Qué mostrar |
|---|---|---|
| 18 | Entrar como `demo.alumno@sigaf.test` | Su inicio |
| 19 | Pendientes → "Práctica demo" → Entregar (cualquier archivo) | Queda "a tiempo" |
| 20 | Mi aula → asistencias | La falta de ayer y el retardo de hoy con su fecha, y el porcentaje de la materia (la falta lo baja; el retardo cuenta como asistencia) |
| 21 | Boleta | Parcial 1 = 8.5 |
| 22 | Cerrar sesión | |

## Parte 4. Calificar y baja (unos 2 min)

| # | Acción en la app | Qué mostrar | Captura |
|---|---|---|---|
| 23 | Profesor → grupo → Tareas → "Práctica demo" → entrega de Mario → 9.5 y "Muy bien" | Pasa a calificada | 23-calificar |
| 24 | Administrador → Alumnos → Mario Demo → Dar de baja (pide confirmación) | No se borra nada; el filtro "De baja" lo muestra | 24-baja |
| 25 | Intentar entrar como `demo.alumno@sigaf.test` | "Correo o contraseña incorrectos": un alumno dado de baja no entra | 25-login-baja |
| 26 | Administrador → Reactivar | Ya puede entrar otra vez | |

## Parte 5 (opcional, con Ricardo). Tolerancia a fallas

Mostrar que los fragmentos se recuperan solos. Ricardo decide si va en la presentación:
- Caída del primario de A (`db/patroni/prueba_caida.sh`): failover en unos 20–30 s, cero
  pérdida, y el nodo viejo regresa solo como réplica (#64).
- Con D20, si un fragmento queda fuera, las lecturas salen de la copia (`pg-a-copia` /
  `pg-b-copia`) con el aviso de "dato de la copia", y las escrituras a ese fragmento
  responden 503 sin quedar a medias.

## Si algo falla durante la demo

| Síntoma | Qué hacer |
|---|---|
| El login se queda cargando | Un fragmento sin réplica síncrona: revisar `patronictl list`. Si un nodo dice `running` sin `streaming` por más de 1 min: `docker compose exec <líder> patronictl -c /etc/patroni.yml reinit sigaf-<a o b> <nodo> --force` |
| "Conexión no segura" | La app no tiene el `ca.crt` de esa computadora (`docs/https_api.md`) |
| "Ya existe un registro igual" al crear | El correo, la matrícula o el número de empleado ya se usaron: cambiar el número de demo |
| No aparece el grupo al profesor | El profesor y la materia deben ser del mismo centro (CCB con CCB-1) |

## Comprobado (2 dic 2026, API contra el clúster de alex)

Mismo flujo por la API con cuentas de prueba: alta de profesor y alumno en CCB (201),
grupo con horario (201), inscripción (201), el profesor ve su grupo y al alumno con su
`inscripcion_id`, lista con retardo (200), tarea (201), el alumno la ve en pendientes y la
entrega a tiempo (201), calificación 9.5 (200), parcial 1 = 8.5 (201), el alumno ve
asistencia (retardo, 100 %), su entrega calificada y la boleta; baja → login 401 →
reactivar. Las pantallas en sí (pasos con la app) las confirma Kevin al tomar las capturas.
