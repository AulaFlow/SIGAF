import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/admin/comun_admin.dart';
import 'package:sigaf/pantallas/admin/profesores_admin_tab.dart';
import 'package:sigaf/repositorios/admin_repo_falso.dart';
import 'package:sigaf/repositorios/admin_repositorio.dart';
import 'package:sigaf/servicios/api_cliente.dart';

/// El fragmento del profesor no responde: la API no deja escribir (D20).
class RepoSinFragmento extends AdminRepoFalso {
  @override
  Future<Json> cambiarProfesor(int profesorId, Json cambios) => Future.error(
    ApiError(
      503,
      'Servicio no disponible',
      'fragmento_no_disponible',
      'El fragmento A no responde; no se puede guardar',
    ),
  );
}

Widget conRepo(AdminRepositorio repo) => Provider<AdminRepositorio>.value(
  value: repo,
  child: const MaterialApp(home: Scaffold(body: ProfesoresAdminTab())),
);

void main() {
  testWidgets('Alta de profesor con centro', (t) async {
    final repo = AdminRepoFalso();
    await t.pumpWidget(conRepo(repo));
    await t.pumpAndSettle();
    expect(find.text('Díaz Laura'), findsOneWidget);
    // El centro se ve por su nombre (de la clave de la carrera), no "centro 1".
    expect(find.textContaining('· CCB'), findsWidgets);
    expect(find.textContaining('centro 1'), findsNothing);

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
    await t.tap(find.text('CCEA').last);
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

  testWidgets('D20: si el fragmento no responde al guardar, se ve el mensaje '
      'de la API', (t) async {
    await t.pumpWidget(conRepo(RepoSinFragmento()));
    await t.pumpAndSettle();
    await t.tap(find.text('Díaz Laura'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('profe-nombre')), 'Laura Elena');
    await t.ensureVisible(find.text('Guardar cambios'));
    await t.tap(find.text('Guardar cambios'));
    await t.pumpAndSettle();
    expect(
      find.text('El fragmento A no responde; no se puede guardar'),
      findsOneWidget,
    );
  });

  test('Los nombres de centro salen de la clave de la carrera', () {
    final centros = centrosDeCarreras([
      {'clave': 'CCB-1', 'centro_academico_id': 1},
      {'clave': 'CCB-2', 'centro_academico_id': 1},
      {'clave': 'CCEA-1', 'centro_academico_id': 2},
    ]);
    expect(centros, {1: 'CCB', 2: 'CCEA'});
    expect(nombreCentro(centros, 2), 'CCEA');
    expect(nombreCentro(centros, 9), 'centro 9'); // desconocido
  });

  testWidgets('Dar de baja a un profesor pide confirmación', (t) async {
    final repo = AdminRepoFalso();
    await t.pumpWidget(conRepo(repo));
    await t.pumpAndSettle();
    await t.tap(find.text('Díaz Laura'));
    await t.pumpAndSettle();
    expect(find.text('Centro CCB'), findsOneWidget);
    await t.tap(find.byKey(const Key('profe-activo')));
    await t.pumpAndSettle();
    await t.ensureVisible(find.text('Guardar cambios'));
    await t.tap(find.text('Guardar cambios'));
    await t.pumpAndSettle();
    await t.tap(find.widgetWithText(FilledButton, 'Dar de baja'));
    await t.pumpAndSettle();
    expect(find.text('Profesor guardado'), findsOneWidget);
    expect(find.text('Díaz Laura'), findsNothing); // el filtro es "Activos"
  });
}
