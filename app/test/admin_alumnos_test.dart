import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/admin/alumnos_admin_tab.dart';
import 'package:sigaf/repositorios/admin_repo_falso.dart';
import 'package:sigaf/repositorios/admin_repositorio.dart';

Widget conRepo(AdminRepositorio repo) => Provider<AdminRepositorio>.value(
  value: repo,
  child: const MaterialApp(home: Scaffold(body: AlumnosAdminTab())),
);

/// Pantalla alta para que los formularios quepan completos (ListView solo
/// construye lo que se ve).
void pantallaAlta(WidgetTester t) {
  t.view.physicalSize = const Size(1000, 2400);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
}

void main() {
  testWidgets('Lista de alumnos con filtro de activos', (t) async {
    pantallaAlta(t);
    await t.pumpWidget(conRepo(AdminRepoFalso()));
    await t.pumpAndSettle();
    expect(find.text('ana.luna@sigaf.test'), findsOneWidget);
    expect(find.text('carla.vega@sigaf.test'), findsNothing);

    await t.tap(find.text('De baja'));
    await t.pumpAndSettle();
    expect(find.text('carla.vega@sigaf.test'), findsOneWidget);
    expect(find.text('ana.luna@sigaf.test'), findsNothing);
  });

  testWidgets('Alta de alumno valida y guarda', (t) async {
    pantallaAlta(t);
    final repo = AdminRepoFalso();
    await t.pumpWidget(conRepo(repo));
    await t.pumpAndSettle();

    await t.tap(find.text('Nuevo alumno'));
    await t.pumpAndSettle();
    await t.tap(find.text('Dar de alta'));
    await t.pumpAndSettle();
    expect(find.text('Correo no válido'), findsOneWidget);
    expect(find.text('Mínimo 8 caracteres'), findsOneWidget);
    expect(find.text('Elige la carrera'), findsOneWidget);

    await t.enterText(
      find.byKey(const Key('alumno-correo')),
      'diego@sigaf.test',
    );
    await t.enterText(find.byKey(const Key('alumno-contrasena')), 'secreta123');
    await t.enterText(find.byKey(const Key('alumno-nombre')), 'Diego');
    await t.enterText(find.byKey(const Key('alumno-apellidos')), 'Sánchez');
    await t.enterText(find.byKey(const Key('alumno-semestre')), '3');
    await t.enterText(find.byKey(const Key('alumno-matricula')), 'A-2026-9');
    await t.tap(find.byKey(const Key('alumno-carrera')));
    await t.pumpAndSettle();
    await t.tap(find.text('LCD · Lic. en Ciencia de Datos').last);
    await t.pumpAndSettle();
    await t.ensureVisible(find.text('Dar de alta'));
    await t.tap(find.text('Dar de alta'));
    await t.pumpAndSettle();

    expect(find.text('Alumno creado'), findsOneWidget);
    expect(find.text('diego@sigaf.test'), findsOneWidget);
    final nuevo = (await repo.alumnos()).last;
    expect(nuevo['centro_academico_id'], 2);
  });

  testWidgets('Dar de baja manda solo activo', (t) async {
    pantallaAlta(t);
    final repo = AdminRepoFalso();
    await t.pumpWidget(conRepo(repo));
    await t.pumpAndSettle();

    await t.tap(find.text('bruno.rios@sigaf.test'));
    await t.pumpAndSettle();
    // Trae el nombre descifrado.
    expect(find.text('Bruno'), findsOneWidget);
    await t.tap(find.byKey(const Key('alumno-activo')));
    await t.pumpAndSettle();
    await t.ensureVisible(find.text('Guardar cambios'));
    await t.tap(find.text('Guardar cambios'));
    await t.pumpAndSettle();

    expect(find.text('Alumno guardado'), findsOneWidget);
    expect((await repo.alumno(2))['activo'], isFalse);
    expect(find.text('bruno.rios@sigaf.test'), findsNothing);
  });
}
