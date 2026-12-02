import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../examenes/comun_examenes.dart';
import 'comun_profe.dart';
import 'entregas_tarea_pantalla.dart';
import 'nueva_tarea_pantalla.dart';

/// Tareas del grupo, de la más reciente a la más vieja. "Nueva tarea" la crea;
/// tocar una abre sus entregas para calificarlas.
class TareasTab extends StatefulWidget {
  final int grupoId;
  const TareasTab({super.key, required this.grupoId});

  @override
  State<TareasTab> createState() => _TareasTabState();
}

class _TareasTabState extends State<TareasTab> {
  late Future<List<Json>> futuro;

  @override
  void initState() {
    super.initState();
    futuro = context.read<ProfesorRepositorio>().tareas(widget.grupoId);
  }

  void recargar() => setState(() {
    futuro = context.read<ProfesorRepositorio>().tareas(widget.grupoId);
  });

  Future<void> nueva() async {
    final creada = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => NuevaTareaPantalla(grupoId: widget.grupoId),
      ),
    );
    if (creada == true && mounted) {
      avisar(context, 'Tarea creada');
      recargar();
    }
  }

  Future<void> abrir(Json t) async {
    await Navigator.of(
      context,
    ).push(MaterialPageRoute(builder: (_) => EntregasTareaPantalla(tarea: t)));
    if (mounted) recargar();
  }

  Widget tarjeta(Json t) {
    final cierre = leerFecha(t['cierre_entrega']);
    final abierta = cierre == null || DateTime.now().isBefore(cierre);
    final sinCalificar = numeroDe(t['sin_calificar']) ?? 0;
    return Tarjeta(
      onTap: () => abrir(t),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.assignment_rounded, color: violeta),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  '${t['titulo']}',
                  style: const TextStyle(
                    color: oscuro,
                    fontWeight: FontWeight.bold,
                    fontSize: 16,
                  ),
                ),
              ),
              Etiqueta(abierta ? 'Abierta' : 'Cerrada', abierta ? azul : gris),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'Límite ${formatoFecha(t['fecha_limite'])} · '
            'tardías hasta ${formatoFecha(t['cierre_entrega'])}',
            style: const TextStyle(color: gris, fontSize: 13),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              Etiqueta(
                '${t['entregas']} entregas',
                verde,
                icono: Icons.inbox_rounded,
              ),
              if (sinCalificar > 0)
                Etiqueta(
                  '${formatoNota(sinCalificar)} sin calificar',
                  naranja,
                  icono: Icons.pending_actions_rounded,
                ),
            ],
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      Cargar<List<Json>>(
        futuro: futuro,
        reintentar: recargar,
        builder: (context, tareas) => ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
          children: [
            if (tareas.isEmpty)
              const Vacio(
                Icons.assignment_outlined,
                'Este grupo aún no tiene tareas.\nCrea una con "Nueva tarea".',
              )
            else
              for (final t in tareas) ...[
                tarjeta(t),
                const SizedBox(height: 12),
              ],
          ],
        ),
      ),
      Positioned(
        right: 16,
        bottom: 16,
        child: FloatingActionButton.extended(
          heroTag: 'nueva-tarea',
          onPressed: nueva,
          icon: const Icon(Icons.add_rounded),
          label: const Text('Nueva tarea'),
        ),
      ),
    ],
  );
}
