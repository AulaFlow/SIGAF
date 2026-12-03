import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/examenes_repositorio.dart';
import '../../widgets/estado.dart';
import 'comun_examenes.dart';
import '../../widgets/aviso_copia.dart';

class ResultadosExamenPantalla extends StatefulWidget {
  final Json examen;

  const ResultadosExamenPantalla({super.key, required this.examen});

  @override
  State<ResultadosExamenPantalla> createState() => _ResultadosState();
}

class _ResultadosState extends State<ResultadosExamenPantalla> {
  late Future<List<Json>> futuro;

  int get examenId => idDe(widget.examen['examen_id']);
  bool get deArchivo => widget.examen['tipo'] == 'archivo';

  @override
  void initState() {
    super.initState();
    futuro = context.read<ExamenesRepositorio>().resultados(examenId);
  }

  void recargar() {
    setState(() {
      futuro = context.read<ExamenesRepositorio>().resultados(examenId);
    });
  }

  Future<void> calificar(Json alumno) async {
    final repo = context.read<ExamenesRepositorio>();
    final r = await showDialog<(double, String?)>(
      context: context,
      builder: (_) => DialogoCalificar(
        alumno: '${alumno['nombre']} ${alumno['apellidos']}',
        calificacion: numeroDe(alumno['puntaje']),
        retroalimentacion: alumno['retroalimentacion'] as String?,
      ),
    );
    if (r == null) return;
    try {
      await repo.calificar(idDe(alumno['entrega_examen_id']), r.$1, r.$2);
      if (!mounted) return;
      avisar(context, 'Calificación guardada');
      recargar();
    } catch (e) {
      if (!mounted) return;
      avisar(context, textoDeError(e), error: true);
    }
  }

  Widget resumen(List<Json> alumnos) {
    final enviados = alumnos.where((a) => a['enviado_en'] != null).length;
    final notas = alumnos
        .map((a) => numeroDe(a['puntaje']))
        .whereType<double>()
        .toList();
    final promedio = notas.isEmpty
        ? null
        : notas.reduce((a, b) => a + b) / notas.length;
    final sinCalificar = alumnos
        .where((a) => a['entrega_examen_id'] != null && a['puntaje'] == null)
        .length;
    return Tarjeta(
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          Etiqueta(
            '$enviados de ${alumnos.length} enviaron',
            verde,
            icono: Icons.how_to_reg_rounded,
          ),
          Etiqueta(
            'Promedio ${formatoNota(promedio)}',
            colorNota(promedio),
            icono: Icons.insights_rounded,
          ),
          if (deArchivo)
            Etiqueta(
              '$sinCalificar sin calificar',
              sinCalificar > 0 ? naranja : gris,
              icono: Icons.pending_actions_rounded,
            ),
        ],
      ),
    );
  }

  Widget fila(Json a) {
    final enviado = a['enviado_en'] != null;
    final puedeCalificar = deArchivo && a['entrega_examen_id'] != null;
    final retro = '${a['retroalimentacion'] ?? ''}'.trim();
    return Tarjeta(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                backgroundColor: const Color(0xFFEEF2FF),
                child: Text(
                  '${a['nombre']}'.isEmpty
                      ? '?'
                      : '${a['nombre']}'[0].toUpperCase(),
                  style: const TextStyle(color: azul),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${a['nombre']} ${a['apellidos']}',
                      style: const TextStyle(
                        color: oscuro,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    Text(
                      enviado
                          ? 'Enviado el ${formatoFecha(a['enviado_en'])}'
                          : 'Sin enviar',
                      style: TextStyle(
                        color: enviado ? gris : rojo,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
              if (a['puntaje'] != null)
                Etiqueta(
                  '${formatoNota(a['puntaje'])} / 10',
                  colorNota(a['puntaje']),
                )
              else if (puedeCalificar)
                const Etiqueta('Sin calificar', naranja),
            ],
          ),
          if (puedeCalificar) ...[
            const SizedBox(height: 10),
            Row(
              children: [
                const Icon(Icons.attach_file_rounded, size: 18, color: gris),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    nombreArchivo(a['archivo_ruta']),
                    style: const TextStyle(color: gris, fontSize: 12),
                  ),
                ),
                TextButton.icon(
                  onPressed: () => calificar(a),
                  icon: const Icon(Icons.grading_rounded),
                  label: Text(
                    a['puntaje'] == null ? 'Calificar' : 'Cambiar calificación',
                  ),
                ),
              ],
            ),
            if (retro.isNotEmpty)
              Text(
                'Comentarios: $retro',
                style: const TextStyle(color: gris, fontSize: 12),
              ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) =>
      ConAvisoCopia(child: _pantalla(context));

  Widget _pantalla(BuildContext context) {
    return Scaffold(
      backgroundColor: fondo,
      appBar: AppBar(
        title: Text('${widget.examen['titulo']}'),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
      ),
      body: FutureBuilder<List<Json>>(
        future: futuro,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return MensajeError(texto: textoDeError(snap.error), reintentar: recargar);
          }
          final alumnos = snap.data!;
          return RefreshIndicator(
            onRefresh: () async {
              recargar();
              try {
                await futuro;
              } catch (_) {}
            },
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                resumen(alumnos),
                const SizedBox(height: 16),
                if (alumnos.isEmpty)
                  const Vacio(Icons.groups_outlined, 'El grupo no tiene alumnos')
                else
                  for (final a in alumnos) ...[
                    fila(a),
                    const SizedBox(height: 10),
                  ],
              ],
            ),
          );
        },
      ),
    );
  }
}

class DialogoCalificar extends StatefulWidget {
  final String alumno;
  final double? calificacion;
  final String? retroalimentacion;

  const DialogoCalificar({
    super.key,
    required this.alumno,
    this.calificacion,
    this.retroalimentacion,
  });

  @override
  State<DialogoCalificar> createState() => _DialogoCalificarState();
}

class _DialogoCalificarState extends State<DialogoCalificar> {
  late final nota = TextEditingController(
    text: widget.calificacion == null ? '' : formatoNota(widget.calificacion),
  );
  late final retro = TextEditingController(
    text: widget.retroalimentacion ?? '',
  );
  String? error;

  static final formato = RegExp(r'^\d{1,2}(\.\d{1,2})?$');

  @override
  void dispose() {
    nota.dispose();
    retro.dispose();
    super.dispose();
  }

  void aceptar() {
    final texto = nota.text.trim();
    final valor = double.tryParse(texto);
    if (!formato.hasMatch(texto) || valor == null || valor > 10) {
      setState(() => error = 'Entre 0 y 10, con máximo 2 decimales');
      return;
    }
    final comentario = retro.text.trim();
    Navigator.pop(context, (valor, comentario.isEmpty ? null : comentario));
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    icon: const Icon(Icons.grading_rounded, color: azul, size: 40),
    title: Text('Calificar a ${widget.alumno}'),
    content: SizedBox(
      width: 380,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: nota,
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: InputDecoration(
              labelText: 'Calificación (0 a 10)',
              errorText: error,
            ),
            onSubmitted: (_) => aceptar(),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: retro,
            maxLength: 2000,
            minLines: 2,
            maxLines: 5,
            decoration: const InputDecoration(
              labelText: 'Comentarios (opcional)',
              counterText: '',
            ),
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancelar'),
      ),
      FilledButton(onPressed: aceptar, child: const Text('Guardar')),
    ],
  );
}
