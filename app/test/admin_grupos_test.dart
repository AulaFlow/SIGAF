import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/admin/grupo_form_pantalla.dart';
import 'package:sigaf/pantallas/admin/grupos_admin_tab.dart';
import 'package:sigaf/repositorios/admin_repo_falso.dart';
import 'package:sigaf/repositorios/admin_repositorio.dart';

Widget conRepo(AdminRepositorio repo) => Provider<AdminRepositorio>.value(
  value: repo,
  child: const MaterialApp(home: Scaffold(body: GruposAdminTab())),
);

void main() {
  testWidgets('Crear un grupo', (t) async {
    final repo = AdminRepoFalso();
    await t.pumpWidget(conRepo(repo));
    await t.pumpAndSettle();
    expect(find.text('Programación móvil · 7A'), findsOneWidget);

    await t.tap(find.text('Nuevo grupo'));
    await t.pumpAndSettle();
    for (final (campo, opcion) in [
      ('grupo-materia', 'BDD · Bases de datos distribuidas'),
      ('grupo-periodo', '2026-2'),
      ('grupo-profesor', 'Mora Mario · CCEA'),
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

  testWidgets('Editar grupo con su profesor de baja: el combo no truena', (
    t,
  ) async {
    final repo = AdminRepoFalso();
    await repo.cambiarProfesor(1, {'activo': false});
    final g = await repo.grupo(1);
    await t.pumpWidget(
      Provider<AdminRepositorio>.value(
        value: repo,
        child: MaterialApp(home: GrupoFormPantalla(grupo: g)),
      ),
    );
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
    expect(find.text('Laura Díaz (actual)'), findsOneWidget);
  });

  testWidgets('El combo de profesores trae más de una página', (t) async {
    final repo = _MuchosProfes();
    await t.pumpWidget(
      Provider<AdminRepositorio>.value(
        value: repo,
        child: MaterialApp(home: GrupoFormPantalla(grupo: await repo.grupo(1))),
      ),
    );
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
    expect(repo.paginas, 2);
    // El profe del grupo (id 60) viene en la segunda página: no se agrega como "actual".
    expect(find.textContaining('(actual)'), findsNothing);
  });
}

/// 60 profesores activos del centro 1, en páginas de 50.
class _MuchosProfes extends AdminRepoFalso {
  int paginas = 0;

  @override
  Future<List<Json>> profesores({
    bool? activo,
    int? centroId,
    int desde = 0,
  }) async {
    paginas++;
    return [
      for (var i = desde + 1; i <= 60 && i <= desde + paginaAdmin; i++)
        {
          'profesor_id': i,
          'nombre': 'P$i',
          'apellidos': 'Prueba',
          'centro_academico_id': 1,
        },
    ];
  }

  @override
  Future<Json> grupo(int grupoId) async => {
    ...await super.grupo(grupoId),
    'profesor_id': 60,
    'profesor': 'P60 Prueba',
  };
}
