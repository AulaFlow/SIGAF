// D20: si un fragmento no responde, la API lee de su copia y lo marca en
// encabezados; la app avisa que el dato puede no estar actualizado.
import 'package:flutter_test/flutter_test.dart';
import 'package:sigaf/servicios/api_cliente.dart';
import 'package:sigaf/widgets/aviso_copia.dart';

void main() {
  test('sin encabezado de copia no hay aviso', () {
    expect(ApiCliente.avisoDe({'content-type': 'application/json'}), isNull);
  });

  test('con encabezado de copia avisa el fragmento y la hora', () {
    final hasta = DateTime(2026, 12, 2, 21, 5).toUtc().toIso8601String();
    final aviso = ApiCliente.avisoDe({
      'x-sigaf-origen': 'copia',
      'x-sigaf-fragmento-copia': 'B',
      'x-sigaf-replicado-hasta': hasta,
    });
    expect(aviso, contains('fragmento B no responde'));
    expect(aviso, contains('al día hasta las 21:05'));
  });

  test('sin hora de replicación avisa igual', () {
    final aviso = ApiCliente.avisoDe({
      'x-sigaf-origen': 'copia',
      'x-sigaf-fragmento-copia': 'A',
      'x-sigaf-replicado-hasta': '',
    });
    expect(aviso, contains('fragmento A no responde'));
    expect(aviso, isNot(contains('al día hasta')));
  });

  test('503 de fragmento: se muestra el mensaje de la API', () {
    final e = ApiError(
      503,
      'Servicio no disponible',
      'fragmento_no_disponible',
      'El fragmento B no está disponible; no se puede escribir',
    );
    expect(
      textoDeError(e),
      'El fragmento B no está disponible; no se puede escribir',
    );
  });

  test('otros errores no cambian', () {
    final e = ApiError(503, 'Servicio no disponible', 'otro', 'detalle');
    expect(textoDeError(e), 'Servicio no disponible');
    expect(textoDeError('x'), 'x');
  });
}
