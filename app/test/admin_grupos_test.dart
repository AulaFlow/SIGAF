import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/admin/grupos_admin_tab.dart';
import 'package:sigaf/repositorios/admin_repo_falso.dart';
import 'package:sigaf/repositorios/admin_repositorio.dart';

Widget conRepo(AdminRepositorio repo) => Provider<AdminRepositorio>.value(
  value: repo,
  child: const MaterialApp(home: Scaffold(body: GruposAdminTab())),
);

/// Pantalla alta para que los formularios quepan completos (ListView solo
/// construye lo que se ve).
void pantallaAlta(WidgetTester t) {
  t.view.physicalSize = const Size(1000, 2400);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
}

void main() {
  testWidgets('Crear un grupo', (t) async {
    pantallaAlta(t);
    final repo = AdminRepoFalso();
    await t.pumpWidget(conRepo(repo));
    await t.pumpAndSettle();
    expect(find.text('Programación móvil · 7A'), findsOneWidget);

    await t.tap(find.text('Nuevo grupo'));
    await t.pumpAndSettle();
    for (final (campo, opcion) in [
      ('grupo-materia', 'BDD · Bases de datos distribuidas'),
      ('grupo-periodo', '2026-2'),
      ('grupo-profesor', 'Mora Mario · centro 2'),
    ]) {
      await t.tap(find.byKey(Key(campo)));
      await t.pumpAndSettle();
      await t.tap(find.text(opcion).last);
      await t.pumpAndSettle();
    }
    await t.enterText(find.byKey(const Key('grupo-clave')), '7B');
    await t.enterText(find.byKey(const Key('grupo-cupo')), '25');
    await t.ensureVisible(find.text('Crear grupo'));
    await t.tap(find.text('Crear grupo'));
    await t.pumpAndSettle();

    expect(find.text('Grupo creado'), findsOneWidget);
    expect(find.text('Bases de datos distribuidas · 7B'), findsOneWidget);
    final g = (await repo.grupos()).last;
    expect(g['centro_academico_id'], 2);
  });

  testWidgets('Detalle: horario, cupo e inscripción', (t) async {
    pantallaAlta(t);
    final repo = AdminRepoFalso();
    await t.pumpWidget(conRepo(repo));
    await t.pumpAndSettle();
    await t.tap(find.text('Programación móvil · 7A'));
    await t.pumpAndSettle();
    expect(find.text('Lunes 07:00–09:00'), findsOneWidget);

    // Horario con fin antes del inicio: lo detiene la app.
    await t.tap(find.text('Agregar horario'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('horario-inicio')), '11:00');
    await t.enterText(find.byKey(const Key('horario-fin')), '10:00');
    await t.tap(find.text('Agregar'));
    await t.pumpAndSettle();
    expect(
      find.text('La hora de fin debe ser después del inicio'),
      findsOneWidget,
    );
    await t.enterText(find.byKey(const Key('horario-fin')), '13:00');
    await t.tap(find.text('Agregar'));
    await t.pumpAndSettle();
    expect(find.text('Lunes 11:00–13:00'), findsOneWidget);

    // Inscribir: el alumno 1 ya está (409); el 3 entra.
    await t.tap(find.text('Inscribir alumno'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('inscribir-alumno')), '1');
    await t.tap(find.text('Inscribir'));
    await t.pumpAndSettle();
    expect(
      find.text('El alumno ya está inscrito en ese grupo'),
      findsOneWidget,
    );
    await t.enterText(find.byKey(const Key('inscribir-alumno')), '3');
    await t.tap(find.text('Inscribir'));
    await t.pumpAndSettle();
    expect(find.text('3 de 30 inscritos'), findsOneWidget);

    // Cupo menor que los inscritos: 409 de la API.
    t
        .state<ScaffoldMessengerState>(find.byType(ScaffoldMessenger))
        .clearSnackBars();
    await t.pumpAndSettle();
    await t.tap(find.text('Editar'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('grupo-cupo')), '2');
    await t.ensureVisible(find.text('Guardar cambios'));
    await t.tap(find.text('Guardar cambios'));
    await t.pumpAndSettle();
    expect(
      find.text('El cupo no puede ser menor que los inscritos'),
      findsOneWidget,
    );
  });
}
