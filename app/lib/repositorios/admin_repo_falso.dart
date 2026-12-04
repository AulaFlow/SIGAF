import '../servicios/api_cliente.dart';
import 'admin_repositorio.dart';

/// Datos de demostración (DEMO=true) y de las pruebas. Imita las reglas de la
/// API que le importan a la app: correo repetido 409, cupo menor que los
/// inscritos 409, id que no existe 404, páginas por id.
class AdminRepoFalso implements AdminRepositorio {
  int _siguiente = 100;

  final _carreras = <Json>[
    {
      'carrera_id': 1,
      'clave': 'CCB-ISC',
      'nombre': 'Ing. en Sistemas',
      'centro_academico_id': 1,
    },
    {
      'carrera_id': 2,
      'clave': 'CCEA-LCD',
      'nombre': 'Lic. en Ciencia de Datos',
      'centro_academico_id': 2,
    },
  ];

  final _periodos = <Json>[
    {
      'periodo_id': 1,
      'clave': '2026-2',
      'fecha_inicio': '2026-08-10',
      'fecha_fin': '2026-12-11',
    },
  ];

  final _materias = <Json>[
    {
      'materia_id': 1,
      'carrera_id': 1,
      'clave': 'PM',
      'nombre': 'Programación móvil',
      'creditos': 8,
      'semestre_sugerido': 7,
    },
    {
      'materia_id': 2,
      'carrera_id': 1,
      'clave': 'BDD',
      'nombre': 'Bases de datos distribuidas',
      'creditos': 8,
      'semestre_sugerido': 7,
    },
  ];

  final _alumnos = <Json>[
    {
      'alumno_id': 1,
      'usuario_id': 11,
      'correo': 'ana.luna@sigaf.test',
      'activo': true,
      'carrera_id': 1,
      'carrera': 'Ing. en Sistemas',
      'centro_academico_id': 1,
      'semestre': 7,
    },
    {
      'alumno_id': 2,
      'usuario_id': 12,
      'correo': 'bruno.rios@sigaf.test',
      'activo': true,
      'carrera_id': 1,
      'carrera': 'Ing. en Sistemas',
      'centro_academico_id': 1,
      'semestre': 7,
    },
    {
      'alumno_id': 3,
      'usuario_id': 13,
      'correo': 'carla.vega@sigaf.test',
      'activo': false,
      'carrera_id': 2,
      'carrera': 'Lic. en Ciencia de Datos',
      'centro_academico_id': 2,
      'semestre': 3,
    },
  ];

  final _nombres = <int, List<String>>{
    1: ['Ana', 'Luna Pérez'],
    2: ['Bruno', 'Martínez Ríos'],
    3: ['Carla', 'Ortiz Vega'],
  };

  final _profesores = <Json>[
    {
      'profesor_id': 1,
      'usuario_id': 21,
      'correo': 'prof.diaz@sigaf.test',
      'activo': true,
      'centro_academico_id': 1,
      'num_empleado': 'E-001',
      'nombre': 'Laura',
      'apellidos': 'Díaz',
    },
    {
      'profesor_id': 2,
      'usuario_id': 22,
      'correo': 'prof.mora@sigaf.test',
      'activo': true,
      'centro_academico_id': 2,
      'num_empleado': 'E-002',
      'nombre': 'Mario',
      'apellidos': 'Mora',
    },
  ];

  final _grupos = <Json>[
    {
      'grupo_id': 1,
      'materia_id': 1,
      'materia': 'Programación móvil',
      'periodo_id': 1,
      'periodo': '2026-2',
      'profesor_id': 1,
      'profesor': 'Laura Díaz',
      'centro_academico_id': 1,
      'clave': '7A',
      'cupo': 30,
      'inscritos': 2,
      'horarios': <Json>[
        {
          'horario_id': 1,
          'dia_semana': 1,
          'hora_inicio': '07:00:00',
          'hora_fin': '09:00:00',
          'aula': 'B-12',
        },
      ],
    },
  ];

  final _inscripciones = <String>{'1-1', '2-1'};

  List<Json> _pagina(List<Json> todos, String id, int desde) => [
    for (final x in todos)
      if ((x[id] as int) > desde) Map.of(x),
  ].take(paginaAdmin).toList();

