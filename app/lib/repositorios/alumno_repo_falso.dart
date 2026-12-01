import 'alumno_repositorio.dart';

class AlumnoRepoFalso implements AlumnoRepositorio {
  final tareas = <Map<String, dynamic>>[
    {
      'tarea_id': 57,
      'titulo': 'Práctica SQLite',
      'materia': 'Programación móvil',
      'fecha_limite': '2026-11-27',
      'solo_tardia': false,
    },
    {
      'tarea_id': 58,
      'titulo': 'Reporte de laboratorio',
      'materia': 'Circuitos eléctricos',
      'fecha_limite': '2026-12-01',
      'solo_tardia': false,
    },
  ];
  @override
  Future<Map<String, dynamic>> datos() async => {
    'nombre': 'Alumno',
    'apellidos': 'de prueba',
  };
  @override
  Future<Resultado> boleta() async => Resultado([
    {
      'inscripcion_id': 1,
      'materia': 'Programación móvil',
      'parcial1': 9,
      'parcial2': 8,
      'parcial3': 10,
      'promedio_parciales': 9,
      'final': 9,
    },
    {
      'inscripcion_id': 2,
      'materia': 'Bases de datos distribuidas',
      'parcial1': 8,
      'parcial2': 9,
      'parcial3': 9,
      'promedio_parciales': 8.67,
      'final': 9,
    },
  ]);
  @override
  Future<Resultado> pendientes() async => Resultado(List.of(tareas));
  final entregadas = <Map<String, dynamic>>[
    {
      'entrega_id': 1,
      'tarea_id': 50,
      'titulo': 'Diagrama entidad-relación',
      'materia': 'Bases de datos distribuidas',
      'entregada_en': '2026-11-20T18:30:00Z',
      'estado': 'a_tiempo',
      'archivo_ruta': 'entregas/50/diagrama_er.pdf',
      'archivo_tipo': 'application/pdf',
      'calificacion': 9.5,
      'retroalimentacion': 'Muy bien, revisa la cardinalidad de inscripción.',
    },
    {
      'entrega_id': 2,
      'tarea_id': 51,
      'titulo': 'Práctica de widgets',
      'materia': 'Programación móvil',
      'entregada_en': '2026-11-25T23:10:00Z',
      'estado': 'tardia',
      'archivo_ruta': 'entregas/51/practica.zip',
      'archivo_tipo': 'application/zip',
      'calificacion': null,
      'retroalimentacion': null,
    },
  ];
  @override
  Future<Resultado> entregas() async => Resultado(List.of(entregadas));
  @override
  Future<Map<String, dynamic>> entregar(
    String id,
    Map<String, dynamic> archivo,
  ) async {
    final tarea = tareas.firstWhere(
      (t) => t['tarea_id'].toString() == id,
      orElse: () => {'titulo': 'Tarea $id', 'materia': ''},
    );
    tareas.removeWhere((t) => t['tarea_id'].toString() == id);
    entregadas.insert(0, {
      'entrega_id': entregadas.length + 1,
      'tarea_id': int.tryParse(id) ?? 0,
      'titulo': tarea['titulo'],
      'materia': tarea['materia'],
      'entregada_en': DateTime.now().toUtc().toIso8601String(),
      'estado': 'a_tiempo',
      'archivo_ruta': archivo['archivo_ruta'],
      'archivo_tipo': archivo['archivo_tipo'],
      'calificacion': null,
      'retroalimentacion': null,
    });
    return {'entrega_id': entregadas.length, 'estado': 'a_tiempo'};
  }
}
