import 'package:flutter_test/flutter_test.dart';
import 'package:sigaf/repositorios/aula_alumno_repositorio.dart';
import 'package:sigaf/servicios/api_cliente.dart';

class ApiPrueba extends ApiCliente {
  String? metodo, ruta;
  dynamic respuesta;
  int llamadas = 0;
  @override
  Future<dynamic> request(
    String method,
    String path, [
    Map<String, dynamic>? body,
  ]) async {
    llamadas++;
    metodo = method;
    ruta = path;
    return respuesta;
  }
}

void main() {
  test(
    'materias y perfil consultan rutas reales y conservan horario',
    () async {
      final api = ApiPrueba()
        ..respuesta = [
          {
            'materia': 'Datos',
            'horario': [
              {'dia_semana': 1, 'hora_inicio': '08:00:00'},
            ],
          },
        ];
      final repo = AulaAlumnoRepositorio(api);
      expect(
        (await repo.materias()).single['horario'][0]['hora_inicio'],
        '08:00:00',
      );
      expect(api.metodo, 'GET');
      expect(api.ruta, '/alumno/materias');
      api.respuesta = {'profesor_id': 4, 'tiene_foto': false};
      expect((await repo.profesor(4))['tiene_foto'], false);
      expect(api.ruta, '/alumno/profesores/4');
    },
  );
  test('asistencias conserva la fecha y el porcentaje del servidor', () async {
    final api = ApiPrueba()
      ..respuesta = [
        {
          'fecha': '2026-11-30',
          'estado': 'retardo',
          'porcentaje_materia': 75.0,
        },
      ];
    final repo = AulaAlumnoRepositorio(api);
    final a = (await repo.asistencias()).single;
    expect(api.ruta, '/alumno/asistencias');
    expect(a['fecha'], '2026-11-30');
    expect(a['porcentaje_materia'], 75.0);
    api.respuesta = {'error': 'formato incorrecto'};
    await expectLater(repo.asistencias(), throwsA(isA<ApiError>()));
  });
  test('demo no consulta la API', () async {
    final api = ApiPrueba();
    final repo = AulaAlumnoRepositorio(api, simulacion: true);
    expect(await repo.materias(), hasLength(2));
    expect((await repo.profesor(1))['tiene_foto'], false);
    expect(await repo.asistencias(), isNotEmpty);
    expect(api.llamadas, 0);
  });
}
