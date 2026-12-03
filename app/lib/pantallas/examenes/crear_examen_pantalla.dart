import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/examenes_repositorio.dart';
import '../../servicios/archivos.dart';
import 'comun_examenes.dart';
import 'selector_archivo.dart';
import '../../widgets/aviso_copia.dart';

const maxPreguntas = 50;
const minOpciones = 2;
const maxOpciones = 6;

class OpcionBorrador {
  final texto = TextEditingController();
  bool correcta = false;
}

class PreguntaBorrador {
  final enunciado = TextEditingController();
  final puntos = TextEditingController(text: '1');
  final opciones = [OpcionBorrador(), OpcionBorrador()];

  void dispose() {
    enunciado.dispose();
    puntos.dispose();
    for (final o in opciones) {
      o.texto.dispose();
    }
  }
}

class CrearExamenPantalla extends StatefulWidget {
  final int grupoId;
  final String materia;

  const CrearExamenPantalla({
    super.key,
    required this.grupoId,
    required this.materia,
  });

  @override
  State<CrearExamenPantalla> createState() => _CrearExamenState();
}

class _CrearExamenState extends State<CrearExamenPantalla> {
  final titulo = TextEditingController();
  final instrucciones = TextEditingController();
  String tipo = 'en_linea';
  DateTime? abre;
  DateTime? cierra;
  final preguntas = [PreguntaBorrador()];
  ArchivoElegido? archivo;
  bool enviando = false;

  @override
  void dispose() {
    titulo.dispose();
    instrucciones.dispose();
    for (final p in preguntas) {
      p.dispose();
    }
    super.dispose();
  }

