import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../../servicios/api_cliente.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import '../examenes/fechas.dart';

/// Crear una tarea: título, descripción, fecha límite y margen de entrega
/// tardía (48 h por defecto, personalizable; 0 si se desactiva).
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
  bool permiteTardia = true;
  Map<String, String> erroresServidor = {};

  bool corresponde(String ruta, String campo) =>
      ruta == campo || ruta.endsWith('.$campo');

  String? errorCampo(String campo) {
    final motivos = erroresServidor.entries
        .where((e) => corresponde(e.key, campo))
        .map((e) => e.value)
        .toList();
    return motivos.isEmpty ? null : motivos.join('. ');
  }

  void limpiarError(String campo) {
    if (errorCampo(campo) == null) return;
    setState(() {
      erroresServidor.removeWhere((ruta, _) => corresponde(ruta, campo));
    });
  }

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
    final hora = await elegirHora24(context, TimeOfDay.fromDateTime(limite));
    if (!mounted) return;
    final h = hora ?? TimeOfDay.fromDateTime(limite);
    setState(() {
      limite = DateTime(dia.year, dia.month, dia.day, h.hour, h.minute);
      erroresServidor.removeWhere(
        (ruta, _) => corresponde(ruta, 'fecha_limite'),
      );
    });
  }

  Future<void> guardar() async {
    if (guardando || !form.currentState!.validate()) return;
    final vencida = validarLimite(limite, DateTime.now());
    if (vencida != null) {
      avisar(context, vencida, error: true);
      return;
    }
    setState(() {
      guardando = true;
      erroresServidor = {};
    });
    final horas = permiteTardia ? (int.tryParse(margen.text.trim()) ?? 48) : 0;
    try {
      await context.read<ProfesorRepositorio>().crearTarea(widget.grupoId, {
        'titulo': titulo.text.trim(),
        if (descripcion.text.trim().isNotEmpty)
          'descripcion': descripcion.text.trim(),
        // Con zona (UTC): la API exige fecha con zona para no adivinarla.
        'fecha_limite': fechaParaApi(limite),
        'margen_tardia_horas': horas,
      });
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        avisar(context, textoDeError(e), error: true);
        setState(() {
          guardando = false;
          if (e is ApiError && e.esValidacion) {
            erroresServidor = Map<String, String>.of(e.campos);
          }
        });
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
    body: ConAvisoCopia(
      child: Form(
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
                enabled: !guardando,
                onChanged: (_) => limpiarError('titulo'),
                decoration: InputDecoration(
                  labelText: 'Título',
                  errorText: errorCampo('titulo'),
                ),
                validator: (v) =>
                    (v ?? '').trim().isEmpty ? 'Escribe un título' : null,
              ),
              const SizedBox(height: 8),
              TextFormField(
                controller: descripcion,
                maxLength: 5000,
                minLines: 3,
                maxLines: 6,
                enabled: !guardando,
                onChanged: (_) => limpiarError('descripcion'),
                decoration: InputDecoration(
                  labelText: 'Descripción (opcional)',
                  errorText: errorCampo('descripcion'),
                ),
              ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: guardando ? null : elegirLimite,
                icon: const Icon(Icons.event_rounded),
                label: Text('Fecha límite: ${formatoFecha(limite)}'),
              ),
              if (errorCampo('fecha_limite') != null)
                Padding(
                  padding: const EdgeInsets.only(top: 6, left: 12),
                  child: Text(
                    errorCampo('fecha_limite')!,
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.error,
                    ),
                  ),
                ),
              const SizedBox(height: 16),
              SwitchListTile(
                key: const Key('tarea-permite-tardia'),
                contentPadding: EdgeInsets.zero,
                title: const Text('Permitir entrega tardía'),
                subtitle: Text(
                  permiteTardia
                      ? '48 horas por defecto; puedes cambiar el plazo.'
                      : 'No se aceptan entregas después de la fecha límite.',
                ),
                value: permiteTardia,
                onChanged: guardando
                    ? null
                    : (valor) => setState(() {
                        permiteTardia = valor;
                        erroresServidor.removeWhere(
                          (ruta, _) => corresponde(ruta, 'margen_tardia_horas'),
                        );
                      }),
              ),
              if (permiteTardia) ...[
                const SizedBox(height: 8),
                TextFormField(
                  key: const Key('tarea-margen'),
                  controller: margen,
                  keyboardType: TextInputType.number,
                  enabled: !guardando,
                  onChanged: (_) => limpiarError('margen_tardia_horas'),
                  decoration: InputDecoration(
                    labelText: 'Horas para entrega tardía (vacío = 48)',
                    errorText: errorCampo('margen_tardia_horas'),
                  ),
                  validator: (v) {
                    final t = (v ?? '').trim();
                    if (t.isEmpty) return null;
                    final n = int.tryParse(t);
                    return n == null || n < 1 || n > 8760
                        ? 'Un número de horas de 1 a 8760 (o desactiva el plazo)'
                        : null;
                  },
                ),
              ] else if (errorCampo('margen_tardia_horas') != null)
                Padding(
                  padding: const EdgeInsets.only(top: 6, left: 12),
                  child: Text(
                    errorCampo('margen_tardia_horas')!,
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.error,
                    ),
                  ),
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
    ),
  );
}
