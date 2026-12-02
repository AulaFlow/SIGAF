import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../config.dart';
import 'cliente_http.dart';

class ApiError implements Exception {
  final int status;
  final String mensaje;
  ApiError(this.status, this.mensaje);
  @override
  String toString() => mensaje;
}

class ApiCliente {
  // Un solo cliente para toda la app: reutiliza la conexión TLS y, en Android
  // y Windows, confía en la CA de SIGAF (cliente_http_io.dart).
  static Future<http.Client>? _cliente;
  static Future<http.Client> get cliente => _cliente ??= crearCliente();

  String? token;
  Future<void> Function()? onUnauthorized;
  Future<dynamic> request(
    String method,
    String path, [
    Map<String, dynamic>? body,
  ]) async {
    final headers = {
      'Content-Type': 'application/json',
      if (token != null) 'Authorization': 'Bearer $token',
    };
    final uri = Uri.parse('$apiUrl$path');
    final c = await cliente;
    http.Response r;
    try {
      r =
          await (method == 'GET'
                  ? c.get(uri, headers: headers)
                  : method == 'PUT'
                  ? c.put(uri, headers: headers, body: jsonEncode(body))
                  : method == 'PATCH'
                  ? c.patch(uri, headers: headers, body: jsonEncode(body))
                  : c.post(uri, headers: headers, body: jsonEncode(body)))
              .timeout(const Duration(seconds: 10));
    } on TimeoutException {
      throw ApiError(0, 'Sin conexión: tiempo agotado');
    } on http.ClientException catch (e) {
      throw ApiError(
        0,
        e.message.startsWith('Certificado no confiable')
            ? 'Conexión no segura: el certificado no es de SIGAF'
            : 'Sin conexión',
      );
    }
    dynamic data;
    try {
      data = jsonDecode(r.body);
    } catch (_) {
      data = null;
    }
    if (r.statusCode >= 200 && r.statusCode < 300) return data;
    if (r.statusCode == 401 && token != null) await onUnauthorized?.call();
    throw ApiError(
      r.statusCode,
      r.statusCode == 503
          ? 'Servicio no disponible'
          : r.statusCode == 403
          ? 'No tienes permiso'
          : data is Map && data['mensaje'] != null
          ? data['mensaje'].toString()
          : 'Error HTTP ${r.statusCode}',
    );
  }
}
