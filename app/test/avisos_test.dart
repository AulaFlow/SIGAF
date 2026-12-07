import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sigaf/pantallas/avisos_pantalla.dart';
import 'package:sigaf/repositorios/avisos_repo_falso.dart';

Future<void> abrir(WidgetTester t, String rol, {bool offline = false}) async {
  await t.pumpWidget(
    MaterialApp(
      home: AvisosPantalla(
        rol: rol,
        repositorio: AvisosRepoFalso(rol: rol, sinConexion: offline),
      ),
    ),
  );
  await t.pumpAndSettle();
}

void main() {
  testWidgets('Alumno consulta detalle y no publica', (t) async {
    await abrir(t, 'alumno');
    expect(find.text('Publicar aviso'), findsNothing);
    await t.tap(find.text('Entrega del proyecto final'));
    await t.pumpAndSettle();
    expect(
      find.text('Consulta las indicaciones para la entrega del proyecto.'),
      findsOneWidget,
    );
  });
  testWidgets('Admin valida y publica aviso general', (t) async {
    await abrir(t, 'admin');
    await t.tap(find.text('Publicar aviso'));
    await t.pumpAndSettle();
    await t.tap(find.text('Publicar'));
    await t.pumpAndSettle();
    expect(find.text('Campo obligatorio'), findsNWidgets(2));
    await t.enterText(find.byKey(const Key('aviso-titulo')), 'Aviso de prueba');
    await t.enterText(
      find.byKey(const Key('aviso-cuerpo')),
      'Contenido de prueba',
    );
    await t.tap(find.text('Publicar'));
    await t.pumpAndSettle();
    expect(find.text('Aviso de prueba'), findsOneWidget);
  });
  testWidgets('Profesor requiere seleccionar su grupo', (t) async {
    await abrir(t, 'profesor');
    await t.tap(find.text('Publicar aviso'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('aviso-titulo')), 'Aviso de grupo');
    await t.enterText(
      find.byKey(const Key('aviso-cuerpo')),
      'Contenido de grupo',
    );
    await t.tap(find.text('Publicar'));
    await t.pumpAndSettle();
    expect(find.text('Selecciona un grupo'), findsOneWidget);
    await t.tap(find.byType(DropdownButtonFormField<int>));
    await t.pumpAndSettle();
    await t.tap(find.text('Ingeniería de Datos I · 7A').last);
    await t.pumpAndSettle();
    await t.tap(find.text('Publicar'));
    await t.pumpAndSettle();
    expect(find.text('Aviso de grupo'), findsOneWidget);
  });
  testWidgets('Avisos muestra caché sin conexión', (t) async {
    await abrir(t, 'alumno', offline: true);
    expect(find.text('Sin conexión: datos guardados'), findsOneWidget);
    expect(find.text('Calendario académico'), findsOneWidget);
  });
}
