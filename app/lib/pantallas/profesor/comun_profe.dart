import 'package:material_ui/material_ui.dart';

import '../../widgets/aviso_copia.dart';
import '../../widgets/estado.dart';

/// Espera un Future y muestra: cargando, el error con "Reintentar", o el
/// contenido. Lo usan todas las pestañas del profe.
class Cargar<T> extends StatelessWidget {
  final Future<T> futuro;
  final VoidCallback reintentar;
  final Widget Function(BuildContext context, T datos) builder;

  const Cargar({
    super.key,
    required this.futuro,
    required this.reintentar,
    required this.builder,
  });

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
    future: futuro,
    builder: (context, snap) {
      if (snap.connectionState != ConnectionState.done) {
        return const Center(child: CircularProgressIndicator());
      }
      if (snap.hasError) {
        return MensajeError(
          texto: textoDeError(snap.error),
          reintentar: reintentar,
        );
      }
      return builder(context, snap.data as T);
    },
  );
}

String nombreCompleto(Map<String, dynamic> a) =>
    '${a['apellidos']} ${a['nombre']}';

/// Lee una calificación de 0 a 10 (acepta coma o punto). null si no es válida.
double? leerCalificacion(String texto) {
  final n = double.tryParse(texto.trim().replaceAll(',', '.'));
  if (n == null || n < 0 || n > 10) return null;
  return n;
}
