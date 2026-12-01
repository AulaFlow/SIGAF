import '../servicios/api_cliente.dart';
import 'mensajes_repositorio.dart';

/// Mensajería de la demo. Hay un solo alumno ("Alumno de prueba", id 1) y la
/// profesora de la demo es "Ana López Ruiz" (id 5). Cada mensaje guarda quién
/// lo mandó, así el profe y el alumno ven el chat cada quien desde su lado.
class MensajesRepoFalso implements MensajesRepositorio {
  /// El rol de la sesión actual ('alumno' o 'profesor'), lo pone main.dart.
  final String Function() rol;
  MensajesRepoFalso(this.rol);

  static const alumnoDemo = 1;
  static const profeDemo = 5;
  static const profesores = {5: 'Ana López Ruiz', 6: 'Luis Martínez Soto'};
  static const alumnos = {1: 'Alumno de prueba', 2: 'Sofía Hernández Gil'};

  int _siguiente = 100;
  final _leidoHasta = <String, int>{};

  final _conversaciones = <Json>[
    {
      'conversacion_id': 1,
      'tipo': 'grupo',
      'grupo_id': 1,
      'titulo': 'Programación móvil · PM-7A',
    },
    {
      'conversacion_id': null,
      'tipo': 'grupo',
      'grupo_id': 2,
      'titulo': 'Bases de datos distribuidas · BDD-7A',
    },
    {
      'conversacion_id': 3,
      'tipo': 'directa',
      'alumno_id': alumnoDemo,
      'profesor_id': profeDemo,
    },
  ];

  /// remitente: 'profesor', 'alumno' (el de la demo) u 'otro' (otro alumno).
  final _mensajes = <int, List<Json>>{
    1: [
      {
        'mensaje_id': 1,
        'remitente': 'profesor',
        'cuerpo': 'Recuerden que el viernes es la entrega.',
        'enviado_en': '2026-12-01T15:00:00Z',
      },
      {
        'mensaje_id': 2,
        'remitente': 'otro',
        'cuerpo': '¿Se puede entregar en PDF?',
        'enviado_en': '2026-12-01T15:05:00Z',
      },
    ],
    3: [
      {
        'mensaje_id': 3,
        'remitente': 'profesor',
        'cuerpo': 'Hola, ¿tienes dudas del parcial?',
        'enviado_en': '2026-12-01T15:10:00Z',
      },
    ],
  };

  bool get _esProfe => rol() == 'profesor';
  String get _yo => _esProfe ? 'profesor' : 'alumno';

  bool _laVeo(Json c) {
    if (c['tipo'] == 'grupo') return true;
    return _esProfe
        ? c['profesor_id'] == profeDemo
        : c['alumno_id'] == alumnoDemo;
  }

  String _titulo(Json c) {
    if (c['tipo'] == 'grupo') return '${c['titulo']}';
    return _esProfe
        ? alumnos[c['alumno_id']] ?? 'Alumno'
        : profesores[c['profesor_id']] ?? 'Profesor';
  }

  Json _visible(Json m) {
    final remitente = m['remitente'];
    final mio = remitente == _yo;
    final String autor;
    if (mio) {
      autor = 'Tú';
    } else if (remitente == 'profesor') {
      autor = profesores[profeDemo]!;
    } else if (remitente == 'alumno') {
      autor = _esProfe ? alumnos[alumnoDemo]! : 'Compañero';
    } else {
      autor = _esProfe ? alumnos[2]! : 'Compañero';
    }
    return {
      'mensaje_id': m['mensaje_id'],
      'cuerpo': m['cuerpo'],
      'enviado_en': m['enviado_en'],
      'es_mio': mio,
      'de_profesor': remitente == 'profesor',
      'autor': autor,
    };
  }

  Json _resumen(Json c) {
    final id = c['conversacion_id'] as int?;
    final lista = id == null ? <Json>[] : (_mensajes[id] ?? <Json>[]);
    final hasta = id == null ? 0 : (_leidoHasta['$_yo-$id'] ?? 0);
    return {
      ...c,
      'titulo': _titulo(c),
      'ultimo_mensaje': lista.isEmpty ? null : lista.last['cuerpo'],
      'ultimo_enviado_en': lista.isEmpty ? null : lista.last['enviado_en'],
      'no_leidos': lista
          .where(
            (m) => m['remitente'] != _yo && (m['mensaje_id'] as int) > hasta,
          )
          .length,
    };
  }

  @override
  Future<List<Json>> conversaciones() async => [
    for (final c in _conversaciones)
      if (_laVeo(c)) _resumen(c),
  ];

  @override
  Future<Json> abrirGrupo(int grupoId) async {
    final c = _conversaciones.firstWhere(
      (c) => c['tipo'] == 'grupo' && c['grupo_id'] == grupoId,
      orElse: () => throw ApiError(404, 'El grupo no existe o no es tuyo'),
    );
    c['conversacion_id'] ??= _siguiente++;
    return _resumen(c);
  }

  Future<Json> _directa(int alumnoId, int profesorId) async {
    for (final c in _conversaciones) {
      if (c['tipo'] == 'directa' &&
          c['alumno_id'] == alumnoId &&
          c['profesor_id'] == profesorId) {
        return _resumen(c);
      }
    }
    final nueva = <String, dynamic>{
      'conversacion_id': _siguiente++,
      'tipo': 'directa',
      'alumno_id': alumnoId,
      'profesor_id': profesorId,
    };
    _conversaciones.add(nueva);
    return _resumen(nueva);
  }

  @override
  Future<Json> abrirDirectaConProfesor(int profesorId) =>
      _directa(alumnoDemo, profesorId);

  @override
  Future<Json> abrirDirectaConAlumno(int alumnoId) =>
      _directa(alumnoId, profeDemo);

  @override
  Future<List<Json>> mensajes(int conversacionId, {int despuesDe = 0}) async => [
    for (final m in _mensajes[conversacionId] ?? <Json>[])
      if ((m['mensaje_id'] as int) > despuesDe) _visible(m),
  ];

  @override
  Future<Json> enviar(int conversacionId, String cuerpo) async {
    final m = <String, dynamic>{
      'mensaje_id': _siguiente++,
      'remitente': _yo,
      'cuerpo': cuerpo,
      'enviado_en': DateTime.now().toUtc().toIso8601String(),
    };
    _mensajes.putIfAbsent(conversacionId, () => []).add(m);
    return _visible(m);
  }

  @override
  Future<void> marcarLeido(int conversacionId) async {
    final lista = _mensajes[conversacionId] ?? <Json>[];
    if (lista.isNotEmpty) {
      _leidoHasta['$_yo-$conversacionId'] = lista.last['mensaje_id'] as int;
    }
  }

  @override
  Future<List<Json>> misProfesores() async => [
    {'id': 5, 'nombre': profesores[5], 'detalle': 'Programación móvil'},
    {'id': 6, 'nombre': profesores[6], 'detalle': 'Bases de datos distribuidas'},
  ];

  @override
  Future<List<Json>> misAlumnos() async => [
    {'id': 1, 'nombre': alumnos[1], 'detalle': 'Programación móvil · PM-7A'},
    {'id': 2, 'nombre': alumnos[2], 'detalle': 'Programación móvil · PM-7A'},
  ];
}
