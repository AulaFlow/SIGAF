import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'package:sigaf/pantallas/admin/inicio_admin_pantalla.dart';
import 'package:sigaf/repositorios/admin_repo_falso.dart';
import 'package:sigaf/repositorios/admin_repositorio.dart';
import 'package:sigaf/servicios/api_cliente.dart';

const mensajeFunnel =
    'El módulo de administrador no se abre desde Internet; entra desde un '
    'dispositivo de la tailnet';

/// Como por Funnel (#90): el HAProxy niega /api/admin hasta que [bloqueado] es false.
class AdminRepoPorFunnel extends AdminRepoFalso {
  bool bloqueado = true;
  int consultas = 0;

  @override
  Future<List<Json>> carreras() async {
    consultas++;
    if (bloqueado) {
      throw ApiError(403, mensajeFunnel, codigoAdminSoloTailnet, mensajeFunnel);
    }
    return super.carreras();
  }
}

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

  testWidgets(
    'D20: el inicio del admin avisa si los datos vienen de la copia',
    (t) async {
      addTearDown(() => ApiCliente.avisoCopia.value = null);
      await t.pumpWidget(
        Provider<AdminRepositorio>.value(
          value: AdminRepoFalso(),
          child: const MaterialApp(home: InicioAdminPantalla()),
        ),
      );
      await t.pumpAndSettle();
      const aviso =
          'El fragmento A no responde: estos datos vienen de su copia';
      expect(find.text(aviso), findsNothing);

      ApiCliente.avisoCopia.value = aviso;
      await t.pump();
      expect(find.text(aviso), findsOneWidget);
      expect(find.text('Administración · Alumnos'), findsOneWidget);
    },
  );

  testWidgets('#92: por Funnel muestra el mensaje del 403 y no abre pestañas', (
    t,
  ) async {
    final repo = AdminRepoPorFunnel();
    await t.pumpWidget(
      Provider<AdminRepositorio>.value(
        value: repo,
        child: const MaterialApp(home: InicioAdminPantalla()),
      ),
    );
    await t.pumpAndSettle();
    expect(find.text(mensajeFunnel), findsOneWidget);
    expect(find.text('Reintentar'), findsOneWidget);
    expect(find.byType(NavigationBar), findsNothing);
    expect(find.text('Administración · Alumnos'), findsNothing);
    expect(find.byType(TextFormField), findsNothing);
    expect(find.byType(DropdownButtonFormField<int>), findsNothing);

    repo.bloqueado = false;
    await t.tap(find.text('Reintentar'));
    await t.pumpAndSettle();
    expect(find.text(mensajeFunnel), findsNothing);
    expect(find.text('Administración · Alumnos'), findsOneWidget);
    expect(find.byType(NavigationBar), findsOneWidget);
    expect(repo.consultas, greaterThanOrEqualTo(2));
  });
}
