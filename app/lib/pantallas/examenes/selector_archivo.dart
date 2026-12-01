import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import '../../servicios/archivos.dart';
import 'comun_examenes.dart';

class SelectorArchivo extends StatefulWidget {
  final ArchivoElegido? valor;
  final ValueChanged<ArchivoElegido?> alCambiar;
  final bool habilitado;
  final String texto;

  const SelectorArchivo({
    super.key,
    required this.valor,
    required this.alCambiar,
    this.habilitado = true,
    this.texto = 'Elige un archivo (PDF, Word, imagen, etc.) de hasta 50 MB',
  });

  @override
  State<SelectorArchivo> createState() => _SelectorArchivoState();
}

class _SelectorArchivoState extends State<SelectorArchivo> {
  final archivos = Archivos();
  bool ocupado = false;

  bool get tieneCamara =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  Future<void> elegir(bool usarCamara) async {
    if (ocupado) return;
    setState(() => ocupado = true);
    try {
      final a = usarCamara ? await archivos.foto() : await archivos.elegir();
      if (a != null) widget.alCambiar(a);
    } catch (e) {
      if (mounted) avisar(context, '$e', error: true);
    } finally {
      if (mounted) setState(() => ocupado = false);
    }
  }

  IconData icono(ArchivoElegido a) {
    if (a.esImagen) return Icons.image_rounded;
    if (a.extension == 'pdf') return Icons.picture_as_pdf_rounded;
    return Icons.description_rounded;
  }

  @override
  Widget build(BuildContext context) {
    final valor = widget.valor;
    final activo = widget.habilitado && !ocupado;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (valor == null)
          Container(
            padding: const EdgeInsets.all(20),
            decoration: BoxDecoration(
              color: fondo,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: const Color(0xFFCBD5E1)),
            ),
            child: Column(
              children: [
                const Icon(Icons.upload_file_rounded, size: 40, color: gris),
                const SizedBox(height: 6),
                Text(
                  widget.texto,
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: gris),
                ),
              ],
            ),
          )
        else
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: fondo,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: const Color(0xFFCBD5E1)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (valor.esImagen) ...[
                  ClipRRect(
                    borderRadius: BorderRadius.circular(10),
                    child: SizedBox(
                      height: 200,
                      child: Image.memory(valor.bytes, fit: BoxFit.contain),
                    ),
                  ),
                  const SizedBox(height: 10),
                ],
                Row(
                  children: [
                    Icon(icono(valor), color: violeta, size: 30),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            valor.nombre,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              color: oscuro,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          Text(
                            tamano(valor.tamano),
                            style: const TextStyle(color: gris, fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      tooltip: 'Quitar archivo',
                      onPressed: activo ? () => widget.alCambiar(null) : null,
                      icon: const Icon(Icons.close_rounded),
                    ),
                  ],
                ),
              ],
            ),
          ),
        const SizedBox(height: 12),
        Wrap(
          spacing: 10,
          runSpacing: 10,
          children: [
            OutlinedButton.icon(
              onPressed: activo ? () => elegir(false) : null,
              icon: const Icon(Icons.attach_file_rounded),
              label: Text(valor == null ? 'Elegir archivo' : 'Cambiar archivo'),
            ),
            if (tieneCamara)
              OutlinedButton.icon(
                onPressed: activo ? () => elegir(true) : null,
                icon: const Icon(Icons.photo_camera_outlined),
                label: const Text('Tomar foto'),
              ),
          ],
        ),
      ],
    );
  }
}
