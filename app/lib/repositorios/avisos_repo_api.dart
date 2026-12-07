import '../servicios/almacen_local.dart';
import '../servicios/api_cliente.dart';
import 'alumno_repositorio.dart';
import 'avisos_repositorio.dart';
import 'profesor_repositorio.dart';

class AvisosRepoApi implements AvisosRepositorio {
  final ApiCliente api;
  final AlmacenLocal local;
  final String rol;
  final String? claveCache;
  final ProfesorRepositorio? profesor;

  /// La clave debe identificar de manera estable y exclusiva al usuario y rol.
  /// No usar el token ni una clave compartida entre cuentas.
  AvisosRepoApi(
    this.api,
    this.local, {
    required this.rol,
    required this.claveCache,
    this.profesor,
  });

  @override
  Future<Resultado> listar() async {
    final token = api.token;
    if (token == null) throw ApiError(401, 'Inicia sesión');
    List<AvisoJson> items;
    try {
      final r = await api.request('GET', '/avisos');
      items = (r as List).map((e) => AvisoJson.from(e as Map)).toList();
      if (items.any((e) => e['aviso_id'] == null)) {
        throw ApiError(422, 'La API no devolvió aviso_id');
      }
    } on ApiError catch (e) {
      if (e.status != 0 && e.status != 503) rethrow;
      if (api.token != token) throw ApiError(401, 'La sesión cambió');
      final clave = claveCache;
      if (clave == null) rethrow;
      final c = await local.leer(clave);
      if (api.token != token) throw ApiError(401, 'La sesión cambió');
      if (c == null) rethrow;
      return Resultado(
        _ordenar(
          (c['items'] as List).map((e) => AvisoJson.from(e as Map)).toList(),
        ),
        offline: true,
        fecha: c['fecha'] as String?,
      );
    }
    if (api.token != token) throw ApiError(401, 'La sesión cambió');
    // La caché no debe impedir consultar una respuesta válida del servidor.
    try {
      final clave = claveCache;
      if (clave != null && ApiCliente.avisoCopia.value == null) {
        await local.guardar(clave, items, 'aviso_id');
      }
    } catch (_) {
      // Un fallo de almacenamiento no convierte una lectura en fallo de red.
    }
    if (api.token != token) throw ApiError(401, 'La sesión cambió');
    return Resultado(_ordenar(items));
  }

  @override
  Future<List<AvisoJson>> grupos() async {
    if (rol != 'profesor' || profesor == null) return [];
    return profesor!.misGrupos();
  }

  @override
  Future<AvisoJson> publicar({
    required String titulo,
    required String cuerpo,
    int? grupoId,
  }) async {
    if (!puedePublicarAvisos(rol)) throw ApiError(403, 'No tienes permiso');
    if (rol == 'profesor' && (grupoId == null || grupoId <= 0)) {
      throw ApiError(422, 'Selecciona uno de tus grupos');
    }
    if (rol != 'profesor' && grupoId != null) {
      throw ApiError(403, 'Administración solo publica avisos generales');
    }
    final ruta = rol == 'profesor'
        ? '/avisos/grupos/$grupoId'
        : '/avisos/generales';
    return AvisoJson.from(
      await api.request('POST', ruta, {
        'titulo': titulo.trim(),
        'cuerpo': cuerpo.trim(),
      }) as Map,
    );
  }
}

List<AvisoJson> _ordenar(List<AvisoJson> items) {
  DateTime fecha(AvisoJson a) =>
      DateTime.tryParse('${a['publicado_en']}') ??
      DateTime.fromMillisecondsSinceEpoch(0, isUtc: true);
  items.sort((a, b) {
    final porFecha = fecha(b).compareTo(fecha(a));
    if (porFecha != 0) return porFecha;
    final idA = int.tryParse('${a['aviso_id']}') ?? 0;
    final idB = int.tryParse('${b['aviso_id']}') ?? 0;
    return idB.compareTo(idA);
  });
  return items.take(20).toList();
}
