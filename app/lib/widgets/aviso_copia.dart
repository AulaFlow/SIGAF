import 'package:material_ui/material_ui.dart';

import '../servicios/api_cliente.dart';

// D20: cuando un fragmento no responde, la API responde con datos de su copia
// (y lo marca) o con 503 y un mensaje que dice qué pasó.

/// Texto para mostrar un error: si es de un fragmento caído, el de la API.
String textoDeError(Object? e) =>
    e is ApiError && codigosDeFragmento.contains(e.codigo) && e.detalle != null
    ? e.detalle!
    : '$e';

/// Pone arriba de [child] la barra de "dato de la copia" mientras la última
/// lectura haya venido de una copia.
class ConAvisoCopia extends StatelessWidget {
  final Widget child;
  const ConAvisoCopia({super.key, required this.child});
  @override
  Widget build(BuildContext context) => Column(
    children: [
      ValueListenableBuilder<String?>(
        valueListenable: ApiCliente.avisoCopia,
        builder: (_, aviso, _) => aviso == null
            ? const SizedBox.shrink()
            : Material(
                color: const Color(0xfffff3cd),
                child: SafeArea(
                  bottom: false,
                  child: ListTile(
                    dense: true,
                    leading: const Icon(Icons.history),
                    title: Text(aviso),
                  ),
                ),
              ),
      ),
      Expanded(child: child),
    ],
  );
}
