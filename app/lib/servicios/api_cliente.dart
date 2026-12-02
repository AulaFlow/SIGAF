import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../config.dart';
import 'cliente_http.dart';

class ApiError implements Exception {
  final int status;
  final String mensaje;
  final Map<String, String> campos;

  ApiError(this.status, this.mensaje, {this.campos = const {}});

  bool get esValidacion => status == 422;

  bool get sinConexion => status == 0;

  String? errorCampo(String campo) => campos[campo];

  @override
  String toString() => mensaje;
}

class ApiCliente {
  // Conserva el cliente TLS compartido de main. La inyección es para pruebas.
  static Future<http.Client>? _cliente;
  static Future<http.Client> get cliente => _cliente ??= crearCliente();

  final http.Client? _clienteInyectado;
  ApiCliente({http.Client? clienteHttp}) : _clienteInyectado = clienteHttp;

  String? token;
  Future<void> Function()? onUnauthorized;

  Map<String, String> obtenerErroresCampos(dynamic data) {
    final errores = <String, String>{};

    if (data is! Map || data['campos'] is! List) {
      return errores;
    }

    for (final item in data['campos']) {
      if (item is Map) {
        final campo = item['campo']?.toString() ?? '';
        final motivo = item['motivo']?.toString() ?? 'Valor incorrecto';

        if (campo.isNotEmpty) {
          errores.update(
            campo,
            (anterior) => '$anterior. $motivo',
            ifAbsent: () => motivo,
          );
        }
      }
    }

    return errores;
  }

  Future<dynamic> request(
    String method,
    String path, [
    Map<String, dynamic>? body,
  ]) async {
    final tokenSolicitud = token;
    final headers = {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
      if (tokenSolicitud != null) 'Authorization': 'Bearer $tokenSolicitud',
    };
    final uri = Uri.parse('$apiUrl$path');
    http.Response r;
    try {
      final c = _clienteInyectado ?? await cliente;
      final solicitud = http.Request(method.toUpperCase(), uri);
      solicitud.headers.addAll(headers);
      if (body != null) {
        solicitud.body = jsonEncode(body);
      }
      r = await (() async {
        final respuesta = await c.send(solicitud);
        return http.Response.fromStream(respuesta);
      })().timeout(const Duration(seconds: 10));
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
    if (r.statusCode == 401 &&
        tokenSolicitud != null &&
        token == tokenSolicitud) {
      await onUnauthorized?.call();
    }
    final campos = r.statusCode == 422
        ? obtenerErroresCampos(data)
        : <String, String>{};
    final String mensaje;
    if (r.statusCode == 503) {
      mensaje = 'Servicio no disponible';
    } else if (r.statusCode == 403) {
      mensaje = 'No tienes permiso';
    } else if (data is Map && data['mensaje'] != null) {
      mensaje = data['mensaje'].toString();
    } else if (r.statusCode == 422) {
      mensaje = 'Revisa los campos del formulario';
    } else if (r.statusCode == 401) {
      mensaje = 'Credenciales incorrectas o sesión expirada';
    } else {
      mensaje = 'Error HTTP ${r.statusCode}';
    }
    throw ApiError(r.statusCode, mensaje, campos: campos);
  }
}
