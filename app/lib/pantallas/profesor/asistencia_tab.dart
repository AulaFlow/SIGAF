import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../examenes/comun_examenes.dart';
import 'comun_profe.dart';

/// Pasar lista de un día (hoy por defecto) o corregir la de un día anterior.
/// La API no acepta fechas futuras.
class AsistenciaTab extends StatefulWidget {
  final int grupoId;
  const AsistenciaTab({super.key, required this.grupoId});

  @override
  State<AsistenciaTab> createState() => _AsistenciaTabState();
}

class _AsistenciaTabState extends State<AsistenciaTab> {
  DateTime fecha = DateUtils.dateOnly(DateTime.now());
  late Future<List<Json>> futuro;
  final estados = <int, String>{};
  bool guardando = false;

  @override
  void initState() {
    super.initState();
    futuro = cargar();
  }

  Future<List<Json>> cargar() async {
    final lista = await context.read<ProfesorRepositorio>().asistencia(
      widget.grupoId,
      fecha,
    );
    estados
      ..clear()
      ..addAll({
        for (final a in lista)
          idDe(a['alumno_id']): '${a['estado'] ?? 'presente'}',
      });
    return lista;
  }

  void recargar() => setState(() => futuro = cargar());

  Future<void> elegirFecha() async {
    final hoy = DateUtils.dateOnly(DateTime.now());
    final elegida = await showDatePicker(
      context: context,
      initialDate: fecha,
      firstDate: hoy.subtract(const Duration(days: 365)),
      lastDate: hoy,
    );
    if (elegida == null || !mounted) return;
    fecha = elegida;
    recargar();
  }

  Future<void> guardar() async {
    if (estados.isEmpty) return;
    setState(() => guardando = true);
    try {
      final r = await context.read<ProfesorRepositorio>().pasarLista(
        widget.grupoId,
        fecha,
        Map.of(estados),
      );
      if (!mounted) return;
      avisar(context, 'Lista guardada: ${r['registradas']} alumnos');
      recargar();
    } catch (e) {
      if (mounted) avisar(context, '$e', error: true);
    } finally {
      if (mounted) setState(() => guardando = false);
    }
  }

  static Color color(String estado) => switch (estado) {
    'presente' => verde,
    'retardo' => naranja,
    'falta' => rojo,
    _ => cian,
  };

  Widget fila(Json a) {
    final id = idDe(a['alumno_id']);
    final actual = estados[id] ?? 'presente';
    return Tarjeta(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  nombreCompleto(a),
                  style: const TextStyle(
                    color: oscuro,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              if (a['estado'] == null)
                const Etiqueta('Sin registrar', gris)
              else
                const Etiqueta('Guardada', azul, icono: Icons.check_rounded),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              for (final e in estadosAsistencia)
                ChoiceChip(
                  key: Key('asistencia-$id-$e'),
                  label: Text(e[0].toUpperCase() + e.substring(1)),
                  selected: actual == e,
                  selectedColor: color(e).withValues(alpha: 0.18),
                  onSelected: guardando
                      ? null
                      : (_) => setState(() => estados[id] = e),
                ),
            ],
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Cargar<List<Json>>(
    futuro: futuro,
    reintentar: recargar,
    builder: (context, alumnos) => ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: guardando ? null : elegirFecha,
                icon: const Icon(Icons.calendar_month_rounded),
                label: Text('Día: ${formatoFecha(fecha).split(' ').first}'),
              ),
            ),
            const SizedBox(width: 10),
            FilledButton.icon(
              onPressed: guardando || alumnos.isEmpty ? null : guardar,
              icon: const Icon(Icons.save_rounded),
              label: const Text('Guardar lista'),
            ),
          ],
        ),
        const SizedBox(height: 6),
        const Text(
          'Los que no tienen registro aparecen como "Presente". Si ya había '
          'lista ese día, guardar la corrige.',
          style: TextStyle(color: gris, fontSize: 12),
        ),
        const SizedBox(height: 12),
        if (alumnos.isEmpty)
          const Vacio(Icons.people_outline, 'Este grupo no tiene alumnos')
        else
          for (final a in alumnos) ...[fila(a), const SizedBox(height: 10)],
      ],
    ),
  );
}
