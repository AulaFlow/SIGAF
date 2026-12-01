import 'package:http/http.dart' as http;

// En el navegador Dart no controla el TLS: lo valida Chrome/Edge con los
// certificados de Windows. Por eso en la PC de la demo se instala ca.crt
// (ver docs/https_api.md) y aquí basta el cliente normal.
Future<http.Client> crearCliente() async => http.Client();
