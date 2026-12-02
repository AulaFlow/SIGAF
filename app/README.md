# SIGAF - Aplicacion Flutter

Sistema Integral de Gestion Academica desarrollado por AulaFlow para la Universidad Autonoma de Aguascalientes.

Aplicacion multiplataforma para Android, Windows y Web, conectada a FastAPI mediante HTTPS.

## Funcionalidades

### Alumno

- Inicio de sesion y autenticacion JWT.
- Dashboard academico y boleta de calificaciones.
- Tareas pendientes y entregadas.
- Mi aula: materias, horarios, profesores y asistencias.
- Examenes en linea y de archivo.
- Mensajeria.
- Consulta de informacion almacenada localmente cuando no hay conexion, en los modulos compatibles.

### Profesor

- Consulta de grupos y alumnos.
- Registro de calificaciones y asistencias.
- Creacion de tareas y configuracion de entregas tardias.
- Consulta y calificacion de entregas.
- Creacion y revision de examenes.
- Mensajeria y resumen estadistico.

### Administrador

- Gestion de alumnos y profesores.
- Gestion de grupos, horarios e inscripciones.
- Consulta de catalogos academicos.

## Requisitos

- Flutter SDK compatible con las dependencias del proyecto.
- Git.
- Android Studio y Android SDK para Android.
- Visual Studio con desarrollo de escritorio en C++ para Windows.
- Chrome o Edge para Web.
- Docker para ejecutar la infraestructura local del backend.

Comprobar el entorno:

```bash
flutter doctor -v
flutter pub get
```

## Modo DEMO

Permite probar las interfaces con repositorios simulados sin iniciar el backend.

```bash
flutter run -d chrome --dart-define=DEMO=true --dart-define=DEMO_ROL=alumno
```

Los roles disponibles para las pruebas son alumno, profesor y administrador, segun la configuracion de inicio de sesion de la app.

## Conexion con la API real

La aplicacion utiliza HTTPS en el puerto 8443.

Consultar [la documentacion HTTPS](../docs/https_api.md) y [la configuracion de la base distribuida](../db/README.md) antes de iniciar el servidor.

Copiar exclusivamente el certificado publico de la CA del servidor a:

```text
assets/certs/sigaf_ca.crt
```

No copiar llaves privadas ni subir certificados locales al repositorio.

Android y Windows cargan la CA mediante SecurityContext de Dart. En Web, el navegador debe confiar en la CA del servidor.

## Ejecucion por plataforma

### Web

```bash
flutter run -d chrome --web-port=8080 --dart-define=DEMO=false --dart-define=API_URL=https://localhost:8443
```

El origen Web debe estar autorizado en SIGAF_CORS_ORIGENES.

### Windows

```bash
flutter run -d windows --dart-define=DEMO=false --dart-define=API_URL=https://localhost:8443
```

### Emulador Android

```bash
flutter devices
flutter run -d emulator-5554 --dart-define=DEMO=false --dart-define=API_URL=https://10.0.2.2:8443
```

Sustituir emulator-5554 por el identificador del dispositivo correspondiente.

### Celular fisico

Utilizar la IP accesible del servidor en API_URL.

La direccion debe estar incluida en el certificado HTTPS del servidor y el puerto 8443 debe ser accesible desde el dispositivo autorizado.

El certificado publico incluido en Flutter debe corresponder al servidor utilizado.

## Compilaciones release

### Android

```bash
flutter build apk --release --dart-define=DEMO=false --dart-define=API_URL=https://10.0.2.2:8443
```

Salida: build/app/outputs/flutter-apk/app-release.apk

### Windows

```bash
flutter build windows --release --dart-define=DEMO=false --dart-define=API_URL=https://localhost:8443
```

Salida: build/windows/x64/runner/Release/

Distribuir la carpeta Release completa, incluyendo DLL y recursos.

### Web

```bash
flutter build web --release --dart-define=DEMO=false --dart-define=API_URL=https://localhost:8443
```

Salida: build/web/

Servir los archivos con un servidor HTTP local para pruebas:

```bash
python -m http.server 8080 --bind 127.0.0.1 --directory build/web
```

Las URLs anteriores corresponden a un servidor local. Para una demostracion desde otra computadora o celular, utilizar la URL y CA del servidor definitivo.

## Estructura de la aplicacion

- lib/pantallas/: interfaces y navegacion.
- lib/repositorios/: acceso a datos reales y simulados.
- lib/servicios/: cliente HTTP, autenticacion y servicios auxiliares.
- lib/modelos/: modelos de datos.
- test/: pruebas automatizadas.

## Pruebas

```bash
flutter analyze
flutter test
```

Pruebas especificas de integracion del cliente HTTP y administracion:

```bash
flutter test test/admin_repo_test.dart test/api_cliente_422_test.dart
```

Resultados locales del 2 de diciembre de 2026:

- Flutter analyze sin observaciones.
- 37 pruebas automatizadas aprobadas despues de integrar administracion.
- 6 pruebas especificas del cliente HTTP y repositorio de administracion aprobadas.

Las compilaciones Android, Windows y Web del PR original se probaron con la API real mediante HTTPS. Las compilaciones posteriores deben regenerarse cuando se incorporen cambios.

## Seguridad

- Autenticacion mediante JWT.
- HTTPS con validacion de certificados.
- Manejo de errores HTTP sin exponer informacion sensible.
- No incluir contrasenas, tokens, archivos .env ni llaves privadas en Git.
- No desactivar la validacion TLS para solucionar errores de conexion.

## Limitaciones pendientes de verificar

- Transferencia fisica de archivos al servidor.
- Pruebas desde un celular Android fisico.
- Validacion funcional del administrador con la API real despues de la integracion.
- Configuracion del servidor definitivo para la demostracion.

## Documentacion adicional

- [HTTPS de la API](../docs/https_api.md)
- [Base de datos distribuida](../db/README.md)
- [Bitacora de inteligencia artificial](../docs/bitacora_ia.md)
- [Contrato OpenAPI](../api/openapi.json)

Proyecto academico - AulaFlow, UAA, 2026.
