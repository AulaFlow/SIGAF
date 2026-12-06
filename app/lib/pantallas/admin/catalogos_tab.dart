import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../../widgets/aviso_copia.dart';
import '../../widgets/estado.dart';
import '../examenes/comun_examenes.dart';
import 'comun_admin.dart';

/// Carreras, materias y periodos: solo consulta. La API no tiene permiso de
/// escritura en los catálogos (05_seguridad.sql), así que aquí no se editan.
class CatalogosTab extends StatefulWidget {
  const CatalogosTab({super.key});

  @override
  State<CatalogosTab> createState() => _CatalogosTabState();
}

class _CatalogosTabState extends State<CatalogosTab> {
  late Future<List<List<Json>>> futuro;

  @override
  void initState() {
    super.initState();
    futuro = cargar();
  }

  Future<List<List<Json>>> cargar() {
    final repo = context.read<AdminRepositorio>();
    return Future.wait([repo.carreras(), repo.materias(), repo.periodos()]);
  }

  void recargar() => setState(() {
    futuro = cargar();
  });

  Widget seccion(String titulo, IconData icono, List<Widget> filas) =>
      ExpansionTile(
        initiallyExpanded: true,
        leading: Icon(icono, color: azul),
        title: Text('$titulo (${filas.length})'),
        children: filas,
      );

  @override
  Widget build(BuildContext context) => FutureBuilder<List<List<Json>>>(
    future: futuro,
    builder: (context, snap) {
      if (snap.connectionState != ConnectionState.done) {
        return const Center(child: CircularProgressIndicator());
      }
      if (snap.hasError) {
        return MensajeError(
          texto: textoDeError(snap.error),
          reintentar: recargar,
        );
      }
      final [carreras, materias, periodos] = snap.data!;
      final centros = centrosDeCarreras(carreras);
      return ListView(
        padding: const EdgeInsets.all(8),
        children: [
          const Padding(
            padding: EdgeInsets.all(8),
            child: Text(
              'Solo consulta: los catálogos se cargan desde la base.',
              style: TextStyle(color: gris),
            ),
          ),
          seccion('Carreras', Icons.account_balance_rounded, [
            for (final c in carreras)
              ListTile(
                title: Text('${c['clave']} · ${c['nombre']}'),
                subtitle: Text(
                  'Centro ${nombreCentro(centros, c['centro_academico_id'])}',
                ),
              ),
          ]),
          seccion('Materias', Icons.menu_book_rounded, [
            for (final m in materias)
              ListTile(
                title: Text('${m['clave']} · ${m['nombre']}'),
                subtitle: Text(
                  '${m['creditos']} créditos · semestre sugerido '
                  '${m['semestre_sugerido'] ?? '—'}',
                ),
              ),
          ]),
          seccion('Periodos', Icons.date_range_rounded, [
            for (final p in periodos)
              ListTile(
                title: Text('${p['clave']}'),
                subtitle: Text('${p['fecha_inicio']} a ${p['fecha_fin']}'),
              ),
          ]),
        ],
      );
    },
  );
}
