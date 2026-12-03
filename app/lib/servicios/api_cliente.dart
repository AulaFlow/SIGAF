import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../config.dart';
import 'cliente_http.dart';

// Errores de la API cuando un fragmento no responde (D20): su "mensaje" ya
// dice qué pasó. Las pantallas que quieran mostrarlo usan textoDeError()
// (widgets/aviso_copia.dart); "mensaje" de ApiError no cambia para las demás.
const codigosDeFragmento = {
  'fragmento_no_disponible',
  'dato_no_en_copia',
  'confirmacion_pendiente',
};

class ApiError implements Exception {
  final int status;
  final String mensaje;
  final String? codigo; // campo "error" de la API
  final String? detalle; // campo "mensaje" de la API, tal cual
  ApiError(this.status, this.mensaje, [this.codigo, this.detalle]);
  @override
  String toString() => mensaje;
}

class ApiCliente {
  // Un solo cliente para toda la app: reutiliza la conexión TLS y, en Android
  // y Windows, confía en la CA de SIGAF (cliente_http_io.dart).
  static Future<http.Client>? _cliente;
  static Future<http.Client> get cliente => _cliente ??= crearCliente();

  // Aviso de "dato de la copia" (D20): lo muestra ConAvisoCopia. Si un
  // fragmento no responde, la API lee de su copia y lo marca en encabezados.
  static final avisoCopia = ValueNotifier<String?>(null);

  static String? avisoDe(Map<String, String> encabezados) {
    if (encabezados['x-sigaf-origen'] != 'copia') return null;
    final fragmento = encabezados['x-sigaf-fragmento-copia'] ?? '';
    final hasta = DateTime.tryParse(
      encabezados['x-sigaf-replicado-hasta'] ?? '',
    );
    final hora = hasta == null
        ? ''
        : ', al día hasta las ${hasta.toLocal().hour.toString().padLeft(2, '0')}:'
              '${hasta.toLocal().minute.toString().padLeft(2, '0')}';
    return 'El fragmento $fragmento no responde: estos datos vienen de su '
        'copia$hora y pueden no estar actualizados.';
  }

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
    final aviso = avisoDe(r.headers);
    if (aviso != null || (method == 'GET' && r.statusCode < 300)) {
      avisoCopia.value = aviso;
    }
    if (r.statusCode >= 200 && r.statusCode < 300) return data;
    if (r.statusCode == 401 && token != null) await onUnauthorized?.call();
    final codigo = data is Map ? data['error']?.toString() : null;
    throw ApiError(
      r.statusCode,
      r.statusCode == 503
          ? 'Servicio no disponible'
          : r.statusCode == 403
          ? 'No tienes permiso'
          : data is Map && data['mensaje'] != null
          ? data['mensaje'].toString()
          : 'Error HTTP ${r.statusCode}',
      codigo,
      data is Map ? data['mensaje']?.toString() : null,
    );
  }
}
