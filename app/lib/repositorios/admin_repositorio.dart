import 'examenes_repositorio.dart';

export 'examenes_repositorio.dart' show Json, idDe, listaDe;

/// Lo que usa el módulo del administrador (rutas /admin del #62).
/// "Eliminar" es dar de baja: PATCH con activo false (la API no borra nada).
/// Las listas se piden por páginas: [desde] es el último id recibido.
abstract class AdminRepositorio {
  Future<List<Json>> carreras();
  Future<List<Json>> periodos();
  Future<List<Json>> materias();

  Future<List<Json>> alumnos({bool? activo, int? carreraId, int desde = 0});
  Future<Json> alumno(int alumnoId);
  Future<Json> datosAlumno(int alumnoId);
  Future<Json> crearAlumno(Json datos);
  Future<Json> cambiarAlumno(int alumnoId, Json cambios);

  Future<List<Json>> profesores({bool? activo, int? centroId, int desde = 0});
  Future<Json> crearProfesor(Json datos);
  Future<Json> cambiarProfesor(int profesorId, Json cambios);

  Future<List<Json>> grupos({int? periodoId, int desde = 0});
  Future<Json> grupo(int grupoId);
  Future<Json> crearGrupo(Json datos);
  Future<Json> cambiarGrupo(int grupoId, Json cambios);
  Future<Json> agregarHorario(int grupoId, Json horario);
  Future<Json> inscribir(int alumnoId, int grupoId);
}

/// Tamaño de página que pide la app (la API acepta hasta 200).
const paginaAdmin = 50;

const diasSemana = [
  'Lunes',
  'Martes',
  'Miércoles',
  'Jueves',
  'Viernes',
  'Sábado',
  'Domingo',
];

String nombreDia(dynamic dia) {
  final n = int.tryParse('$dia') ?? 0;
  return n >= 1 && n <= 7 ? diasSemana[n - 1] : '—';
}

/// "07:00:00" -> "07:00"
String hora(dynamic valor) {
  final t = '${valor ?? ''}';
  return t.length >= 5 ? t.substring(0, 5) : t;
}