  Future<DateTime?> elegirFechaHora(DateTime? actual) async {
    final ahora = DateTime.now();
    final base = actual ?? ahora;
    final dia = await showDatePicker(
      context: context,
      initialDate: base,
      firstDate: DateTime(ahora.year, ahora.month, ahora.day),
      lastDate: ahora.add(const Duration(days: 365)),
    );
    if (dia == null) return null;
    if (!mounted) return null;
    final hora = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(base),
    );
    if (hora == null) return null;
    return DateTime(dia.year, dia.month, dia.day, hora.hour, hora.minute);
  }

  Future<void> elegirAbre() async {
    final f = await elegirFechaHora(abre);
    if (f != null && mounted) setState(() => abre = f);
  }

  Future<void> elegirCierra() async {
    final f = await elegirFechaHora(cierra ?? abre);
    if (f != null && mounted) setState(() => cierra = f);
  }

  void agregarPregunta() {
    if (preguntas.length >= maxPreguntas) return;
    setState(() => preguntas.add(PreguntaBorrador()));
  }

  void quitarPregunta(PreguntaBorrador p) {
    setState(() => preguntas.remove(p));
    WidgetsBinding.instance.addPostFrameCallback((_) => p.dispose());
  }

  void agregarOpcion(PreguntaBorrador p) {
    if (p.opciones.length >= maxOpciones) return;
    setState(() => p.opciones.add(OpcionBorrador()));
  }

  void quitarOpcion(PreguntaBorrador p, OpcionBorrador o) {
    setState(() => p.opciones.remove(o));
    WidgetsBinding.instance.addPostFrameCallback((_) => o.texto.dispose());
  }

  String? validar() {
    final t = titulo.text.trim();
    if (t.isEmpty) return 'Escribe el título del examen';
    if (abre == null || cierra == null) {
      return 'Elige cuándo abre y cuándo cierra el examen';
    }
    if (!cierra!.isAfter(abre!)) return 'El cierre debe ser después de la apertura';
    if (!cierra!.isAfter(DateTime.now())) return 'El cierre ya pasó';
    if (tipo == 'archivo') {
      return archivo == null ? 'Sube el archivo del examen' : null;
    }
    if (preguntas.isEmpty) return 'Agrega al menos una pregunta';
    for (var i = 0; i < preguntas.length; i++) {
      final p = preguntas[i];
      final n = i + 1;
      if (p.enunciado.text.trim().isEmpty) {
        return 'Escribe el enunciado de la pregunta $n';
      }
      final puntos = double.tryParse(p.puntos.text.trim());
      if (puntos == null || puntos <= 0 || puntos > 100) {
        return 'Los puntos de la pregunta $n van de más de 0 a 100';
      }
      if (p.opciones.any((o) => o.texto.text.trim().isEmpty)) {
        return 'Hay una opción vacía en la pregunta $n';
      }
      if (!p.opciones.any((o) => o.correcta)) {
        return 'Marca al menos una opción correcta en la pregunta $n';
      }
    }
    return null;
  }

  Future<void> guardar() async {
    if (enviando) return;
    final problema = validar();
    if (problema != null) {
      avisar(context, problema, error: true);
      return;
    }
    final ok = await confirmar(
      context,
      titulo: 'Crear examen',
      icono: Icons.quiz_rounded,
      aceptar: 'Crear',
      mensaje:
          'Revisa todo antes de crearlo: después ya no se puede editar. '
          'Los alumnos lo verán del ${formatoFecha(abre)} al '
          '${formatoFecha(cierra)}.',
    );
    if (!ok) return;
    if (!mounted) return;
    final repo = context.read<ExamenesRepositorio>();
    setState(() => enviando = true);
    try {
      final instr = instrucciones.text.trim();
      final examen = <String, dynamic>{
        'tipo': tipo,
        'titulo': titulo.text.trim(),
        'instrucciones': instr.isEmpty ? null : instr,
        'abre_en': abre!.toUtc().toIso8601String(),
        'cierra_en': cierra!.toUtc().toIso8601String(),
      };
      if (tipo == 'en_linea') {
        examen['preguntas'] = [
          for (final p in preguntas)
            {
              'enunciado': p.enunciado.text.trim(),
              'puntos': double.parse(p.puntos.text.trim()),
              'opciones': [
                for (final o in p.opciones)
                  {'texto': o.texto.text.trim(), 'es_correcta': o.correcta},
              ],
            },
        ];
      } else {
        examen['archivo'] = await Archivos().guardar(
          'examenes',
          'grupo_${widget.grupoId}',
          archivo!,
        );
      }
      await repo.crear(widget.grupoId, examen);
      if (!mounted) return;
      avisar(context, 'Examen creado');
      Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      avisar(context, textoDeError(e), error: true);
    } finally {
      if (mounted) setState(() => enviando = false);
    }
  }

  Widget campoFecha(String etiqueta, DateTime? valor, VoidCallback onTap) =>
      OutlinedButton.icon(
        onPressed: enviando ? null : onTap,
        style: OutlinedButton.styleFrom(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 16),
          alignment: Alignment.centerLeft,
        ),
        icon: const Icon(Icons.event_rounded),
        label: Text(
          valor == null ? etiqueta : '$etiqueta: ${formatoFecha(valor)}',
        ),
      );

  Widget editorOpcion(PreguntaBorrador p, OpcionBorrador o, int n) => Padding(
    key: ObjectKey(o),
    padding: const EdgeInsets.only(top: 8),
    child: Row(
      children: [
        Tooltip(
          message: 'Marcar como correcta',
          child: Checkbox(
            value: o.correcta,
            activeColor: verde,
            onChanged: enviando
                ? null
                : (v) => setState(() => o.correcta = v ?? false),
          ),
        ),
        Expanded(
          child: TextField(
            controller: o.texto,
            enabled: !enviando,
            maxLength: 500,
            decoration: InputDecoration(
              labelText: 'Opción $n',
              counterText: '',
              isDense: true,
            ),
          ),
        ),
        IconButton(
          tooltip: 'Quitar opción',
          onPressed: enviando || p.opciones.length <= minOpciones
              ? null
              : () => quitarOpcion(p, o),
          icon: const Icon(Icons.remove_circle_outline_rounded),
        ),
      ],
    ),
  );

  Widget editorPregunta(int i) {
    final p = preguntas[i];
    final correctas = p.opciones.where((o) => o.correcta).length;
    return Tarjeta(
      key: ObjectKey(p),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Text(
                'Pregunta ${i + 1}',
                style: const TextStyle(
                  color: oscuro,
                  fontWeight: FontWeight.bold,
                  fontSize: 16,
                ),
              ),
              const Spacer(),
              IconButton(
                tooltip: 'Quitar pregunta',
                onPressed: enviando || preguntas.length <= 1
                    ? null
                    : () => quitarPregunta(p),
                icon: const Icon(Icons.delete_outline_rounded),
              ),
            ],
          ),
          const SizedBox(height: 8),
          TextField(
            controller: p.enunciado,
            enabled: !enviando,
            maxLength: 2000,
            minLines: 1,
            maxLines: 4,
            decoration: const InputDecoration(
              labelText: 'Enunciado',
              counterText: '',
            ),
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: 140,
            child: TextField(
              controller: p.puntos,
              enabled: !enviando,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(
                labelText: 'Puntos',
                isDense: true,
              ),
            ),
          ),
          const SizedBox(height: 10),
          Text(
            correctas > 1
                ? 'Varias correctas: el alumno verá casillas y gana la '
                      'pregunta solo si marca exactamente estas.'
                : 'Marca con la casilla la opción u opciones correctas.',
            style: const TextStyle(color: gris, fontSize: 12),
          ),
          for (var j = 0; j < p.opciones.length; j++)
            editorOpcion(p, p.opciones[j], j + 1),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: enviando || p.opciones.length >= maxOpciones
                  ? null
                  : () => agregarOpcion(p),
              icon: const Icon(Icons.add_rounded),
              label: const Text('Agregar opción'),
            ),
          ),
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
        title: Text('Nuevo examen · ${widget.materia}'),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 760),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Tarjeta(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        SegmentedButton<String>(
                          segments: const [
                            ButtonSegment(
                              value: 'en_linea',
                              icon: Icon(Icons.quiz_rounded),
                              label: Text('En línea'),
                            ),
                            ButtonSegment(
                              value: 'archivo',
                              icon: Icon(Icons.upload_file_rounded),
                              label: Text('De archivo'),
                            ),
                          ],
                          selected: {tipo},
                          onSelectionChanged: enviando
                              ? null
                              : (s) => setState(() => tipo = s.first),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          tipo == 'en_linea'
                              ? 'Preguntas de opción múltiple. Un solo intento; '
                                    'al enviar, el alumno ve su calificación y las '
                                    'correctas.'
                              : 'Subes el examen como archivo, el alumno sube su '
                                    'respuesta y tú la calificas.',
                          style: const TextStyle(color: gris, fontSize: 12),
                        ),
                        const SizedBox(height: 16),
                        TextField(
                          controller: titulo,
                          enabled: !enviando,
                          maxLength: 150,
                          decoration: const InputDecoration(
                            labelText: 'Título',
                          ),
                        ),
                        const SizedBox(height: 4),
                        TextField(
                          controller: instrucciones,
                          enabled: !enviando,
                          maxLength: 4000,
                          minLines: 2,
                          maxLines: 6,
                          decoration: const InputDecoration(
                            labelText: 'Instrucciones (opcional)',
                            counterText: '',
                          ),
                        ),
                        const SizedBox(height: 14),
                        campoFecha('Abre', abre, elegirAbre),
                        const SizedBox(height: 10),
                        campoFecha('Cierra', cierra, elegirCierra),
                      ],
                    ),
                  ),
                  const SizedBox(height: 14),
                  if (tipo == 'archivo')
                    Tarjeta(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          const Titulo('Archivo del examen'),
                          const SizedBox(height: 12),
                          SelectorArchivo(
                            valor: archivo,
                            habilitado: !enviando,
                            texto: 'Sube el examen (PDF, Word, imagen, etc.) '
                                'de hasta 50 MB',
                            alCambiar: (v) => setState(() => archivo = v),
                          ),
                        ],
                      ),
                    )
                  else ...[
                    for (var i = 0; i < preguntas.length; i++) ...[
                      editorPregunta(i),
                      const SizedBox(height: 12),
                    ],
                    OutlinedButton.icon(
                      onPressed:
                          enviando || preguntas.length >= maxPreguntas
                          ? null
                          : agregarPregunta,
                      icon: const Icon(Icons.add_rounded),
                      label: Text(
                        'Agregar pregunta (${preguntas.length}/$maxPreguntas)',
                      ),
                    ),
                  ],
                  const SizedBox(height: 20),
                  FilledButton.icon(
                    onPressed: enviando ? null : guardar,
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 16),
                    ),
                    icon: enviando
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.check_rounded),
                    label: const Text('Crear examen'),
                  ),
                  const SizedBox(height: 24),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
