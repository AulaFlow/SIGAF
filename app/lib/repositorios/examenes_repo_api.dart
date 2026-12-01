import '../servicios/api_cliente.dart';
import 'examenes_repositorio.dart';

class ExamenesRepoApi implements ExamenesRepositorio {
  final ApiCliente api;
  ExamenesRepoApi(this.api);

  @override
  Future<List<Json>> misExamenes() async =>
      listaDe(await api.request('GET', '/alumno/examenes'));

  @override
  Future<Json> detalle(int examenId) async => Map<String, dynamic>.from(
    await api.request('GET', '/alumno/examenes/$examenId'),
  );

  @override
  Future<Json> contestar(int examenId, Map<int, Set<int>> respuestas) async =>
      Map<String, dynamic>.from(
        await api.request('POST', '/alumno/examenes/$examenId/intento', {
          'respuestas': [
            for (final r in respuestas.entries)
              if (r.value.isNotEmpty)
                {'pregunta_id': r.key, 'opciones': r.value.toList()},
          ],
        }),
      );

  @override
  Future<Json> entregar(int examenId, Json archivo) async =>
      Map<String, dynamic>.from(
        await api.request(
          'POST',
          '/alumno/examenes/$examenId/entrega',
          archivo,
        ),
      );

  @override
  Future<List<Json>> misGrupos() async =>
      listaDe(await api.request('GET', '/profesor/grupos'));

  @override
  Future<List<Json>> examenesDeGrupo(int grupoId) async =>
      listaDe(await api.request('GET', '/profesor/grupos/$grupoId/examenes'));

  @override
  Future<Json> crear(int grupoId, Json examen) async =>
      Map<String, dynamic>.from(
        await api.request('POST', '/profesor/grupos/$grupoId/examenes', examen),
      );

  @override
  Future<List<Json>> resultados(int examenId) async =>
      listaDe(await api.request('GET', '/profesor/examenes/$examenId/resultados'));

  @override
  Future<Json> calificar(
    int entregaExamenId,
    double calificacion,
    String? retroalimentacion,
  ) async => Map<String, dynamic>.from(
    await api.request(
      'PUT',
      '/profesor/entregas-examen/$entregaExamenId/calificacion',
      {'calificacion': calificacion, 'retroalimentacion': retroalimentacion},
    ),
  );
}
