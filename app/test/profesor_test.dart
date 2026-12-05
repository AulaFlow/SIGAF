import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/profesor/grupo_pantalla.dart';
import 'package:sigaf/pantallas/profesor/inicio_profe_pantalla.dart';
import 'package:sigaf/repositorios/profesor_repo_falso.dart';
import 'package:sigaf/repositorios/profesor_repositorio.dart';
import 'package:sigaf/servicios/api_cliente.dart';

/// Guarda lo que se mandó en pasarLista y puede fallar.
class RepoEspia extends ProfesorRepoFalso {
  final enviados = <Map<int, String>>[];
  bool fallar = false;
  ApiError? errorAlGuardar;

  @override
  Future<Json> pasarLista(int grupoId, DateTime fecha, Map<int, String> e) {
    if (fallar) throw ApiError(0, 'Sin conexión');
    if (errorAlGuardar != null) throw errorAlGuardar!;
    enviados.add(e);
    return super.pasarLista(grupoId, fecha, e);
  }
}

/// Abre el grupo desde otra pantalla (para poder regresar) en Asistencia.
Future<void> abrirAsistencia(WidgetTester t, ProfesorRepositorio repo) async {
  final grupo = await grupo1(repo);
  await t.pumpWidget(
    conRepo(
      repo,
      Builder(
        builder: (c) => TextButton(
          onPressed: () => Navigator.of(c).push(
            MaterialPageRoute(builder: (_) => GrupoPantalla(grupo: grupo)),
          ),
          child: const Text('abrir'),
        ),
      ),
    ),
  );
  await t.tap(find.text('abrir'));
  await t.pumpAndSettle();
  await t.tap(find.widgetWithText(Tab, 'Asistencia'));
  await t.pumpAndSettle();
}

Future<void> marcar(WidgetTester t, int alumno, String estado) async {
  await t.tap(find.byKey(Key('asistencia-$alumno-$estado')));
  await t.pumpAndSettle();
}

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
    await t.tap(find.text('Marcar presentes a los que faltan (2)'));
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

  testWidgets('Asistencia: solo manda lo que cambió', (t) async {
    final repo = RepoEspia();
    await repo.pasarLista(1, DateTime.now(), {11: 'presente', 12: 'falta'});
    repo.enviados.clear();
    await abrirAsistencia(t, repo);
    expect(find.text('Guardada'), findsNWidgets(2));

    await marcar(t, 11, 'falta');
    await marcar(t, 11, 'presente'); // como estaba: ya no es un cambio
    await marcar(t, 12, 'justificada');
    await t.tap(find.text('Guardar lista'));
    await t.pumpAndSettle();

    expect(repo.enviados, [
      {12: 'justificada'},
    ]);
  });

  testWidgets('Asistencia: si falla al guardar no se pierde lo marcado', (
    t,
  ) async {
    final repo = RepoEspia()..fallar = true;
    await abrirAsistencia(t, repo);
    await marcar(t, 12, 'retardo');
    await t.tap(find.text('Guardar lista'));
    await t.pumpAndSettle();
    expect(find.text('Sin conexión'), findsOneWidget);
    expect(find.text('Sin guardar: 1'), findsOneWidget);

    // Tampoco al cambiar de pestaña y volver.
    await t.tap(find.widgetWithText(Tab, 'Resumen'));
    await t.pumpAndSettle();
    await t.tap(find.widgetWithText(Tab, 'Asistencia'));
    await t.pumpAndSettle();
    expect(find.text('Sin guardar: 1'), findsOneWidget);

    repo.fallar = false;
    await t.tap(find.text('Guardar lista'));
    await t.pumpAndSettle();
    expect(repo.enviados, [
      {12: 'retardo'},
    ]);
  });

  testWidgets(
    'D20: el inicio del profe avisa si los datos vienen de la copia',
    (t) async {
      addTearDown(() => ApiCliente.avisoCopia.value = null);
      await t.pumpWidget(
        conRepo(ProfesorRepoFalso(), const InicioProfePantalla()),
      );
      await t.pumpAndSettle();
      const aviso =
          'El fragmento B no responde: estos datos vienen de su copia';
      expect(find.text(aviso), findsNothing);

      ApiCliente.avisoCopia.value = aviso;
      await t.pump();
      expect(find.text(aviso), findsOneWidget);
      expect(find.text('Programación móvil'), findsOneWidget);
    },
  );

  testWidgets('D20: si el fragmento no responde al guardar la lista, se ve el '
      'mensaje de la API', (t) async {
    final repo = RepoEspia()
      ..errorAlGuardar = ApiError(
        503,
        'Servicio no disponible',
        'fragmento_no_disponible',
        'El fragmento A no responde; no se puede guardar',
      );
    await abrirAsistencia(t, repo);
    await marcar(t, 12, 'retardo');
    await t.tap(find.text('Guardar lista'));
    await t.pumpAndSettle();
    expect(
      find.text('El fragmento A no responde; no se puede guardar'),
      findsOneWidget,
    );
    expect(find.text('Sin guardar: 1'), findsOneWidget);
  });

  testWidgets('Asistencia: avisa antes de salir sin guardar', (t) async {
    await abrirAsistencia(t, RepoEspia());
    await marcar(t, 11, 'falta');

    await t.pageBack();
    await t.pumpAndSettle();
    expect(find.text('Cambios sin guardar'), findsOneWidget);
    await t.tap(find.text('Cancelar'));
    await t.pumpAndSettle();
    expect(find.text('Sin guardar: 1'), findsOneWidget);

    await t.pageBack();
    await t.pumpAndSettle();
    await t.tap(find.text('Descartar'));
    await t.pumpAndSettle();
    expect(find.text('abrir'), findsOneWidget);
  });

  testWidgets('Asistencia: marcar presentes no toca lo ya marcado', (t) async {
    final repo = RepoEspia();
    await repo.pasarLista(1, DateTime.now(), {11: 'justificada'});
    repo.enviados.clear();
    await abrirAsistencia(t, repo);
    await marcar(t, 12, 'falta');
    await t.tap(find.text('Marcar presentes a los que faltan (1)'));
    await t.pumpAndSettle();
    await t.tap(find.text('Guardar lista'));
    await t.pumpAndSettle();
    expect(repo.enviados, [
      {12: 'falta', 13: 'presente'},
    ]);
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

  testWidgets('Si el resumen falla, "Reintentar" lo vuelve a pedir', (t) async {
    final repo = _ResumenQueFalla();
    await t.pumpWidget(conRepo(repo, GrupoPantalla(grupo: await grupo1(repo))));
    await t.pumpAndSettle();
    expect(find.text('Sin conexión'), findsOneWidget);

    repo.fallar = false;
    await t.tap(find.text('Reintentar'));
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
    expect(find.text('8.25'), findsOneWidget);
  });
}

class _ResumenQueFalla extends ProfesorRepoFalso {
  bool fallar = true;

  @override
  Future<List<Json>> resumen(int grupoId) => fallar
      ? Future.error(ApiError(0, 'Sin conexión'))
      : super.resumen(grupoId);
}
