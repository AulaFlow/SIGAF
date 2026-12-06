import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import 'comun_profe.dart';

/// Alumnos del grupo con sus parciales y final. Tocar un alumno abre la
/// captura de la calificación que le falta (cada una se registra una vez).
class AlumnosTab extends StatefulWidget {
  final int grupoId;
  const AlumnosTab({super.key, required this.grupoId});

  @override
  State<AlumnosTab> createState() => _AlumnosTabState();
}

class _AlumnosTabState extends State<AlumnosTab> {
  late Future<List<Json>> futuro;

  @override
  void initState() {
    super.initState();
    futuro = context.read<ProfesorRepositorio>().alumnos(widget.grupoId);
  }

  void recargar() => setState(() {
    futuro = context.read<ProfesorRepositorio>().alumnos(widget.grupoId);
  });

  Future<void> calificar(Json alumno) async {
    final faltan = [
      for (final t in tiposCalificacion)
        if (alumno[t] == null) t,
    ];
    if (faltan.isEmpty) {
      avisar(context, 'Ese alumno ya tiene todas sus calificaciones');
      return;
    }
    final guardado = await showDialog<bool>(
      context: context,
      builder: (_) => CalificarDialogo(alumno: alumno, tipos: faltan),
    );
    if (guardado == true && mounted) {
      avisar(context, 'Calificación registrada');
      recargar();
    }
  }

  Widget fila(Json a) => Tarjeta(
    onTap: () => calificar(a),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Icon(Icons.person_rounded, color: azul),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                nombreCompleto(a),
                style: const TextStyle(
                  color: oscuro,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
            const Icon(Icons.edit_note_rounded, color: gris),
          ],
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final t in tiposCalificacion)
              Etiqueta(
                '${nombreTipo(t)}: ${formatoNota(a[t])}',
                colorNota(a[t]),
              ),
          ],
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Cargar<List<Json>>(
    futuro: futuro,
    reintentar: recargar,
    builder: (context, alumnos) => ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (alumnos.isEmpty)
          const Vacio(Icons.people_outline, 'Este grupo no tiene alumnos')
        else
          for (final a in alumnos) ...[fila(a), const SizedBox(height: 10)],
      ],
    ),
  );
}

class CalificarDialogo extends StatefulWidget {
  final Json alumno;
  final List<String> tipos;
  const CalificarDialogo({
    super.key,
    required this.alumno,
    required this.tipos,
  });

  @override
  State<CalificarDialogo> createState() => _CalificarDialogoState();
}

class _CalificarDialogoState extends State<CalificarDialogo> {
  final valor = TextEditingController();
  late String tipo = widget.tipos.first;
  String? error;
  bool guardando = false;

  @override
  void dispose() {
    valor.dispose();
    super.dispose();
  }

  Future<void> guardar() async {
    final n = leerCalificacion(valor.text);
    if (n == null) {
      setState(() => error = 'Escribe un número de 0 a 10');
      return;
    }
    setState(() {
      error = null;
      guardando = true;
    });
    try {
      await context.read<ProfesorRepositorio>().calificar(
        idDe(widget.alumno['inscripcion_id']),
        tipo,
        n,
      );
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          error = textoDeError(e);
          guardando = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(nombreCompleto(widget.alumno)),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        DropdownButtonFormField<String>(
          initialValue: tipo,
          decoration: const InputDecoration(labelText: 'Calificación'),
          items: [
            for (final t in widget.tipos)
              DropdownMenuItem(value: t, child: Text(nombreTipo(t))),
          ],
          onChanged: guardando ? null : (t) => setState(() => tipo = t!),
        ),
        const SizedBox(height: 12),
        TextField(
          key: const Key('valor-calificacion'),
          controller: valor,
          enabled: !guardando,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(
            labelText: 'Valor (0 a 10)',
            errorText: error,
          ),
          onSubmitted: (_) => guardar(),
        ),
        const SizedBox(height: 8),
        const Text(
          'Cada calificación se registra una sola vez.',
          style: TextStyle(color: gris, fontSize: 12),
        ),
      ],
    ),
    actions: [
      TextButton(
        onPressed: guardando ? null : () => Navigator.pop(context, false),
        child: const Text('Cancelar'),
      ),
      FilledButton(
        onPressed: guardando ? null : guardar,
        child: const Text('Guardar'),
      ),
    ],
  );
}
