// D20: si un fragmento no responde, la API lee de su copia y lo marca en
// encabezados; la app avisa que el dato puede no estar actualizado.
import 'package:flutter_test/flutter_test.dart';
import 'package:sigaf/servicios/api_cliente.dart';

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
}
