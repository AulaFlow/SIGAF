import '../servicios/api_cliente.dart';
import 'alumno_repositorio.dart';
import 'avisos_repositorio.dart';

class AvisosRepoFalso implements AvisosRepositorio {
  final String rol;
  final bool sinConexion;
  int _siguiente = 3;
  final _avisos = <AvisoJson>[
    {
      'aviso_id': 2,
      'grupo_id': 1,
      'origen': 'Ingeniería de Datos I · 7A',
      'titulo': 'Entrega del proyecto final',
      'cuerpo': 'Consulta las indicaciones para la entrega del proyecto.',
      'publicado_en': '2026-12-06T18:00:00Z',
      'autor': 'Docente de prueba',
    },
    {
      'aviso_id': 1,
      'grupo_id': null,
      'origen': 'General',
      'titulo': 'Calendario académico',
      'cuerpo': 'Revisa el calendario de evaluaciones del periodo.',
      'publicado_en': '2026-12-05T18:00:00Z',
      'autor': 'Administración',
    },
  ];
  AvisosRepoFalso({required this.rol, this.sinConexion = false});

  @override
  Future<Resultado> listar() async => Resultado(
    _avisos.take(20).map((e) => AvisoJson.from(e)).toList(),
    offline: sinConexion,
    fecha: sinConexion ? '2026-12-06T18:00:00Z' : null,
  );

  @override
  Future<List<AvisoJson>> grupos() async => rol == 'profesor'
      ? [
          {'grupo_id': 1, 'materia': 'Ingeniería de Datos I', 'grupo': '7A'},
        ]
      : [];

  @override
  Future<AvisoJson> publicar({
    required String titulo,
    required String cuerpo,
    int? grupoId,
  }) async {
    if (!puedePublicarAvisos(rol)) throw ApiError(403, 'No tienes permiso');
    if (sinConexion) throw ApiError(503, 'Servicio no disponible');
    if (rol == 'profesor' && grupoId != 1) {
      throw ApiError(404, 'Grupo no disponible');
    }
    if (rol != 'profesor' && grupoId != null) {
      throw ApiError(403, 'Solo avisos generales');
    }
    final t = titulo.trim();
    final c = cuerpo.trim();
    if (t.isEmpty ||
        t.runes.length > 150 ||
        c.isEmpty ||
        c.runes.length > 4000) {
      throw ApiError(422, 'Revisa título y cuerpo');
    }
    final aviso = <String, dynamic>{
      'aviso_id': _siguiente++,
      'grupo_id': grupoId,
      'origen': grupoId == null ? 'General' : 'Ingeniería de Datos I · 7A',
      'titulo': t,
      'cuerpo': c,
      'publicado_en': DateTime.now().toUtc().toIso8601String(),
      'autor': grupoId == null ? 'Administración' : 'Docente de prueba',
    };
    _avisos.insert(0, aviso);
    return AvisoJson.from(aviso);
  }
}
