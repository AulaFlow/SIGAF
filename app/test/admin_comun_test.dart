import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'package:sigaf/pantallas/admin/comun_admin.dart';
import 'package:sigaf/repositorios/admin_repositorio.dart';

void main() {
  test('La contraseña se mide en bytes UTF-8, como en la API', () {
    expect(validarContrasena('a' * 72), isNull);
    expect(validarContrasena('a' * 73), isNotNull);
    // 36 letras "ñ" son 36 caracteres pero 72 bytes: cabe justo.
    expect(validarContrasena('ñ' * 36), isNull);
    // 37 son 74 bytes: la API la rechazaría aunque sean menos de 72 letras.
    expect(validarContrasena('ñ' * 37), isNotNull);
    expect(validarContrasena('corta'), 'Mínimo 8 caracteres');
    expect(validarContrasena('', opcional: true), isNull);
  });

  testWidgets('ListaPaginada ignora la respuesta de un filtro anterior', (
    t,
  ) async {
    final lista = GlobalKey<ListaPaginadaState>();
    final pendientes = <String, Completer<List<Json>>>{};
    var filtro = 'viejo';

    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ListaPaginada(
            key: lista,
            campoId: 'id',
            cargar: (_) => (pendientes[filtro] = Completer()).future,
            fila: (_, f) => Text('${f['nombre']}'),
            vacia: const Text('vacía'),
          ),
        ),
      ),
    );

    // Se cambia el filtro mientras la primera carga sigue en camino.
    filtro = 'nuevo';
    final recarga = lista.currentState!.recargar();
    await t.pump();

    // Responde primero la carga nueva y después, tarde, la vieja.
    pendientes['nuevo']!.complete([
      {'id': 2, 'nombre': 'del filtro nuevo'},
    ]);
    await recarga;
    pendientes['viejo']!.complete([
      {'id': 1, 'nombre': 'del filtro viejo'},
    ]);
    await t.pumpAndSettle();

    expect(find.text('del filtro nuevo'), findsOneWidget);
    expect(find.text('del filtro viejo'), findsNothing);
    expect(lista.currentState!.filas, hasLength(1));
    expect(lista.currentState!.cargando, isFalse);
  });
}
