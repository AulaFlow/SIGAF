typedef Json = Map<String, dynamic>;

int idDe(dynamic valor) => valor is int ? valor : int.parse('$valor');

List<Json> listaDe(dynamic valor) =>
    (valor as List? ?? []).map((e) => Map<String, dynamic>.from(e as Map)).toList();

abstract class ExamenesRepositorio {
  Future<List<Json>> misExamenes();
  Future<Json> detalle(int examenId);
  Future<Json> contestar(int examenId, Map<int, Set<int>> respuestas);
  Future<Json> entregar(int examenId, Json archivo);

  Future<List<Json>> misGrupos();
  Future<List<Json>> examenesDeGrupo(int grupoId);
  Future<Json> crear(int grupoId, Json examen);
  Future<List<Json>> resultados(int examenId);
  Future<Json> calificar(
    int entregaExamenId,
    double calificacion,
    String? retroalimentacion,
  );
}
