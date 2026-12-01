import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';

import 'archivo_io.dart' if (dart.library.html) 'archivo_web.dart' as almacen;
import 'camara.dart';

const tamanoMaximo = 52428800; // 50 MB, igual que el CHECK de la base

const tiposMime = {
  'pdf': 'application/pdf',
  'doc': 'application/msword',
  'docx':
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'xls': 'application/vnd.ms-excel',
  'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  'ppt': 'application/vnd.ms-powerpoint',
  'pptx':
      'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  'txt': 'text/plain',
  'csv': 'text/csv',
  'zip': 'application/zip',
  'png': 'image/png',
  'jpg': 'image/jpeg',
  'jpeg': 'image/jpeg',
  'gif': 'image/gif',
  'webp': 'image/webp',
};

class ArchivoElegido {
  final String nombre;
  final Uint8List bytes;
  const ArchivoElegido(this.nombre, this.bytes);

  int get tamano => bytes.length;
  String get extension =>
      nombre.contains('.') ? nombre.split('.').last.toLowerCase() : '';
  String get tipo => tiposMime[extension] ?? 'application/octet-stream';
  bool get esImagen => tipo.startsWith('image/');
}

/// Solo letras, números, guion, guion bajo y punto (lo que acepta la API en
/// archivo_ruta), sin ".." y de largo razonable.
String nombreSeguro(String nombre) {
  final limpio = nombre
      .replaceAll(RegExp(r'[^A-Za-z0-9_.\-]'), '_')
      .replaceAll(RegExp(r'\.{2,}'), '.');
  return limpio.length > 120 ? limpio.substring(limpio.length - 120) : limpio;
}

class Archivos {
  ArchivoElegido _validar(ArchivoElegido a) {
    if (a.tamano == 0) throw Exception('El archivo está vacío');
    if (a.tamano > tamanoMaximo) throw Exception('El archivo pasa de 50 MB');
    return a;
  }

  /// Cualquier archivo (PDF, Word, imagen, ...). null si el usuario cancela.
  Future<ArchivoElegido?> elegir() async {
    final f = await FilePicker.pickFile();
    if (f == null) return null;
    return _validar(ArchivoElegido(f.name, await f.readAsBytes()));
  }

  /// Foto con la cámara (Android; pide el permiso como en las entregas).
  Future<ArchivoElegido?> foto() async {
    final f = await Camara().elegir(camara: true);
    if (f == null) return null;
    return _validar(ArchivoElegido(f.name, await f.readAsBytes()));
  }

  /// Guarda el archivo en el dispositivo y regresa los metadatos que pide la
  /// API (archivo_ruta, archivo_tamano_bytes, archivo_tipo). Como en las
  /// entregas, a la API solo viajan los metadatos. En web no se guarda copia.
  Future<Map<String, dynamic>> guardar(
    String carpeta,
    String id,
    ArchivoElegido a,
  ) async {
    final ruta =
        '$carpeta/$id/${DateTime.now().millisecondsSinceEpoch}_${nombreSeguro(a.nombre)}';
    if (!kIsWeb) {
      final dir = await getApplicationDocumentsDirectory();
      await almacen.guardar('${dir.path}/$ruta', a.bytes);
    }
    return {
      'archivo_ruta': ruta,
      'archivo_tamano_bytes': a.tamano,
      'archivo_tipo': a.tipo,
    };
  }
}
