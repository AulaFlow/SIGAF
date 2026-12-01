// Cliente HTTP según la plataforma (D14, HTTPS de la API).
//   Android / Windows (dart:io) -> confía en la CA de SIGAF que va dentro de la app.
//   Web                          -> el navegador valida el certificado con el sistema.
export 'cliente_http_web.dart' if (dart.library.io) 'cliente_http_io.dart';
