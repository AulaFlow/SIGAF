import '../servicios/api_cliente.dart';
import 'admin_repositorio.dart';

class AdminRepoApi implements AdminRepositorio {
  final ApiCliente api;
  AdminRepoApi(this.api);

  Future<List<Json>> _lista(String ruta, Map<String, Object?> filtros) async {
    final q = [
      for (final f in filtros.entries)
        if (f.value != null)
          '${f.key}=${Uri.encodeQueryComponent('${f.value}')}',
    ].join('&');
    return listaDe(await api.request('GET', q.isEmpty ? ruta : '$ruta?$q'));
  }

  Future<Json> _objeto(String metodo, String ruta, [Json? cuerpo]) async =>
      Map<String, dynamic>.from(await api.request(metodo, ruta, cuerpo));

  @override
  Future<List<Json>> carreras() => _lista('/admin/carreras', {});

  @override
  Future<List<Json>> periodos() => _lista('/admin/periodos', {});

  @override
  Future<List<Json>> materias() => _lista('/admin/materias', {});

  @override
  Future<List<Json>> alumnos({bool? activo, int? carreraId, int desde = 0}) =>
      _lista('/admin/alumnos', {
        'activo': activo,
        'carrera_id': carreraId,
        'desde': desde,
        'limite': paginaAdmin,
      });

  @override
  Future<Json> alumno(int alumnoId) =>
      _objeto('GET', '/admin/alumnos/$alumnoId');

  @override
  Future<Json> datosAlumno(int alumnoId) =>
      _objeto('GET', '/admin/alumnos/$alumnoId/datos');

  @override
  Future<Json> crearAlumno(Json datos) =>
      _objeto('POST', '/admin/alumnos', datos);

  @override
  Future<Json> cambiarAlumno(int alumnoId, Json cambios) =>
      _objeto('PATCH', '/admin/alumnos/$alumnoId', cambios);

  @override
  Future<List<Json>> profesores({bool? activo, int? centroId, int desde = 0}) =>
      _lista('/admin/profesores', {
        'activo': activo,
        'centro_academico_id': centroId,
        'desde': desde,
        'limite': paginaAdmin,
      });

  @override
  Future<Json> crearProfesor(Json datos) =>
      _objeto('POST', '/admin/profesores', datos);

  @override
  Future<Json> cambiarProfesor(int profesorId, Json cambios) =>
      _objeto('PATCH', '/admin/profesores/$profesorId', cambios);

  @override
  Future<List<Json>> grupos({int? periodoId, int desde = 0}) => _lista(
    '/admin/grupos',
    {'periodo_id': periodoId, 'desde': desde, 'limite': paginaAdmin},
  );

  @override
  Future<Json> grupo(int grupoId) => _objeto('GET', '/admin/grupos/$grupoId');

  @override
  Future<Json> crearGrupo(Json datos) =>
      _objeto('POST', '/admin/grupos', datos);

  @override
  Future<Json> cambiarGrupo(int grupoId, Json cambios) =>
      _objeto('PATCH', '/admin/grupos/$grupoId', cambios);

  @override
  Future<Json> agregarHorario(int grupoId, Json horario) =>
      _objeto('POST', '/admin/grupos/$grupoId/horarios', horario);

  @override
  Future<Json> inscribir(int alumnoId, int grupoId) => _objeto(
    'POST',
    '/admin/inscripciones',
    {'alumno_id': alumnoId, 'grupo_id': grupoId},
  );
}
