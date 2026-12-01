import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart' show rootBundle;
import 'package:http/http.dart' as http;
import 'package:http/io_client.dart';

// CA de SIGAF (solo la parte pública, ca.crt). Se copia aquí antes de compilar
// la versión final; ver assets/certs/LEEME.md y docs/https_api.md.
const _rutaCa = 'assets/certs/sigaf_ca.crt';

/// Cliente para Android y Windows que acepta los certificados firmados por la
/// CA de SIGAF, además de los de siempre del sistema.
///
/// Por qué así: Android no confía en una CA propia aunque se instale en el
/// teléfono (desde Android 7 las apps ignoran las CA del usuario), y el
/// network_security_config de Android no aplica al HttpClient de Dart. Lo que
/// sí funciona en las dos plataformas es darle la CA al SecurityContext de Dart.
Future<http.Client> crearCliente() async {
  final contexto = SecurityContext(withTrustedRoots: true);
  try {
    final ca = await rootBundle.load(_rutaCa);
    contexto.setTrustedCertificatesBytes(
      ca.buffer.asUint8List(ca.offsetInBytes, ca.lengthInBytes),
    );
  } on FlutterError {
    // Sin el archivo la app sigue sirviendo con http:// o con un certificado
    // público; contra el HTTPS de SIGAF fallará con "certificado no confiable".
    debugPrint('SIGAF: falta $_rutaCa; solo se confía en las CA del sistema');
  }
  final cliente = HttpClient(context: contexto)
    ..connectionTimeout = const Duration(seconds: 10);
  return _ClienteTls(IOClient(cliente));
}

/// Convierte el error de TLS (que no es ClientException) en uno que la app ya
/// sabe mostrar, con un mensaje claro en vez de un error sin atrapar.
class _ClienteTls extends http.BaseClient {
  _ClienteTls(this._interno);
  final http.Client _interno;

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    try {
      return await _interno.send(request);
    } on HandshakeException catch (e) {
      throw http.ClientException('Certificado no confiable: $e', request.url);
    }
  }

  @override
  void close() => _interno.close();
}
