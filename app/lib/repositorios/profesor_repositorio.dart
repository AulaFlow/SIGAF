import 'examenes_repositorio.dart';

export 'examenes_repositorio.dart' show Json, idDe, listaDe;

/// Lo que usa el módulo del profesor. Todo se limita a SUS grupos: la API toma
/// el profesor del token, nunca de la petición.
abstract class ProfesorRepositorio {
  Future<List<Json>> misGrupos();
  Future<List<Json>> resumen(int grupoId);
  Future<List<Json>> alumnos(int grupoId);
  Future<Json> calificar(int inscripcionId, String tipo, double valor);
  Future<List<Json>> asistencia(int grupoId, DateTime fecha);
  Future<Json> pasarLista(
    int grupoId,
    DateTime fecha,
    Map<int, String> estados,
  );
  Future<List<Json>> tareas(int grupoId);
  Future<Json> crearTarea(int grupoId, Json tarea);
  Future<List<Json>> entregas(int tareaId);
  Future<Json> calificarEntrega(
    int entregaId,
    double calificacion,
    String? retroalimentacion,
  );
}

/// Los estados del CHECK de asistencia (db/01), en el orden en que se muestran.
const estadosAsistencia = ['presente', 'retardo', 'falta', 'justificada'];

/// Los tipos del CHECK de calificacion (db/01).
const tiposCalificacion = ['parcial1', 'parcial2', 'parcial3', 'final'];

String nombreTipo(String tipo) => switch (tipo) {
  'parcial1' => 'Parcial 1',
  'parcial2' => 'Parcial 2',
  'parcial3' => 'Parcial 3',
  _ => 'Final',
};

/// AAAA-MM-DD del día local (la API compara con el día de Aguascalientes).
String fechaIso(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-'
    '${d.month.toString().padLeft(2, '0')}-'
    '${d.day.toString().padLeft(2, '0')}';
