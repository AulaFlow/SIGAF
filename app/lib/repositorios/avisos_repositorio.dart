import 'alumno_repositorio.dart';

typedef AvisoJson = Map<String, dynamic>;

abstract class AvisosRepositorio {
  Future<Resultado> listar();
  Future<List<AvisoJson>> grupos();
  Future<AvisoJson> publicar({
    required String titulo,
    required String cuerpo,
    int? grupoId,
  });
}

bool puedePublicarAvisos(String rol) =>
    rol == 'profesor' || rol == 'admin' || rol == 'administrador';
