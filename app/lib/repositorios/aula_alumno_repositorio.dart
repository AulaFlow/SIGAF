import '../servicios/api_cliente.dart';

class AulaAlumnoRepositorio {
  final ApiCliente api;
  final bool simulacion;
  AulaAlumnoRepositorio(this.api, {this.simulacion = false});

  Future<List<Map<String, dynamic>>> _lista(String ruta) async {
    final respuesta = await api.request('GET', ruta);
    if (respuesta is! List || respuesta.any((e) => e is! Map)) {
      throw ApiError(500, 'La API devolvió una lista inválida');
    }
    return respuesta.map((e) => Map<String, dynamic>.from(e as Map)).toList();
  }

  Future<List<Map<String, dynamic>>> materias() async => simulacion
      ? [
          {
            'inscripcion_id': 1,
            'grupo_id': 1,
            'grupo': '7A',
            'materia_clave': 'MOV-01',
            'materia': 'Programación móvil',
            'periodo': '2026-AGO-DIC',
            'profesor': {
              'profesor_id': 1,
              'nombre': 'Docente',
              'apellidos': 'Demo',
              'correo': 'docente@sigaf.test',
            },
            'horario': [
              {
                'dia_semana': 1,
                'hora_inicio': '08:00:00',
                'hora_fin': '10:00:00',
                'aula': 'Aula demo',
              },
            ],
          },
          {
            'inscripcion_id': 2,
            'grupo_id': 2,
            'grupo': '7A',
            'materia_clave': 'BD-01',
            'materia': 'Bases de datos distribuidas',
            'periodo': '2026-AGO-DIC',
            'profesor': {
              'profesor_id': 1,
              'nombre': 'Docente',
              'apellidos': 'Demo',
              'correo': 'docente@sigaf.test',
            },
            'horario': [
              {
                'dia_semana': 3,
                'hora_inicio': '10:00:00',
                'hora_fin': '12:00:00',
                'aula': null,
              },
            ],
          },
        ]
      : _lista('/alumno/materias');

  Future<Map<String, dynamic>> profesor(int id) async {
    if (simulacion) {
      if (id != 1) throw ApiError(404, 'Profesor no encontrado');
      return {
        'profesor_id': 1,
        'nombre': 'Docente',
        'apellidos': 'Demo',
        'correo': 'docente@sigaf.test',
        'centro': 'Centro de demostración',
        'tiene_foto': false,
        'materias_en_comun': [
          {'materia': 'Programación móvil', 'grupo': '7A'},
          {'materia': 'Bases de datos distribuidas', 'grupo': '7A'},
        ],
      };
    }
    final respuesta = await api.request('GET', '/alumno/profesores/$id');
    if (respuesta is! Map) throw ApiError(500, 'Perfil inválido');
    return Map<String, dynamic>.from(respuesta);
  }

  Future<List<Map<String, dynamic>>> asistencias() async => simulacion
      ? [
          {
            'materia': 'Programación móvil',
            'fecha': '2026-11-23',
            'estado': 'presente',
            'porcentaje_materia': 100.0,
          },
          {
            'materia': 'Bases de datos distribuidas',
            'fecha': '2026-11-25',
            'estado': 'retardo',
            'porcentaje_materia': 100.0,
          },
        ]
      : _lista('/alumno/asistencias');
}
