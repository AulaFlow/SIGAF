import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../../config.dart';
import '../../servicios/sesion.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import 'comun_profe.dart';

/// Quién entregó una tarea, cuándo y si fue tardía. Tocar una entrega la
/// califica (o corrige su calificación) con retroalimentación opcional.
class EntregasTareaPantalla extends StatefulWidget {
  final Json tarea;
  const EntregasTareaPantalla({super.key, required this.tarea});

  @override
  State<EntregasTareaPantalla> createState() => _EntregasTareaState();
}

class _EntregasTareaState extends State<EntregasTareaPantalla> {
  late Future<List<Json>> futuro;

  int get tareaId => idDe(widget.tarea['tarea_id']);

  @override
  void initState() {
    super.initState();
    futuro = context.read<ProfesorRepositorio>().entregas(tareaId);
  }

  void recargar() => setState(() {
    futuro = context.read<ProfesorRepositorio>().entregas(tareaId);
  });

  Future<void> calificar(Json e) async {
    final guardado = await showDialog<bool>(
      context: context,
      builder: (_) => CalificarEntregaDialogo(entrega: e),
    );
    if (guardado == true && mounted) {
      avisar(context, 'Entrega calificada');
      recargar();
    }
  }

  final descargando = <int>{};

  Future<void> descargar(Json entrega) async {
    final id = idDe(entrega['entrega_id']);

    if (descargando.contains(id)) return;

    final api = context.read<Sesion>().api;

    setState(() => descargando.add(id));

    try {
      final respuesta = await api.descargarArchivo(
        '/profesor/entregas/$id/archivo',
      );

      if (!mounted) return;

      final tipo = (respuesta.headers['content-type'] ?? '')
          .split(';')
          .first
          .trim()
          .toLowerCase();

      final extension = switch (tipo) {
        'application/pdf' => 'pdf',
        'image/jpeg' => 'jpg',
        'image/png' => 'png',
        _ => null,
      };

      if (extension == null) {
        throw Exception('Formato de archivo no permitido');
      }

      final guardado = await FilePicker.saveFile(
        fileName: 'entrega_$id.$extension',
        bytes: respuesta.bodyBytes,
        mimeType: tipo,
      );

      if (mounted && guardado != null) {
        avisar(context, 'Archivo descargado correctamente');
      }
    } catch (e) {
      if (mounted) {
        avisar(context, textoDeError(e));
      }
    } finally {
      if (mounted) {
        setState(() => descargando.remove(id));
      }
    }
  }

  Widget tarjeta(Json e) {
    final tardia = e['estado'] == 'tardia';
    return Tarjeta(
      onTap: () => calificar(e),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  nombreCompleto(e),
                  style: const TextStyle(
                    color: oscuro,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              Etiqueta(
                e['calificacion'] == null
                    ? 'Sin calificar'
                    : formatoNota(e['calificacion']),
                e['calificacion'] == null
                    ? naranja
                    : colorNota(e['calificacion']),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'Entregada ${formatoFecha(e['entregada_en'])}',
            style: const TextStyle(color: gris, fontSize: 13),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              Etiqueta(
                tardia ? 'Tardía' : 'A tiempo',
                tardia ? naranja : verde,
              ),
              if (e['archivo_ruta'] != null)
                Etiqueta(
                  nombreArchivo(e['archivo_ruta']),
                  violeta,
                  icono: Icons.attach_file_rounded,
                ),
            ],
          ),
          if (!demo && e['archivo_ruta'] != null) ...[
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: descargando.contains(idDe(e['entrega_id']))
                  ? null
                  : () => descargar(e),
              icon: const Icon(Icons.download_rounded),
              label: Text(
                descargando.contains(idDe(e['entrega_id']))
                    ? 'Descargando...'
                    : 'Descargar archivo',
              ),
            ),
          ],
          if ('${e['retroalimentacion'] ?? ''}'.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              '"${e['retroalimentacion']}"',
              style: const TextStyle(color: gris, fontStyle: FontStyle.italic),
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: fondo,
    appBar: AppBar(
      title: Text('${widget.tarea['titulo']}'),
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.white,
    ),
    body: ConAvisoCopia(
      child: Cargar<List<Json>>(
        futuro: futuro,
        reintentar: recargar,
        builder: (context, entregas) => ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (entregas.isEmpty)
              const Vacio(Icons.inbox_outlined, 'Nadie ha entregado esta tarea')
            else
              for (final e in entregas) ...[
                tarjeta(e),
                const SizedBox(height: 10),
              ],
          ],
        ),
      ),
    ),
  );
}

class CalificarEntregaDialogo extends StatefulWidget {
  final Json entrega;
  const CalificarEntregaDialogo({super.key, required this.entrega});

  @override
  State<CalificarEntregaDialogo> createState() => _CalificarEntregaState();
}

class _CalificarEntregaState extends State<CalificarEntregaDialogo> {
  late final valor = TextEditingController(
    text: widget.entrega['calificacion'] == null
        ? ''
        : formatoNota(widget.entrega['calificacion']),
  );
  late final retro = TextEditingController(
    text: '${widget.entrega['retroalimentacion'] ?? ''}',
  );
  String? error;
  bool guardando = false;

  @override
  void dispose() {
    valor.dispose();
    retro.dispose();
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
      await context.read<ProfesorRepositorio>().calificarEntrega(
        idDe(widget.entrega['entrega_id']),
        n,
        retro.text.trim().isEmpty ? null : retro.text.trim(),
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
    title: Text(nombreCompleto(widget.entrega)),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        TextField(
          key: const Key('valor-entrega'),
          controller: valor,
          enabled: !guardando,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(
            labelText: 'Calificación (0 a 10)',
            errorText: error,
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: retro,
          enabled: !guardando,
          maxLength: 2000,
          minLines: 2,
          maxLines: 4,
          decoration: const InputDecoration(
            labelText: 'Retroalimentación (opcional)',
          ),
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
