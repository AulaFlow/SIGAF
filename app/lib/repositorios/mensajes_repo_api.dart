import '../servicios/api_cliente.dart';
import 'mensajes_repositorio.dart';

class MensajesRepoApi implements MensajesRepositorio {
  final ApiCliente api;
  MensajesRepoApi(this.api);

  Future<Json> _uno(String method, String ruta, [Json? cuerpo]) async =>
      Map<String, dynamic>.from(await api.request(method, ruta, cuerpo));

  @override
  Future<List<Json>> conversaciones() async =>
      listaDe(await api.request('GET', '/mensajes/conversaciones'));

  @override
  Future<Json> abrirGrupo(int grupoId) => _uno('POST', '/mensajes/grupos/$grupoId');

  @override
  Future<Json> abrirDirectaConProfesor(int profesorId) =>
      _uno('POST', '/mensajes/directas/profesores/$profesorId');

  @override
  Future<Json> abrirDirectaConAlumno(int alumnoId) =>
      _uno('POST', '/mensajes/directas/alumnos/$alumnoId');

  @override
  Future<List<Json>> mensajes(int conversacionId, {int despuesDe = 0}) async =>
      listaDe(
        await api.request(
          'GET',
          '/mensajes/conversaciones/$conversacionId/mensajes?despues_de=$despuesDe',
        ),
      );

  @override
  Future<Json> enviar(int conversacionId, String cuerpo) => _uno(
    'POST',
    '/mensajes/conversaciones/$conversacionId/mensajes',
    {'cuerpo': cuerpo},
  );

  @override
  Future<void> marcarLeido(int conversacionId) async {
    await api.request('POST', '/mensajes/conversaciones/$conversacionId/leido');
  }

  @override
  Future<List<Json>> misProfesores() async {
    final materias = listaDe(await api.request('GET', '/alumno/materias'));
    final porId = <int, Json>{};
    for (final m in materias) {
      final p = Map<String, dynamic>.from(m['profesor'] as Map);
      final id = idDe(p['profesor_id']);
      final actual = porId[id];
      if (actual == null) {
        porId[id] = {
          'id': id,
          'nombre': '${p['nombre']} ${p['apellidos']}',
          'detalle': '${m['materia']}',
        };
      } else {
        actual['detalle'] = '${actual['detalle']}, ${m['materia']}';
      }
    }
    return porId.values.toList();
  }

  @override
  Future<List<Json>> misAlumnos() async {
    final grupos = listaDe(await api.request('GET', '/profesor/grupos'));
    final porId = <int, Json>{};
    for (final g in grupos) {
      final alumnos = listaDe(
        await api.request('GET', '/profesor/grupos/${g['grupo_id']}/alumnos'),
      );
      for (final a in alumnos) {
        final id = idDe(a['alumno_id']);
        porId.putIfAbsent(
          id,
          () => {
            'id': id,
            'nombre': '${a['nombre']} ${a['apellidos']}',
            'detalle': '${g['materia']} · ${g['clave']}',
          },
        );
      }
    }
    final lista = porId.values.toList()
      ..sort((a, b) => '${a['nombre']}'.compareTo('${b['nombre']}'));
    return lista;
  }
}
