import 'package:flutter_test/flutter_test.dart';
import 'package:sigaf/config.dart';

void main() {
  const funnel = 'https://sigaf-mac.ejemplo.ts.net';

  test('API_URL con /api, con o sin diagonal final, sin //', () {
    for (final base in ['$funnel/api', '$funnel/api/', '$funnel/api//']) {
      expect(
        urlDeApi('/auth/login', base: base).toString(),
        '$funnel/api/auth/login',
      );
      expect(
        urlDeApi('alumno/materias?x=1', base: base).toString(),
        '$funnel/api/alumno/materias?x=1',
      );
    }
  });

  test('API_URL sin ruta (8443 de la LAN) sigue igual', () {
    expect(
      urlDeApi('/health', base: 'https://localhost:8443').toString(),
      'https://localhost:8443/health',
    );
  });
}
