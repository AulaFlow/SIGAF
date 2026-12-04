import '../servicios/api_cliente.dart';
import 'profesor_repositorio.dart';

/// Datos de demostración (DEMO=true) y de las pruebas. Se comporta como la API
/// en lo que importa a la app: 409 si se repite una calificación, 404 si el
/// grupo no es del profesor.
class ProfesorRepoFalso implements ProfesorRepositorio {
  final DateTime _inicio = DateTime.now();
  int _siguienteId = 100;

  final _grupos = <Json>[
    {
      'grupo_id': 1,
      'clave': 'PM-7A',
      'materia_clave': 'PM',
      'materia': 'Programación móvil',
      'periodo': '2026-2',
      'cupo': 30,
      'inscritos': 3,
    },
    {
      'grupo_id': 2,
      'clave': 'BDD-7A',
      'materia_clave': 'BDD',
      'materia': 'Bases de datos distribuidas',
      'periodo': '2026-2',
      'cupo': 30,
      'inscritos': 2,
    },
  ];

  late final _alumnos = <int, List<Json>>{
    1: [
      _alumno(11, 'Ana', 'Luna Pérez', 111, parcial1: 9.5),
      _alumno(12, 'Bruno', 'Martínez Ríos', 112, parcial1: 7),
      _alumno(13, 'Carla', 'Ortiz Vega', 113),
    ],
    2: [
      _alumno(11, 'Ana', 'Luna Pérez', 211),
      _alumno(14, 'Diego', 'Sánchez Mora', 214, parcial1: 5.5),
    ],
  };

  /// grupo -> fecha (AAAA-MM-DD) -> alumno -> estado
  final _asistencias = <int, Map<String, Map<int, String>>>{};

  late final _tareas = <Json>[
    {
      'tarea_id': 1,
      'grupo_id': 1,
      'titulo': 'Práctica 3: navegación',
      'descripcion': 'Dos pantallas con Navigator y paso de datos.',
      'fecha_limite': _inicio
          .subtract(const Duration(days: 1))
          .toIso8601String(),
      'margen_tardia_horas': 48.0,
      'cierre_entrega': _inicio.add(const Duration(days: 1)).toIso8601String(),
    },
  ];

  late final _entregas = <int, List<Json>>{
    1: [
      {
        'entrega_id': 1,
        'alumno_id': 11,
        'nombre': 'Ana',
        'apellidos': 'Luna Pérez',
        'entregada_en': _inicio
            .subtract(const Duration(days: 2))
            .toIso8601String(),
        'estado': 'a_tiempo',
        'archivo_ruta': 'entregas/1/practica3.pdf',
        'archivo_tipo': 'application/pdf',
        'calificacion': 10.0,
        'retroalimentacion': 'Muy bien',
      },
      {
        'entrega_id': 2,
        'alumno_id': 12,
        'nombre': 'Bruno',
        'apellidos': 'Martínez Ríos',
        'entregada_en': _inicio
            .subtract(const Duration(hours: 3))
            .toIso8601String(),
        'estado': 'tardia',
        'archivo_ruta': null,
        'archivo_tipo': null,
        'calificacion': null,
        'retroalimentacion': null,
      },
    ],
  };

  static Json _alumno(
    int id,
    String nombre,
    String apellidos,
    int inscripcion, {
    double? parcial1,
  }) => {
    'alumno_id': id,
    'nombre': nombre,
    'apellidos': apellidos,
    'inscripcion_id': inscripcion,
    'parcial1': parcial1,
    'parcial2': null,
    'parcial3': null,
    'final': null,
  };

  List<Json> _de(int grupoId) {
    final lista = _alumnos[grupoId];
    if (lista == null) throw ApiError(404, 'Ese grupo no existe o no es tuyo');
    return lista;
  }

  @override
  Future<List<Json>> misGrupos() async => [for (final g in _grupos) Map.of(g)];

  @override
  Future<List<Json>> resumen(int grupoId) async {
    final g = _grupos.firstWhere((g) => g['grupo_id'] == grupoId);
    final notas = [
      for (final a in _de(grupoId))
        if (a['parcial1'] != null) a['parcial1'] as double,
    ];
    final promedio = notas.isEmpty
        ? null
        : notas.reduce((a, b) => a + b) / notas.length;
    return [
      {
        'periodo': g['periodo'],
        'materia_clave': g['materia_clave'],
        'materia': g['materia'],
        'alumnos': _de(grupoId).length,
        'promedio': promedio,
        'pct_aprobados': notas.isEmpty
            ? null
            : 100 * notas.where((n) => n >= 6).length / notas.length,
        'pct_asistencia': 92.5,
        'actualizado_en': _inicio.toIso8601String(),
      },
    ];
  }

