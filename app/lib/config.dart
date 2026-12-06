// Por defecto, HTTPS en el 8443 (D14): si se compila sin API_URL, la app no
// manda nada sin cifrar. El emulador y el celular necesitan su propia URL
// (ver docs/https_api.md).
const apiUrl = String.fromEnvironment(
  'API_URL',
  defaultValue: 'https://localhost:8443',
);

// Base + ruta sin "//": API_URL puede traer o no la diagonal final, p. ej.
// https://<máquina>.<tailnet>.ts.net/api del despliegue con Funnel (#90).
Uri urlDeApi(String ruta, {String base = apiUrl}) {
  final sinDiagonal = base.replaceFirst(RegExp(r'/+$'), '');
  return Uri.parse('$sinDiagonal/${ruta.replaceFirst(RegExp(r'^/+'), '')}');
}

const demo = bool.fromEnvironment('DEMO', defaultValue: false);
const demoRol = String.fromEnvironment('DEMO_ROL', defaultValue: 'alumno');
