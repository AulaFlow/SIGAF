import '../servicios/api_cliente.dart';
import 'examenes_repositorio.dart';

class ExamenesRepoFalso implements ExamenesRepositorio {
  final DateTime _inicio = DateTime.now();
  final _intentos = <int, Map<int, Set<int>>>{};
  final _puntajes = <int, double>{};
  final _entregas = <int, Json>{};
  final _calificaciones = <int, Json>{};
  int _siguienteId = 10;

  late final List<Json> _examenes = <Json>[
    {
      'examen_id': 1,
      'grupo_id': 1,
      'tipo': 'en_linea',
      'titulo': 'Parcial 1: widgets',
      'materia': 'Programación móvil',
      'instrucciones': 'Lee con calma cada pregunta. Solo tienes un intento.',
      'abre_en': _inicio.subtract(const Duration(hours: 1)),
      'cierra_en': _inicio.add(const Duration(days: 2)),
      'preguntas': [
        {
          'pregunta_id': 1,
          'enunciado': '¿Qué widget no guarda estado propio?',
          'puntos': 1.0,
          'opciones': [
            {'opcion_id': 1, 'texto': 'StatelessWidget', 'es_correcta': true},
            {'opcion_id': 2, 'texto': 'StatefulWidget', 'es_correcta': false},
            {'opcion_id': 3, 'texto': 'State', 'es_correcta': false},
          ],
        },
        {
          'pregunta_id': 2,
          'enunciado': '¿Cuáles acomodan a sus hijos en una fila o columna?',
          'puntos': 2.0,
          'opciones': [
            {'opcion_id': 4, 'texto': 'Row', 'es_correcta': true},
            {'opcion_id': 5, 'texto': 'Column', 'es_correcta': true},
            {'opcion_id': 6, 'texto': 'Text', 'es_correcta': false},
            {'opcion_id': 7, 'texto': 'Icon', 'es_correcta': false},
          ],
        },
      ],
    },
    {
      'examen_id': 2,
      'grupo_id': 2,
      'tipo': 'archivo',
      'titulo': 'Examen práctico',
      'materia': 'Bases de datos distribuidas',
      'instrucciones': 'Resuélvelo en papel y sube una foto clara.',
      'abre_en': _inicio.subtract(const Duration(hours: 2)),
      'cierra_en': _inicio.add(const Duration(days: 1)),
      'preguntas': <Json>[],
      'archivo': {
        'archivo_ruta': 'examenes/grupo_2/examen_practico.jpg',
        'archivo_tamano_bytes': 245000,
        'archivo_tipo': 'image/jpeg',
      },
    },
    {
      'examen_id': 3,
      'grupo_id': 1,
      'tipo': 'en_linea',
      'titulo': 'Quiz de repaso',
      'materia': 'Programación móvil',
      'instrucciones': null,
      'abre_en': _inicio.add(const Duration(days: 3)),
      'cierra_en': _inicio.add(const Duration(days: 4)),
      'preguntas': [
        {
          'pregunta_id': 3,
          'enunciado': '¿Qué método reconstruye la pantalla?',
          'puntos': 1.0,
          'opciones': [
            {'opcion_id': 8, 'texto': 'setState', 'es_correcta': true},
            {'opcion_id': 9, 'texto': 'dispose', 'es_correcta': false},
          ],
        },
      ],
    },
  ];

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
      'inscritos': 3,
    },
  ];

  static const _alumnos = [
    ['Alumno', 'de prueba'],
    ['Ana', 'López Ruiz'],
    ['Luis', 'Martínez Soto'],
  ];

  Json _examen(int id) => _examenes.firstWhere(
    (e) => e['examen_id'] == id,
    orElse: () =>
        throw ApiError(404, 'El examen no existe o no es de tus grupos'),
  );

  String _estado(Json e) {
    final ahora = DateTime.now();
    if (ahora.isBefore(e['abre_en'] as DateTime)) return 'proximo';
    if (ahora.isAfter(e['cierra_en'] as DateTime)) return 'cerrado';
    return 'abierto';
  }

  bool _enviado(int id) =>
      _intentos.containsKey(id) || _entregas.containsKey(id);

  double? _puntaje(int id) =>
      _puntajes[id] ?? (_calificaciones[id]?['calificacion'] as double?);

  String _iso(dynamic fecha) => (fecha as DateTime).toUtc().toIso8601String();

  Set<int> _correctas(Json pregunta) => {
    for (final o in listaDe(pregunta['opciones']))
      if (o['es_correcta'] == true) o['opcion_id'] as int,
  };

  Json _resumen(Json e) {
    final id = e['examen_id'] as int;
    return {
      'examen_id': id,
      'tipo': e['tipo'],
      'titulo': e['titulo'],
      'materia': e['materia'],
      'abre_en': _iso(e['abre_en']),
      'cierra_en': _iso(e['cierra_en']),
      'estado': _estado(e),
      'enviado': _enviado(id),
      'puntaje': _puntaje(id),
    };
  }

  @override
  Future<List<Json>> misExamenes() async => [
    for (final e in _examenes.reversed) _resumen(e),
  ];

  @override
  Future<Json> detalle(int examenId) async {
    final e = _examen(examenId);
    final enviado = _intentos.containsKey(examenId);
    final estado = _estado(e);
    final elegidas = _intentos[examenId] ?? <int, Set<int>>{};
    final verPreguntas = enviado || estado == 'abierto';
    final entrega = _entregas[examenId];
    return {
      ..._resumen(e),
      'instrucciones': e['instrucciones'],
      'preguntas': [
        if (verPreguntas)
          for (final p in listaDe(e['preguntas']))
            {
              'pregunta_id': p['pregunta_id'],
              'enunciado': p['enunciado'],
              'puntos': p['puntos'],
              'varias_correctas': _correctas(p).length > 1,
              'opciones': [
                for (final o in listaDe(p['opciones']))
                  {
                    'opcion_id': o['opcion_id'],
                    'texto': o['texto'],
                    'es_correcta': enviado ? o['es_correcta'] : null,
                  },
              ],
              'elegidas': (elegidas[p['pregunta_id']] ?? <int>{}).toList(),
              'acertada': enviado
                  ? _iguales(elegidas[p['pregunta_id']] ?? <int>{}, _correctas(p))
                  : null,
            },
      ],
      'archivo': estado == 'proximo' ? null : e['archivo'],
      'mi_entrega': entrega == null
          ? null
          : {...entrega, ...?_calificaciones[examenId]},
    };
  }

  bool _iguales(Set<int> a, Set<int> b) =>
      a.length == b.length && a.containsAll(b);

  @override
  Future<Json> contestar(int examenId, Map<int, Set<int>> respuestas) async {
    final e = _examen(examenId);
    if (e['tipo'] != 'en_linea') {
      throw ApiError(409, 'Este examen se entrega como archivo');
    }
    if (_intentos.containsKey(examenId)) {
      throw ApiError(409, 'Ya contestaste este examen (solo hay un intento)');
    }
    if (_estado(e) != 'abierto') {
      throw ApiError(409, 'El examen no está abierto');
    }
    double total = 0;
    double ganados = 0;
    for (final p in listaDe(e['preguntas'])) {
      final puntos = (p['puntos'] as num).toDouble();
      total += puntos;
      if (_iguales(respuestas[p['pregunta_id']] ?? <int>{}, _correctas(p))) {
        ganados += puntos;
      }
    }
    _intentos[examenId] = {
      for (final r in respuestas.entries) r.key: {...r.value},
    };
    _puntajes[examenId] = total == 0
        ? 0.0
        : double.parse((ganados / total * 10).toStringAsFixed(2));
    return detalle(examenId);
  }

  @override
  Future<Json> entregar(int examenId, Json archivo) async {
    final e = _examen(examenId);
    if (e['tipo'] != 'archivo') {
      throw ApiError(409, 'Este examen se contesta en línea');
    }
    if (_entregas.containsKey(examenId)) {
      throw ApiError(409, 'Ya entregaste este examen');
    }
    if (_estado(e) != 'abierto') {
      throw ApiError(409, 'El examen no está abierto');
    }
    return _entregas[examenId] = {
      'entrega_examen_id': 100 + examenId,
      'examen_id': examenId,
      'entregada_en': DateTime.now().toUtc().toIso8601String(),
      ...archivo,
      'calificacion': null,
      'retroalimentacion': null,
    };
  }

  @override
  Future<List<Json>> misGrupos() async => List.of(_grupos);

  @override
  Future<List<Json>> examenesDeGrupo(int grupoId) async => [
    for (final e in _examenes.reversed)
      if (e['grupo_id'] == grupoId)
        {
          'examen_id': e['examen_id'],
          'tipo': e['tipo'],
          'titulo': e['titulo'],
          'abre_en': _iso(e['abre_en']),
          'cierra_en': _iso(e['cierra_en']),
          'preguntas': listaDe(e['preguntas']).length,
          'enviados': _enviado(e['examen_id'] as int) ? 1 : 0,
          'sin_calificar':
              _entregas.containsKey(e['examen_id']) &&
                  !_calificaciones.containsKey(e['examen_id'])
              ? 1
              : 0,
          'promedio': _puntaje(e['examen_id'] as int),
        },
  ];

  @override
  Future<Json> crear(int grupoId, Json examen) async {
    final grupo = _grupos.firstWhere((g) => g['grupo_id'] == grupoId);
    final id = _siguienteId++;
    var opcionId = id * 100;
    var preguntaId = id * 100;
    final preguntas = [
      for (final p in listaDe(examen['preguntas']))
        {
          'pregunta_id': preguntaId++,
          'enunciado': p['enunciado'],
          'puntos': p['puntos'],
          'opciones': [
            for (final o in listaDe(p['opciones']))
              {
                'opcion_id': opcionId++,
                'texto': o['texto'],
                'es_correcta': o['es_correcta'],
              },
          ],
        },
    ];
    final nuevo = <String, dynamic>{
      'examen_id': id,
      'grupo_id': grupoId,
      'tipo': examen['tipo'],
      'titulo': examen['titulo'],
      'materia': grupo['materia'],
      'instrucciones': examen['instrucciones'],
      'abre_en': DateTime.parse(examen['abre_en'] as String).toLocal(),
      'cierra_en': DateTime.parse(examen['cierra_en'] as String).toLocal(),
      'preguntas': preguntas,
      'archivo': examen['archivo'],
    };
    _examenes.add(nuevo);
    return {
      'examen_id': id,
      'grupo_id': grupoId,
      'tipo': nuevo['tipo'],
      'titulo': nuevo['titulo'],
      'abre_en': examen['abre_en'],
      'cierra_en': examen['cierra_en'],
      'preguntas': preguntas.length,
    };
  }

  @override
  Future<List<Json>> resultados(int examenId) async {
    final e = _examen(examenId);
    final entrega = _entregas[examenId];
    return [
      for (var i = 0; i < _alumnos.length; i++)
        if (i == 0)
          {
            'alumno_id': 1,
            'nombre': _alumnos[0][0],
            'apellidos': _alumnos[0][1],
            'enviado_en': _intentos.containsKey(examenId)
                ? _iso(DateTime.now())
                : entrega?['entregada_en'],
            'puntaje': _puntaje(examenId),
            if (e['tipo'] == 'archivo' && entrega != null) ...{
              'entrega_examen_id': entrega['entrega_examen_id'],
              'archivo_ruta': entrega['archivo_ruta'],
              'archivo_tipo': entrega['archivo_tipo'],
              'retroalimentacion':
                  _calificaciones[examenId]?['retroalimentacion'],
            },
          }
        else
          {
            'alumno_id': i + 1,
            'nombre': _alumnos[i][0],
            'apellidos': _alumnos[i][1],
            'enviado_en': null,
            'puntaje': null,
          },
    ];
  }

  @override
  Future<Json> calificar(
    int entregaExamenId,
    double calificacion,
    String? retroalimentacion,
  ) async {
    final examenId = entregaExamenId - 100;
    if (!_entregas.containsKey(examenId)) {
      throw ApiError(404, 'La entrega no existe o no es de tus grupos');
    }
    _calificaciones[examenId] = {
      'calificacion': calificacion,
      'retroalimentacion': retroalimentacion,
    };
    return {
      'entrega_examen_id': entregaExamenId,
      'examen_id': examenId,
      ..._calificaciones[examenId]!,
    };
  }
}
