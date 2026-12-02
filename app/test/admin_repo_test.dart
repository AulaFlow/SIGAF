import 'package:flutter_test/flutter_test.dart';

import 'package:sigaf/repositorios/admin_repo_api.dart';
import 'package:sigaf/repositorios/admin_repo_falso.dart';
import 'package:sigaf/servicios/api_cliente.dart';

/// Cliente que no sale a la red: guarda qué se pidió y responde vacío.
class ClienteGrabador extends ApiCliente {
  final pedidos = <String>[];
  final cuerpos = <Map<String, dynamic>?>[];

  @override
  Future<dynamic> request(
    String method,
    String path, [
    Map<String, dynamic>? body,
  ]) async {
    pedidos.add('$method $path');
    cuerpos.add(body);
    return method == 'GET' && !path.contains(RegExp(r'/\d+(/datos)?$'))
        ? <dynamic>[]
        : <String, dynamic>{};
  }
}

void main() {
  test('El repositorio API arma rutas, filtros y métodos', () async {
    final c = ClienteGrabador();
    final repo = AdminRepoApi(c);
    await repo.alumnos(activo: false, carreraId: 3, desde: 40);
    await repo.profesores();
    await repo.grupos(periodoId: 2);
    await repo.cambiarAlumno(7, {'activo': false});
    await repo.inscribir(7, 9);
    expect(c.pedidos, [
      'GET /admin/alumnos?activo=false&carrera_id=3&desde=40&limite=50',
      'GET /admin/profesores?desde=0&limite=50',
      'GET /admin/grupos?periodo_id=2&desde=0&limite=50',
      'PATCH /admin/alumnos/7',
      'POST /admin/inscripciones',
    ]);
    expect(c.cuerpos[3], {'activo': false});
    expect(c.cuerpos[4], {'alumno_id': 7, 'grupo_id': 9});
  });

  test('El falso imita las reglas de la API', () async {
    final repo = AdminRepoFalso();
    expect((await repo.alumnos(activo: true)).length, 2);
    expect((await repo.alumnos(activo: false)).single['alumno_id'], 3);
    expect(
      () => repo.crearAlumno({
        'correo': 'ana.luna@sigaf.test',
        'carrera_id': 1,
        'semestre': 1,
        'nombre': 'X',
        'apellidos': 'Y',
      }),
      throwsA(isA<ApiError>().having((e) => e.status, 'status', 409)),
    );
    expect(
      () => repo.cambiarGrupo(1, {'cupo': 1}),
      throwsA(isA<ApiError>().having((e) => e.status, 'status', 409)),
    );
    expect(
      () => repo.cambiarGrupo(1, {'profesor_id': 2}),
      throwsA(isA<ApiError>().having((e) => e.status, 'status', 404)),
    );
    expect(
      () => repo.inscribir(1, 1),
      throwsA(isA<ApiError>().having((e) => e.status, 'status', 409)),
    );
  });
}
