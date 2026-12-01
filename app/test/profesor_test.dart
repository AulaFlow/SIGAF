import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/profesor/grupo_pantalla.dart';
import 'package:sigaf/pantallas/profesor/inicio_profe_pantalla.dart';
import 'package:sigaf/repositorios/profesor_repo_falso.dart';
import 'package:sigaf/repositorios/profesor_repositorio.dart';

Widget conRepo(ProfesorRepositorio repo, Widget home) =>
    Provider<ProfesorRepositorio>.value(
      value: repo,
      child: MaterialApp(home: home),
    );

Future<Json> grupo1(ProfesorRepositorio repo) async =>
    (await repo.misGrupos()).first;

void main() {
  testWidgets('Inicio del profe muestra sus grupos', (t) async {
    await t.pumpWidget(
      conRepo(ProfesorRepoFalso(), const InicioProfePantalla()),
    );
    await t.pumpAndSettle();

    expect(find.text('Mis grupos'), findsOneWidget);
    expect(find.text('Programación móvil'), findsOneWidget);
    expect(find.text('Bases de datos distribuidas'), findsOneWidget);
    expect(find.text('3 de 30 inscritos'), findsOneWidget);
  });

  testWidgets('Registrar un parcial que falta', (t) async {
    final repo = ProfesorRepoFalso();
    await t.pumpWidget(conRepo(repo, GrupoPantalla(grupo: await grupo1(repo))));
    await t.pumpAndSettle();

    await t.tap(find.widgetWithText(Tab, 'Alumnos'));
    await t.pumpAndSettle();
    expect(find.text('Ortiz Vega Carla'), findsOneWidget);

    await t.tap(find.text('Ortiz Vega Carla'));
    await t.pumpAndSettle();
    // Carla no tiene ninguna: ofrece Parcial 1 primero.
    expect(find.text('Parcial 1'), findsOneWidget);

    await t.enterText(find.byKey(const Key('valor-calificacion')), '11');
    await t.tap(find.text('Guardar'));
    await t.pumpAndSettle();
    expect(find.text('Escribe un número de 0 a 10'), findsOneWidget);

    await t.enterText(find.byKey(const Key('valor-calificacion')), '8,5');
    await t.tap(find.text('Guardar'));
    await t.pumpAndSettle();
    expect(find.text('Calificación registrada'), findsOneWidget);

    final carla = (await repo.alumnos(1))
        .firstWhere((a) => a['alumno_id'] == 13);
    expect(carla['parcial1'], 8.5);
  });

  testWidgets('La API rechaza repetir una calificación', (t) async {
    final repo = ProfesorRepoFalso();
    await repo.calificar(113, 'final', 9);
    expect(
      () => repo.calificar(113, 'final', 7),
      throwsA(predicate((e) => '$e'.contains('ya estaba registrada'))),
    );
  });

  testWidgets('Pasar lista y guardarla', (t) async {
    final repo = ProfesorRepoFalso();
    await t.pumpWidget(conRepo(repo, GrupoPantalla(grupo: await grupo1(repo))));
    await t.pumpAndSettle();

    await t.tap(find.widgetWithText(Tab, 'Asistencia'));
    await t.pumpAndSettle();
    expect(find.text('Sin registrar'), findsNWidgets(3));

    await t.tap(find.byKey(const Key('asistencia-12-falta')));
    await t.pump();
    await t.tap(find.text('Guardar lista'));
    await t.pumpAndSettle();

    expect(find.text('Lista guardada: 3 alumnos'), findsOneWidget);
    final hoy = await repo.asistencia(1, DateTime.now());
    expect(
      {for (final a in hoy) a['alumno_id']: a['estado']},
      {11: 'presente', 12: 'falta', 13: 'presente'},
    );
  });

  testWidgets('Crear una tarea y calificar una entrega', (t) async {
    final repo = ProfesorRepoFalso();
    await t.pumpWidget(conRepo(repo, GrupoPantalla(grupo: await grupo1(repo))));
    await t.pumpAndSettle();

    await t.tap(find.widgetWithText(Tab, 'Tareas'));
    await t.pumpAndSettle();
    expect(find.text('Práctica 3: navegación'), findsOneWidget);
    expect(find.text('1 sin calificar'), findsOneWidget);

    // Nueva tarea: sin título no deja guardar.
    await t.tap(find.text('Nueva tarea'));
    await t.pumpAndSettle();
    await t.tap(find.text('Crear tarea'));
    await t.pumpAndSettle();
    expect(find.text('Escribe un título'), findsOneWidget);

    await t.enterText(find.byKey(const Key('tarea-titulo')), 'Práctica 4');
    await t.enterText(find.byKey(const Key('tarea-margen')), '24');
    await t.tap(find.text('Crear tarea'));
    await t.pumpAndSettle();
    expect(find.text('Tarea creada'), findsOneWidget);
    expect(find.text('Práctica 4'), findsOneWidget);
    final nueva = (await repo.tareas(1)).first;
    expect(nueva['margen_tardia_horas'], 24.0);
    // Deja que se vaya el aviso para que se vea el siguiente.
    await t.pump(const Duration(seconds: 5));
    await t.pumpAndSettle();

    // Calificar la entrega tardía de Bruno.
    await t.tap(find.text('Práctica 3: navegación'));
    await t.pumpAndSettle();
    expect(find.text('Tardía'), findsOneWidget);
    await t.tap(find.text('Martínez Ríos Bruno'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('valor-entrega')), '7');
    await t.tap(find.text('Guardar'));
    await t.pumpAndSettle();
    expect(find.text('Entrega calificada'), findsOneWidget);
    expect((await repo.entregas(1))[1]['calificacion'], 7.0);
  });

  testWidgets('Resumen con promedio y accesos a exámenes y mensajes', (
    t,
  ) async {
    final repo = ProfesorRepoFalso();
    await t.pumpWidget(conRepo(repo, GrupoPantalla(grupo: await grupo1(repo))));
    await t.pumpAndSettle();

    expect(find.text('Promedio'), findsOneWidget);
    expect(find.text('8.25'), findsOneWidget); // (9.5 + 7) / 2
    expect(find.text('Exámenes del grupo'), findsOneWidget);
    expect(find.text('Mensajes'), findsOneWidget);
  });
}
