// Por defecto, HTTPS en el 8443 (D14): si se compila sin API_URL, la app no
// manda nada sin cifrar. El emulador y el celular necesitan su propia URL
// (ver docs/https_api.md).
const apiUrl = String.fromEnvironment(
  'API_URL',
  defaultValue: 'https://localhost:8443',
);
const demo = bool.fromEnvironment('DEMO', defaultValue: false);
const demoRol = String.fromEnvironment('DEMO_ROL', defaultValue: 'alumno');
