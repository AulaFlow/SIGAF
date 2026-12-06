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

// 403 del HAProxy de Funnel (#90): /api/admin solo desde la tailnet.
const codigoAdminSoloTailnet = 'admin_solo_tailnet';

class ApiError implements Exception {
  final int status;
  final String mensaje;
  final Map<String, String> campos;

  final String? codigo;
  final String? detalle;

  ApiError(this.status, this.mensaje, [this.codigo, this.detalle])
    : campos = const {};

  ApiError.conCampos(
    this.status,
    this.mensaje, {
    this.campos = const {},
    this.codigo,
    this.detalle,
  });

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
    final solicitud = http.Request(
      method.toUpperCase(),
      urlDeApi(path),
    );
    solicitud.headers['Content-Type'] = 'application/json';
    if (body != null) {
      solicitud.body = jsonEncode(body);
    }
    return _enviar(solicitud);
  }

  Future<dynamic> subirArchivo(
    String path,
    String nombre,
    List<int> bytes,
  ) async {
    final solicitud = http.MultipartRequest('POST', urlDeApi(path));
    solicitud.files.add(
      http.MultipartFile.fromBytes('archivo', bytes, filename: nombre),
    );
    return _enviar(solicitud, plazo: const Duration(seconds: 120));
  }

  Future<http.Response> descargarArchivo(String path) async {
    final solicitud = http.Request('GET', urlDeApi(path));
    final respuesta = await _enviar(
      solicitud,
      binario: true,
      plazo: const Duration(seconds: 120),
    );
    return respuesta as http.Response;
  }

  Future<dynamic> _enviar(
    http.BaseRequest solicitud, {
    bool binario = false,
    Duration plazo = const Duration(seconds: 10),
  }) async {
    final tokenSolicitud = token;
    solicitud.headers['Accept'] = binario ? '*/*' : 'application/json';

    if (tokenSolicitud != null) {
      solicitud.headers['Authorization'] = 'Bearer $tokenSolicitud';
    }

    http.Response r;
    try {
      final c = _clienteInyectado ?? await cliente;
      r = await (() async {
        final respuesta = await c.send(solicitud);
        return http.Response.fromStream(respuesta);
      })().timeout(plazo);
    } on TimeoutException {
      throw ApiError(0, 'Sin conexion: tiempo agotado');
    } on http.ClientException catch (e) {
      throw ApiError(
        0,
        e.message.startsWith('Certificado no confiable')
            ? 'Conexion no segura: el certificado no es de SIGAF'
            : 'Sin conexion',
      );
    }
    dynamic data;
    try {
      data = jsonDecode(r.body);
    } catch (_) {
      data = null;
    }
    final aviso = avisoDe(r.headers);
    if (aviso != null ||
        (solicitud.method.toUpperCase() == 'GET' && r.statusCode < 300)) {
      avisoCopia.value = aviso;
    }
    if (r.statusCode >= 200 && r.statusCode < 300) {
      return binario ? r : data;
    }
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
      mensaje = data is Map && data['mensaje'] != null
          ? data['mensaje'].toString()
          : 'No tienes permiso';
    } else if (data is Map && data['mensaje'] != null) {
      mensaje = data['mensaje'].toString();
    } else if (r.statusCode == 422) {
      mensaje = 'Revisa los campos del formulario';
    } else if (r.statusCode == 401) {
      mensaje = 'Credenciales incorrectas o sesión expirada';
    } else {
      mensaje = 'Error HTTP ${r.statusCode}';
    }
    throw ApiError.conCampos(
      r.statusCode,
      mensaje,
      campos: campos,
      codigo: data is Map ? data['error']?.toString() : null,
      detalle: data is Map ? data['mensaje']?.toString() : null,
    );
  }
}
