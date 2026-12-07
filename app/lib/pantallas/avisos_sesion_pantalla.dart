import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../config.dart';
import '../repositorios/avisos_repo_api.dart';
import '../repositorios/avisos_repo_falso.dart';
import '../repositorios/avisos_repositorio.dart';
import '../repositorios/profesor_repositorio.dart';
import '../servicios/sesion.dart';
import 'avisos_pantalla.dart';

/// Identifica una cache por cuenta, rol y servidor. El JWT nunca es una clave
/// de almacenamiento. Si falta una identidad utilizable no se guarda cache.
/// La autorizacion real siempre la aplica la API, no esta lectura del JWT.
String? claveCacheAvisos(String? token, String rol) {
  try {
    if (token == null) return null;
    final partes = token.split('.');
    if (partes.length != 3) return null;
    final json = jsonDecode(
      utf8.decode(base64Url.decode(base64Url.normalize(partes[1]))),
    );
    if (json is! Map) return null;
    final sub = json['sub'];
    if (sub == null || '$sub'.trim().isEmpty) return null;
    final identidad = jsonEncode([
      apiUrl,
      rol,
      json['iss'],
      sub,
      json['centro_id'],
      json['centro'],
      json['fragmento'],
      json['usuario_id'],
    ]);
    return 'avisos_${base64Url.encode(utf8.encode(identidad))}';
  } catch (_) {
    return null;
  }
}

/// Conecta la pantalla independiente con los repositorios de la sesion activa.
class AvisosSesionPantalla extends StatefulWidget {
  const AvisosSesionPantalla({super.key});

  @override
  State<AvisosSesionPantalla> createState() => _AvisosSesionState();
}

class _AvisosSesionState extends State<AvisosSesionPantalla> {
  AvisosRepositorio? _repo;
  String? _rol;
  String? _token;

  @override
  Widget build(BuildContext context) {
    final sesion = context.watch<Sesion>();
    if (!sesion.activa) {
      _repo = null;
      return Scaffold(
        appBar: AppBar(title: const Text('Avisos')),
        body: const Center(child: Text('Inicia sesion para consultar avisos')),
      );
    }
    final rol = sesion.rol ?? 'alumno';
    final token = sesion.api.token;
    if (_repo == null || _rol != rol || _token != token) {
      _rol = rol;
      _token = token;
      _repo = demo
          ? AvisosRepoFalso(rol: rol)
          : AvisosRepoApi(
              sesion.api,
              sesion.local,
              rol: rol,
              claveCache: claveCacheAvisos(token, rol),
              profesor: rol == 'profesor'
                  ? context.read<ProfesorRepositorio>()
                  : null,
            );
    }
    return AvisosPantalla(key: ObjectKey(_repo), repositorio: _repo!, rol: rol);
  }
}
