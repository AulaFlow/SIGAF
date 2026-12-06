import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'package:sigaf/pantallas/examenes/fechas.dart';

// Correr con TZ=America/Mexico_City (fuera de esa zona se salta la de fechaParaApi).
final enMexico =
    DateTime(2026, 12, 5).timeZoneOffset == const Duration(hours: -6);

void main() {
  group('fechaParaApi', () {
    test('23:59 de México sale como 05:59Z del día siguiente', () {
      expect(
        fechaParaApi(DateTime(2026, 12, 5, 23, 59)),
        '2026-12-06T05:59:00.000Z',
      );
    }, skip: enMexico ? false : 'correr con TZ=America/Mexico_City');

    test('siempre termina en Z', () {
      expect(fechaParaApi(DateTime(2026, 12, 5, 17, 34)), endsWith('Z'));
    });
  });

  group('validarVentana', () {
    final ahora = DateTime(2026, 12, 5, 20);

    test('sin fechas pide elegirlas', () {
      expect(validarVentana(null, null, ahora), contains('Elige cuándo abre'));
    });

    test('cierre después de medianoche con la fecha correcta pasa', () {
      expect(
        validarVentana(
          DateTime(2026, 12, 5, 23, 30),
          DateTime(2026, 12, 6, 0, 30),
          ahora,
        ),
        isNull,
      );
    });

    test('cierre antes de la apertura muestra las dos fechas', () {
      expect(
        validarVentana(
          DateTime(2026, 12, 5, 17, 34),
          DateTime(2026, 12, 5, 0, 58),
          ahora,
        ),
        'El cierre debe ser después de la apertura '
        '(abre 05/12/2026 17:34, cierra 05/12/2026 00:58)',
      );
    });

    test('cierre igual a la apertura no pasa', () {
      final t = DateTime(2026, 12, 5, 21);
      expect(
        validarVentana(t, t, ahora),
        startsWith('El cierre debe ser después'),
      );
    });

    test('ventana ya pasada (H2 de la QA) no pasa', () {
      expect(
        validarVentana(
          DateTime(2026, 12, 5, 17),
          DateTime(2026, 12, 5, 18),
          ahora,
        ),
        startsWith(
          'El examen ya habría cerrado (abre 05/12/2026 17:00, cierra 05/12/2026 18:00)',
        ),
      );
    });

    test('apertura + 1 h por defecto es una ventana válida', () {
      final abre = DateTime(2026, 12, 5, 21);
      expect(validarVentana(abre, abre.add(duracionPorDefecto), ahora), isNull);
    });
  });

  group('validarLimite', () {
    final ahora = DateTime(2026, 12, 5, 20);

    test('una hora ya pasada de hoy no pasa', () {
      expect(
        validarLimite(DateTime(2026, 12, 5, 9), ahora),
        contains('05/12/2026 09:00'),
      );
    });

    test('una hora futura pasa', () {
      expect(validarLimite(DateTime(2026, 12, 5, 23, 59), ahora), isNull);
    });
  });

  testWidgets('el selector de hora es de 24 h: 1 PM queda en 13:00 sin AM/PM', (
    tester,
  ) async {
    TimeOfDay? elegida;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () async {
              elegida = await elegirHora24(
                context,
                const TimeOfDay(hour: 13, minute: 0),
              );
            },
            child: const Text('hora'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('hora'));
    await tester.pumpAndSettle();

    expect(find.text('AM'), findsNothing);
    expect(find.text('PM'), findsNothing);
    expect(find.text('13'), findsWidgets);

    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    expect(elegida, const TimeOfDay(hour: 13, minute: 0));
  });
}
