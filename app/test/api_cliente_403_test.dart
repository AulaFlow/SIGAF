import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sigaf/servicios/api_cliente.dart';

const mensajeFunnel =
    'El módulo de administrador no se abre desde Internet; entra desde un '
    'dispositivo de la tailnet';

ApiCliente clienteQueResponde(http.Response r) {
  final cliente = MockClient((_) async => r);
  addTearDown(cliente.close);
  return ApiCliente(clienteHttp: cliente)..token = 'prueba';
}

void main() {
  test(
    '403 con mensaje de la API: se conserva (admin por Funnel, #90)',
    () async {
      final api = clienteQueResponde(
        http.Response.bytes(
          utf8.encode(
            jsonEncode({
              'error': codigoAdminSoloTailnet,
              'mensaje': mensajeFunnel,
            }),
          ),
          403,
          headers: {'content-type': 'application/json'},
        ),
      );
      await expectLater(
        api.request('GET', '/admin/carreras'),
        throwsA(
          isA<ApiError>()
              .having((e) => e.status, 'status', 403)
              .having((e) => e.mensaje, 'mensaje', mensajeFunnel)
              .having((e) => e.codigo, 'codigo', codigoAdminSoloTailnet)
              .having((e) => '$e', 'toString', mensajeFunnel),
        ),
      );
    },
  );

  test('403 sin cuerpo: "No tienes permiso"', () async {
    final api = clienteQueResponde(http.Response('', 403));
    await expectLater(
      api.request('GET', '/admin/carreras'),
      throwsA(
        isA<ApiError>()
            .having((e) => e.mensaje, 'mensaje', 'No tienes permiso')
            .having((e) => e.codigo, 'codigo', isNull),
      ),
    );
  });
}
