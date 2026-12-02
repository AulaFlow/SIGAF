import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/admin/inicio_admin_pantalla.dart';
import 'package:sigaf/repositorios/admin_repo_falso.dart';
import 'package:sigaf/repositorios/admin_repositorio.dart';

void main() {
  testWidgets('Inicio del admin cambia de sección y muestra catálogos', (
    t,
  ) async {
    await t.pumpWidget(
      Provider<AdminRepositorio>.value(
        value: AdminRepoFalso(),
        child: const MaterialApp(home: InicioAdminPantalla()),
      ),
    );
    await t.pumpAndSettle();
    expect(find.text('Administración · Alumnos'), findsOneWidget);

    await t.tap(find.text('Catálogos'));
    await t.pumpAndSettle();
    expect(find.text('Administración · Catálogos'), findsOneWidget);
    expect(find.text('Carreras (2)'), findsOneWidget);
    expect(find.text('CCB-ISC · Ing. en Sistemas'), findsOneWidget);
    expect(find.text('PM · Programación móvil'), findsOneWidget);
    expect(find.text('Periodos (1)'), findsOneWidget);
  });
}
