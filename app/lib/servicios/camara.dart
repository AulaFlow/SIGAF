import 'package:flutter/foundation.dart';
import 'package:image_picker/image_picker.dart';
import 'package:permission_handler/permission_handler.dart';

class Camara {
  final picker = ImagePicker();
  Future<XFile?> elegir({bool camara = false}) async {
    if (camara && !kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      final p = await Permission.camera.request();
      if (p.isPermanentlyDenied) await openAppSettings();
      if (p.isGranted) {
        try {
          return await picker.pickImage(
            source: ImageSource.camera,
            maxWidth: 1600,
            imageQuality: 80,
          );
        } catch (_) {}
      }
    }
    return picker.pickImage(source: ImageSource.gallery);
  }
}
