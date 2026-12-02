import '../servicios/api_cliente.dart';
import 'profesor_repositorio.dart';

class ProfesorRepoApi implements ProfesorRepositorio {
  final ApiCliente api;
  ProfesorRepoApi(this.api);

  Future<Json> _objeto(String metodo, String ruta, [Json? cuerpo]) async =>
      Map<String, dynamic>.from(await api.request(metodo, ruta, cuerpo));

  @override
  Future<List<Json>> misGrupos() async =>
      listaDe(await api.request('GET', '/profesor/grupos'));

  @override
  Future<List<Json>> resumen(int grupoId) async =>
      listaDe(await api.request('GET', '/profesor/grupos/$grupoId/resumen'));

  @override
  Future<List<Json>> alumnos(int grupoId) async =>
      listaDe(await api.request('GET', '/profesor/grupos/$grupoId/alumnos'));

  @override
  Future<Json> calificar(int inscripcionId, String tipo, double valor) =>
      _objeto('POST', '/profesor/calificaciones', {
        'inscripcion_id': inscripcionId,
        'tipo': tipo,
        'valor': valor,
      });

  @override
  Future<List<Json>> asistencia(int grupoId, DateTime fecha) async => listaDe(
    await api.request(
      'GET',
      '/profesor/grupos/$grupoId/asistencias?fecha=${fechaIso(fecha)}',
    ),
  );

  @override
  Future<Json> pasarLista(
    int grupoId,
    DateTime fecha,
    Map<int, String> estados,
  ) => _objeto('PUT', '/profesor/grupos/$grupoId/asistencias', {
    'fecha': fechaIso(fecha),
    'registros': [
      for (final e in estados.entries) {'alumno_id': e.key, 'estado': e.value},
    ],
  });

  @override
  Future<List<Json>> tareas(int grupoId) async =>
      listaDe(await api.request('GET', '/profesor/grupos/$grupoId/tareas'));

  @override
  Future<Json> crearTarea(int grupoId, Json tarea) =>
      _objeto('POST', '/profesor/grupos/$grupoId/tareas', tarea);

  @override
  Future<List<Json>> entregas(int tareaId) async =>
      listaDe(await api.request('GET', '/profesor/tareas/$tareaId/entregas'));

  @override
  Future<Json> calificarEntrega(
    int entregaId,
    double calificacion,
    String? retroalimentacion,
  ) => _objeto('PUT', '/profesor/entregas/$entregaId/calificacion', {
    'calificacion': calificacion,
    'retroalimentacion': retroalimentacion,
  });
}
