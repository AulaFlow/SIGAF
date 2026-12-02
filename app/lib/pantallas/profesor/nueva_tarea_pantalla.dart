import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../examenes/comun_examenes.dart';

/// Crear una tarea: título, descripción, fecha límite y margen de entrega
/// tardía (si se deja vacío, la base pone 48 h; decisión 13).
class NuevaTareaPantalla extends StatefulWidget {
  final int grupoId;
  const NuevaTareaPantalla({super.key, required this.grupoId});

  @override
  State<NuevaTareaPantalla> createState() => _NuevaTareaState();
}

class _NuevaTareaState extends State<NuevaTareaPantalla> {
  final form = GlobalKey<FormState>();
  final titulo = TextEditingController();
  final descripcion = TextEditingController();
  final margen = TextEditingController();
  DateTime limite = DateUtils.dateOnly(DateTime.now())
      .add(const Duration(days: 7, hours: 23, minutes: 59));
  bool guardando = false;

  @override
  void dispose() {
    titulo.dispose();
    descripcion.dispose();
    margen.dispose();
    super.dispose();
  }

  Future<void> elegirLimite() async {
    final hoy = DateUtils.dateOnly(DateTime.now());
    final dia = await showDatePicker(
      context: context,
      initialDate: limite,
      firstDate: hoy,
      lastDate: hoy.add(const Duration(days: 365)),
    );
    if (dia == null || !mounted) return;
    final hora = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(limite),
    );
    if (!mounted) return;
    final h = hora ?? TimeOfDay.fromDateTime(limite);
    setState(() {
      limite = DateTime(dia.year, dia.month, dia.day, h.hour, h.minute);
    });
  }

  Future<void> guardar() async {
    if (!form.currentState!.validate()) return;
    setState(() => guardando = true);
    final horas = int.tryParse(margen.text.trim());
    try {
      await context.read<ProfesorRepositorio>().crearTarea(widget.grupoId, {
        'titulo': titulo.text.trim(),
        if (descripcion.text.trim().isNotEmpty)
          'descripcion': descripcion.text.trim(),
        // Con zona (UTC): la API exige fecha con zona para no adivinarla.
        'fecha_limite': limite.toUtc().toIso8601String(),
        'margen_tardia_horas': ?horas,
      });
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        avisar(context, '$e', error: true);
        setState(() => guardando = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: fondo,
    appBar: AppBar(
      title: const Text('Nueva tarea'),
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.white,
    ),
    body: Form(
      key: form,
      // Columna y no ListView: un ListView quita los campos que salen de la
      // pantalla y entonces el Form no los valida.
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextFormField(
              key: const Key('tarea-titulo'),
              controller: titulo,
              maxLength: 150,
              decoration: const InputDecoration(labelText: 'Título'),
              validator: (v) =>
                  (v ?? '').trim().isEmpty ? 'Escribe un título' : null,
            ),
            const SizedBox(height: 8),
            TextFormField(
              controller: descripcion,
              maxLength: 5000,
              minLines: 3,
              maxLines: 6,
              decoration: const InputDecoration(
                labelText: 'Descripción (opcional)',
              ),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: guardando ? null : elegirLimite,
              icon: const Icon(Icons.event_rounded),
              label: Text('Fecha límite: ${formatoFecha(limite)}'),
            ),
            const SizedBox(height: 16),
            TextFormField(
              key: const Key('tarea-margen'),
              controller: margen,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(
                labelText: 'Horas para entrega tardía (vacío = 48)',
              ),
              validator: (v) {
                final t = (v ?? '').trim();
                if (t.isEmpty) return null;
                final n = int.tryParse(t);
                return n == null || n < 0 || n > 8760
                    ? 'Un número de horas de 0 a 8760'
                    : null;
              },
            ),
            const SizedBox(height: 24),
            FilledButton.icon(
              onPressed: guardando ? null : guardar,
              icon: const Icon(Icons.save_rounded),
              label: const Text('Crear tarea'),
            ),
          ],
        ),
      ),
    ),
  );
}