  Json _buscar(List<Json> lista, String id, int valor, String que) =>
      lista.firstWhere(
        (x) => x[id] == valor,
        orElse: () => throw ApiError(404, '$que no existe'),
      );

  void _correoLibre(String? correo, [int? usuarioId]) {
    if (correo == null) return;
    final todos = [..._alumnos, ..._profesores];
    if (todos.any(
      (x) => x['correo'] == correo && x['usuario_id'] != usuarioId,
    )) {
      throw ApiError(409, 'Ese correo ya está registrado');
    }
  }

  @override
  Future<List<Json>> carreras() async => [for (final c in _carreras) Map.of(c)];

  @override
  Future<List<Json>> periodos() async => [for (final p in _periodos) Map.of(p)];

  @override
  Future<List<Json>> materias() async => [for (final m in _materias) Map.of(m)];

  @override
  Future<List<Json>> alumnos({
    bool? activo,
    int? carreraId,
    int desde = 0,
  }) async => _pagina(
    [
      for (final a in _alumnos)
        if ((activo == null || a['activo'] == activo) &&
            (carreraId == null || a['carrera_id'] == carreraId))
          a,
    ],
    'alumno_id',
    desde,
  );

  @override
  Future<Json> alumno(int alumnoId) async =>
      Map.of(_buscar(_alumnos, 'alumno_id', alumnoId, 'El alumno'));

  @override
  Future<Json> datosAlumno(int alumnoId) async {
    final a = _buscar(_alumnos, 'alumno_id', alumnoId, 'El alumno');
    final n = _nombres[alumnoId] ?? ['', ''];
    return {
      'alumno_id': a['alumno_id'],
      'matricula': 'a' * 64,
      'nombre': n[0],
      'apellidos': n[1],
    };
  }

  @override
  Future<Json> crearAlumno(Json datos) async {
    _correoLibre(datos['correo'] as String?);
    final carrera = _buscar(
      _carreras,
      'carrera_id',
      datos['carrera_id'] as int,
      'La carrera',
    );
    final id = _siguiente++;
    _alumnos.add({
      'alumno_id': id,
      'usuario_id': id + 1000,
      'correo': datos['correo'],
      'activo': true,
      'carrera_id': carrera['carrera_id'],
      'carrera': carrera['nombre'],
      'centro_academico_id': carrera['centro_academico_id'],
      'semestre': datos['semestre'],
    });
    _nombres[id] = ['${datos['nombre']}', '${datos['apellidos']}'];
    return {
      'alumno_id': id,
      'usuario_id': id + 1000,
      'centro_academico_id': carrera['centro_academico_id'],
    };
  }

  @override
  Future<Json> cambiarAlumno(int alumnoId, Json cambios) async {
    final a = _buscar(_alumnos, 'alumno_id', alumnoId, 'El alumno');
    _correoLibre(cambios['correo'] as String?, a['usuario_id'] as int);
    for (final k in ['correo', 'activo', 'semestre']) {
      if (cambios.containsKey(k)) a[k] = cambios[k];
    }
    if (cambios.containsKey('nombre')) {
      _nombres[alumnoId] = ['${cambios['nombre']}', '${cambios['apellidos']}'];
    }
    return Map.of(a);
  }

  @override
  Future<List<Json>> profesores({
    bool? activo,
    int? centroId,
    int desde = 0,
  }) async => _pagina(
    [
      for (final p in _profesores)
        if ((activo == null || p['activo'] == activo) &&
            (centroId == null || p['centro_academico_id'] == centroId))
          p,
    ],
    'profesor_id',
    desde,
  );

  @override
  Future<Json> crearProfesor(Json datos) async {
    _correoLibre(datos['correo'] as String?);
    final id = _siguiente++;
    _profesores.add({
      'profesor_id': id,
      'usuario_id': id + 2000,
      'correo': datos['correo'],
      'activo': true,
      'centro_academico_id': datos['centro_academico_id'],
      'num_empleado': datos['num_empleado'],
      'nombre': datos['nombre'],
      'apellidos': datos['apellidos'],
    });
    return {
      'profesor_id': id,
      'usuario_id': id + 2000,
      'centro_academico_id': datos['centro_academico_id'],
    };
  }

