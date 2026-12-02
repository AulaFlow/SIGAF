import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/admin/profesores_admin_tab.dart';
import 'package:sigaf/repositorios/admin_repo_falso.dart';
import 'package:sigaf/repositorios/admin_repositorio.dart';

Widget conRepo(AdminRepositorio repo) => Provider<AdminRepositorio>.value(
  value: repo,
  child: const MaterialApp(home: Scaffold(body: ProfesoresAdminTab())),
);

/// Pantalla alta para que los formularios quepan completos (ListView solo
/// construye lo que se ve).
void pantallaAlta(WidgetTester t) {
  t.view.physicalSize = const Size(1000, 2400);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
}

void main() {
  testWidgets('Alta de profesor con centro', (t) async {
    pantallaAlta(t);
    final repo = AdminRepoFalso();
    await t.pumpWidget(conRepo(repo));
    await t.pumpAndSettle();
    expect(find.text('Díaz Laura'), findsOneWidget);

    await t.tap(find.text('Nuevo profesor'));
    await t.pumpAndSettle();
    await t.enterText(
      find.byKey(const Key('profe-correo')),
      'prof.ruiz@sigaf.test',
    );
    await t.enterText(find.byKey(const Key('profe-contrasena')), 'secreta123');
    await t.enterText(find.byKey(const Key('profe-nombre')), 'Sofía');
    await t.enterText(find.byKey(const Key('profe-apellidos')), 'Ruiz');
    await t.enterText(find.byKey(const Key('profe-empleado')), 'E 9');
    await t.tap(find.byKey(const Key('profe-centro')));
    await t.pumpAndSettle();
    await t.tap(find.text('Centro 2').last);
    await t.pumpAndSettle();
    await t.ensureVisible(find.text('Dar de alta'));
    await t.tap(find.text('Dar de alta'));
    await t.pumpAndSettle();
    // El número de empleado no acepta espacios (igual que la API).
    expect(find.text('Solo letras, números y guiones'), findsOneWidget);

    await t.enterText(find.byKey(const Key('profe-empleado')), 'E-009');
    await t.ensureVisible(find.text('Dar de alta'));
    await t.tap(find.text('Dar de alta'));
    await t.pumpAndSettle();
    expect(find.text('Profesor creado'), findsOneWidget);
    expect(find.text('Ruiz Sofía'), findsOneWidget);
  });

  testWidgets('Correo repetido muestra el 409 de la API', (t) async {
    pantallaAlta(t);
    await t.pumpWidget(conRepo(AdminRepoFalso()));
    await t.pumpAndSettle();
    await t.tap(find.text('Díaz Laura'));
    await t.pumpAndSettle();
    await t.enterText(
      find.byKey(const Key('profe-correo')),
      'prof.mora@sigaf.test',
    );
    await t.ensureVisible(find.text('Guardar cambios'));
    await t.tap(find.text('Guardar cambios'));
    await t.pumpAndSettle();
    expect(find.text('Ese correo ya está registrado'), findsOneWidget);
  });
}
