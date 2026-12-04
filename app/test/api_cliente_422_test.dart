import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sigaf/servicios/api_cliente.dart';

void main() {
  test('422 conserva los errores por campo sin cerrar sesion', () async {
    final cliente = MockClient((r) async {
      expect(r.method, 'POST');
      expect(r.headers['authorization'], 'Bearer prueba');
      return http.Response(
        jsonEncode({
          'error': 'validacion',
          'mensaje': 'Revisa los campos',
          'campos': [
            {'campo': 'titulo', 'motivo': 'Obligatorio'},
            {'campo': 'titulo', 'motivo': 'Longitud invalida'},
            {'campo': 'fecha_limite', 'motivo': 'Fecha invalida'},
          ],
        }),
        422,
        headers: {'content-type': 'application/json; charset=utf-8'},
      );
    });
    addTearDown(cliente.close);
    final api = ApiCliente(clienteHttp: cliente)..token = 'prueba';
    var cierres = 0;
    api.onUnauthorized = () async {
      cierres++;
    };
    await expectLater(
      api.request('POST', '/prueba', {}),
      throwsA(
        isA<ApiError>()
            .having((e) => e.esValidacion, 'esValidacion', true)
            .having(
              (e) => e.errorCampo('titulo'),
              'titulo',
              'Obligatorio. Longitud invalida',
            )
            .having(
              (e) => e.errorCampo('fecha_limite'),
              'fecha',
              'Fecha invalida',
            ),
      ),
    );
    expect(cierres, 0);
  });

  test('PUT y JSON conservan el contrato de las rutas', () async {
    final cliente = MockClient((r) async {
      expect(r.method, 'PUT');
      expect(jsonDecode(r.body), {'calificacion': 9});
      return http.Response('{"calificacion":9}', 200);
    });
    addTearDown(cliente.close);
    final api = ApiCliente(clienteHttp: cliente);
    expect(await api.request('PUT', '/prueba', {'calificacion': 9}), {
      'calificacion': 9,
    });
  });

  test('401 de una sesion anterior no cierra la sesion nueva', () async {
    late ApiCliente api;
    final cliente = MockClient((r) async {
      api.token = 'nuevo';
      return http.Response('{}', 401);
    });
    addTearDown(cliente.close);
    api = ApiCliente(clienteHttp: cliente)..token = 'anterior';
    var cierres = 0;
    api.onUnauthorized = () async {
      cierres++;
    };
    await expectLater(api.request('GET', '/prueba'), throwsA(isA<ApiError>()));
    expect(cierres, 0);
    expect(api.token, 'nuevo');
  });

  test('401 de la sesion vigente llama al cierre', () async {
    final cliente = MockClient((r) async => http.Response('{}', 401));
    addTearDown(cliente.close);
    final api = ApiCliente(clienteHttp: cliente)..token = 'prueba';
    var cierres = 0;
    api.onUnauthorized = () async {
      cierres++;
    };
    await expectLater(api.request('GET', '/prueba'), throwsA(isA<ApiError>()));
    expect(cierres, 1);
  });
}