  @override
  Future<Json> cambiarProfesor(int profesorId, Json cambios) async {
    final p = _buscar(_profesores, 'profesor_id', profesorId, 'El profesor');
    _correoLibre(cambios['correo'] as String?, p['usuario_id'] as int);
    for (final k in [
      'correo',
      'activo',
      'num_empleado',
      'nombre',
      'apellidos',
    ]) {
      if (cambios.containsKey(k)) p[k] = cambios[k];
    }
    return Map.of(p);
  }

  @override
  Future<List<Json>> grupos({int? periodoId, int desde = 0}) async => _pagina(
    [
      for (final g in _grupos)
        if (periodoId == null || g['periodo_id'] == periodoId) g,
    ],
    'grupo_id',
    desde,
  );

  Json _copiaGrupo(Json g) => {
    ...g,
    'horarios': [for (final h in listaDe(g['horarios'])) Map.of(h)],
  };

  @override
  Future<Json> grupo(int grupoId) async =>
      _copiaGrupo(_buscar(_grupos, 'grupo_id', grupoId, 'El grupo'));

  @override
  Future<Json> crearGrupo(Json datos) async {
    final materia = _buscar(
      _materias,
      'materia_id',
      datos['materia_id'] as int,
      'La materia',
    );
    final periodo = _buscar(
      _periodos,
      'periodo_id',
      datos['periodo_id'] as int,
      'El periodo',
    );
    final profe = _buscar(
      _profesores,
      'profesor_id',
      datos['profesor_id'] as int,
      'El profesor',
    );
    final g = <String, dynamic>{
      'grupo_id': _siguiente++,
      'materia_id': materia['materia_id'],
      'materia': materia['nombre'],
      'periodo_id': periodo['periodo_id'],
      'periodo': periodo['clave'],
      'profesor_id': profe['profesor_id'],
      'profesor': '${profe['nombre']} ${profe['apellidos']}',
      'centro_academico_id': profe['centro_academico_id'],
      'clave': datos['clave'],
      'cupo': datos['cupo'],
      'inscritos': 0,
      'horarios': <Json>[],
    };
    _grupos.add(g);
    return _copiaGrupo(g);
  }

  @override
  Future<Json> cambiarGrupo(int grupoId, Json cambios) async {
    final g = _buscar(_grupos, 'grupo_id', grupoId, 'El grupo');
    final cupo = cambios['cupo'] as int?;
    if (cupo != null && cupo < (g['inscritos'] as int)) {
      throw ApiError(409, 'El cupo no puede ser menor que los inscritos');
    }
    if (cambios['profesor_id'] != null) {
      final p = _buscar(
        _profesores,
        'profesor_id',
        cambios['profesor_id'] as int,
        'El profesor',
      );
      if (p['centro_academico_id'] != g['centro_academico_id']) {
        throw ApiError(404, 'El profesor no es del centro del grupo');
      }
      g['profesor_id'] = p['profesor_id'];
      g['profesor'] = '${p['nombre']} ${p['apellidos']}';
    }
    for (final k in ['clave', 'cupo']) {
      if (cambios.containsKey(k)) g[k] = cambios[k];
    }
    return _copiaGrupo(g);
  }

  @override
  Future<Json> agregarHorario(int grupoId, Json horario) async {
    final g = _buscar(_grupos, 'grupo_id', grupoId, 'El grupo');
    final h = {'horario_id': _siguiente++, 'aula': null, ...horario};
    (g['horarios'] as List).add(h);
    return Map.of(h);
  }

  @override
  Future<Json> inscribir(int alumnoId, int grupoId) async {
    _buscar(_alumnos, 'alumno_id', alumnoId, 'El alumno');
    final g = _buscar(_grupos, 'grupo_id', grupoId, 'El grupo');
    if (!_inscripciones.add('$alumnoId-$grupoId')) {
      throw ApiError(409, 'El alumno ya está inscrito en ese grupo');
    }
    if ((g['inscritos'] as int) >= (g['cupo'] as int)) {
      _inscripciones.remove('$alumnoId-$grupoId');
      throw ApiError(409, 'El grupo ya no tiene cupo');
    }
    g['inscritos'] = (g['inscritos'] as int) + 1;
    return {
      'inscripcion_id': _siguiente++,
      'alumno_id': alumnoId,
      'grupo_id': grupoId,
    };
  }
}