  @override
  Future<List<Json>> alumnos(int grupoId) async => [
    for (final a in _de(grupoId)) Map.of(a),
  ];

  @override
  Future<Json> calificar(int inscripcionId, String tipo, double valor) async {
    for (final lista in _alumnos.values) {
      for (final a in lista) {
        if (a['inscripcion_id'] != inscripcionId) continue;
        if (a[tipo] != null) {
          throw ApiError(409, 'Esa calificación ya estaba registrada');
        }
        a[tipo] = valor;
        return {
          'calificacion_id': _siguienteId++,
          'inscripcion_id': inscripcionId,
          'tipo': tipo,
          'valor': valor,
          'validada': false,
        };
      }
    }
    throw ApiError(404, 'Esa inscripción no existe o no es de tus grupos');
  }

  @override
  Future<List<Json>> asistencia(int grupoId, DateTime fecha) async {
    final dia = _asistencias[grupoId]?[fechaIso(fecha)] ?? {};
    return [
      for (final a in _de(grupoId))
        {
          'alumno_id': a['alumno_id'],
          'nombre': a['nombre'],
          'apellidos': a['apellidos'],
          'estado': dia[a['alumno_id']],
        },
    ];
  }

  @override
  Future<Json> pasarLista(
    int grupoId,
    DateTime fecha,
    Map<int, String> estados,
  ) async {
    final ids = {for (final a in _de(grupoId)) a['alumno_id']};
    if (!estados.keys.every(ids.contains)) {
      throw ApiError(404, 'Un alumno no está inscrito en el grupo');
    }
    _asistencias.putIfAbsent(grupoId, () => {})[fechaIso(fecha)] = {
      ...?_asistencias[grupoId]?[fechaIso(fecha)],
      ...estados,
    };
    return {
      'grupo_id': grupoId,
      'fecha': fechaIso(fecha),
      'registradas': estados.length,
    };
  }

  @override
  Future<List<Json>> tareas(int grupoId) async {
    _de(grupoId);
    return [
      for (final t in _tareas.reversed)
        if (t['grupo_id'] == grupoId)
          {
            ...t,
            'entregas': _entregas[t['tarea_id']]?.length ?? 0,
            'sin_calificar':
                _entregas[t['tarea_id']]
                    ?.where((e) => e['calificacion'] == null)
                    .length ??
                0,
          },
    ];
  }

  @override
  Future<Json> crearTarea(int grupoId, Json tarea) async {
    _de(grupoId);
    final limite = DateTime.parse('${tarea['fecha_limite']}');
    final margen = (tarea['margen_tardia_horas'] as num?)?.toDouble() ?? 48;
    final nueva = <String, dynamic>{
      'tarea_id': _siguienteId++,
      'grupo_id': grupoId,
      'titulo': tarea['titulo'],
      'descripcion': tarea['descripcion'],
      'fecha_limite': limite.toIso8601String(),
      'margen_tardia_horas': margen,
      'cierre_entrega': limite
          .add(Duration(minutes: (margen * 60).round()))
          .toIso8601String(),
    };
    _tareas.add(nueva);
    return Map.of(nueva);
  }

  @override
  Future<List<Json>> entregas(int tareaId) async => [
    for (final e in _entregas[tareaId] ?? <Json>[]) Map.of(e),
  ];

  @override
  Future<Json> calificarEntrega(
    int entregaId,
    double calificacion,
    String? retroalimentacion,
  ) async {
    for (final lista in _entregas.values) {
      for (final e in lista) {
        if (e['entrega_id'] != entregaId) continue;
        e['calificacion'] = calificacion;
        e['retroalimentacion'] = retroalimentacion;
        return {
          'entrega_id': entregaId,
          'calificacion': calificacion,
          'retroalimentacion': retroalimentacion,
        };
      }
    }
    throw ApiError(404, 'Esa entrega no existe o no es de tus grupos');
  }
}
