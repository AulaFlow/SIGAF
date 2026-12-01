import 'examenes_repositorio.dart';

export 'examenes_repositorio.dart' show Json, idDe, listaDe;

const intervaloMensajes = Duration(seconds: 5);

abstract class MensajesRepositorio {
  Future<List<Json>> conversaciones();
  Future<Json> abrirGrupo(int grupoId);
  Future<Json> abrirDirectaConProfesor(int profesorId);
  Future<Json> abrirDirectaConAlumno(int alumnoId);
  Future<List<Json>> mensajes(int conversacionId, {int despuesDe = 0});
  Future<Json> enviar(int conversacionId, String cuerpo);
  Future<void> marcarLeido(int conversacionId);

  Future<List<Json>> misProfesores();
  Future<List<Json>> misAlumnos();
}
