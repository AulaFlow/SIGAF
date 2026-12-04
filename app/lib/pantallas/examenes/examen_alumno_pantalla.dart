import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/examenes_repositorio.dart';
import '../../servicios/archivos.dart';
import '../../widgets/estado.dart';
import 'comun_examenes.dart';
import 'selector_archivo.dart';
import '../../widgets/aviso_copia.dart';

class ExamenAlumnoPantalla extends StatefulWidget {
  final int examenId;
  final String titulo;

  const ExamenAlumnoPantalla({
    super.key,
    required this.examenId,
    required this.titulo,
  });

  @override
  State<ExamenAlumnoPantalla> createState() => _ExamenAlumnoState();
}

class _ExamenAlumnoState extends State<ExamenAlumnoPantalla> {
  Json? examen;
  Object? error;
  bool enviando = false;
  final elecciones = <int, Set<int>>{};
  ArchivoElegido? respuesta;

  @override
  void initState() {
    super.initState();
    cargar();
  }

  Future<void> cargar() async {
    if (error != null) setState(() => error = null);
    try {
      final r = await context.read<ExamenesRepositorio>().detalle(
        widget.examenId,
      );
      if (!mounted) return;
      setState(() => examen = r);
    } catch (e) {
      if (!mounted) return;
      setState(() => error = e);
    }
  }

  bool get enLinea => examen?['tipo'] == 'en_linea';
  bool get abierto => examen?['estado'] == 'abierto';
  List<Json> get preguntas => listaDe(examen?['preguntas']);

  void elegir(Json pregunta, int opcionId) {
    final id = idDe(pregunta['pregunta_id']);
    final varias = pregunta['varias_correctas'] != false;
    setState(() {
      final actuales = elecciones.putIfAbsent(id, () => <int>{});
      if (!varias) {
        actuales
          ..clear()
          ..add(opcionId);
      } else if (!actuales.remove(opcionId)) {
        actuales.add(opcionId);
      }
    });
  }

  Future<void> enviarRespuestas() async {
    if (enviando) return;
    final faltan = preguntas
        .where((p) => (elecciones[idDe(p['pregunta_id'])] ?? <int>{}).isEmpty)
        .length;
    var mensaje =
        'Solo tienes un intento: después de enviar ya no podrás cambiar '
        'tus respuestas.';
    if (faltan == 1) {
      mensaje += '\n\nTe falta 1 pregunta; contará como incorrecta.';
    } else if (faltan > 1) {
      mensaje += '\n\nTe faltan $faltan preguntas; contarán como incorrectas.';
    }
    final ok = await confirmar(
      context,
      titulo: 'Enviar examen',
      icono: Icons.send_rounded,
      aceptar: 'Enviar',
      mensaje: mensaje,
    );
    if (!ok) return;
    if (!mounted) return;
    setState(() => enviando = true);
    try {
      final r = await context.read<ExamenesRepositorio>().contestar(
        widget.examenId,
        elecciones,
      );
      if (!mounted) return;
      setState(() => examen = r);
      avisar(context, 'Examen enviado');
    } catch (e) {
      if (!mounted) return;
      avisar(context, textoDeError(e), error: true);
      await cargar();
    } finally {
      if (mounted) setState(() => enviando = false);
    }
  }

  Future<void> entregarArchivo() async {
    final archivo = respuesta;
    if (archivo == null || enviando) return;
    final ok = await confirmar(
      context,
      titulo: 'Entregar examen',
      icono: Icons.upload_file_rounded,
      aceptar: 'Entregar',
      mensaje: 'Solo puedes entregar una vez. ¿Entregar ${archivo.nombre}?',
    );
    if (!ok) return;
    if (!mounted) return;
    final repo = context.read<ExamenesRepositorio>();
    setState(() => enviando = true);
    try {
      final meta = await Archivos().guardar(
        'examenes',
        '${widget.examenId}',
        archivo,
      );
      await repo.entregar(widget.examenId, meta);
      if (!mounted) return;
      avisar(context, 'Examen entregado');
      setState(() => respuesta = null);
      await cargar();
    } catch (e) {
      if (!mounted) return;
      avisar(context, textoDeError(e), error: true);
    } finally {
      if (mounted) setState(() => enviando = false);
    }
  }

  Widget encabezado(Json e) {
    final instrucciones = '${e['instrucciones'] ?? ''}'.trim();
    return Tarjeta(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '${e['titulo']}',
            style: const TextStyle(
              color: oscuro,
              fontSize: 20,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 4),
          Text('${e['materia']}', style: const TextStyle(color: gris)),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              Etiqueta(
                enLinea ? 'En línea' : 'De archivo',
                violeta,
                icono: enLinea
                    ? Icons.quiz_rounded
                    : Icons.upload_file_rounded,
              ),
              Etiqueta(
                'Abre ${formatoFecha(e['abre_en'])}',
                cian,
                icono: Icons.lock_open_rounded,
              ),
              Etiqueta(
                'Cierra ${formatoFecha(e['cierra_en'])}',
                naranja,
                icono: Icons.lock_clock_rounded,
              ),
            ],
          ),
          if (instrucciones.isNotEmpty) ...[
            const SizedBox(height: 14),
            const Text(
              'Instrucciones',
              style: TextStyle(color: oscuro, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 4),
            Text(instrucciones),
          ],
        ],
      ),
    );
  }

  Widget aviso(IconData icono, String texto, Color color) => Tarjeta(
    borde: color.withValues(alpha: 0.3),
    child: Row(
      children: [
        Icon(icono, color: color),
        const SizedBox(width: 12),
        Expanded(child: Text(texto)),
      ],
    ),
  );

  Widget puntaje(Json e) {
    final color = colorNota(e['puntaje']);
    final aciertos = preguntas.where((p) => p['acertada'] == true).length;
    return Tarjeta(
      borde: color.withValues(alpha: 0.4),
      child: Row(
        children: [
          Container(
            width: 74,
            height: 74,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: color.withValues(alpha: 0.1),
              shape: BoxShape.circle,
            ),
            child: Text(
              formatoNota(e['puntaje']),
              style: TextStyle(
                color: color,
                fontSize: 26,
                fontWeight: FontWeight.w900,
              ),
            ),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Tu calificación (de 10)',
                  style: TextStyle(color: oscuro, fontWeight: FontWeight.bold),
                ),
                const SizedBox(height: 4),
                Text(
                  'Acertaste $aciertos de ${preguntas.length} preguntas. '
                  'Abajo están tus respuestas y las correctas.',
                  style: const TextStyle(color: gris),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget opcion({
    required String texto,
    required IconData icono,
    required Color color,
    VoidCallback? onTap,
    String? nota,
    bool resaltada = false,
  }) => Padding(
    padding: const EdgeInsets.only(top: 8),
    child: Material(
      color: resaltada ? color.withValues(alpha: 0.08) : fondo,
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          child: Row(
            children: [
              Icon(icono, color: color),
              const SizedBox(width: 10),
              Expanded(child: Text(texto)),
              if (nota != null) ...[
                const SizedBox(width: 8),
                Text(
                  nota,
                  style: TextStyle(
                    color: color,
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    ),
  );

  Widget encabezadoPregunta(int n, Json p, {Widget? extra}) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Expanded(
        child: Text(
          '$n. ${p['enunciado']}',
          style: const TextStyle(
            color: oscuro,
            fontWeight: FontWeight.w600,
            fontSize: 15,
          ),
        ),
      ),
      const SizedBox(width: 8),
      Text(
        '${formatoNota(p['puntos'])} pt${numeroDe(p['puntos']) == 1 ? '' : 's'}',
        style: const TextStyle(color: gris, fontSize: 12),
      ),
      ?extra,
    ],
  );

  Widget opcionParaContestar(
    Json p,
    Json o,
    Set<int> marcadas,
    bool casillas,
  ) {
    final id = idDe(o['opcion_id']);
    final sel = marcadas.contains(id);
    final IconData icono;
    if (casillas) {
      icono = sel
          ? Icons.check_box_rounded
          : Icons.check_box_outline_blank_rounded;
    } else {
      icono = sel
          ? Icons.radio_button_checked_rounded
          : Icons.radio_button_unchecked_rounded;
    }
    return opcion(
      texto: '${o['texto']}',
      color: sel ? azul : gris,
      resaltada: sel,
      icono: icono,
      onTap: enviando ? null : () => elegir(p, id),
    );
  }

  Widget opcionRevisada(Json o, Set<int> elegidas) {
    final correcta = o['es_correcta'] == true;
    final marcada = elegidas.contains(idDe(o['opcion_id']));
    String? nota;
    if (correcta && marcada) {
      nota = 'Tu respuesta · correcta';
    } else if (correcta) {
      nota = 'Correcta';
    } else if (marcada) {
      nota = 'Tu respuesta';
    }
    return opcion(
      texto: '${o['texto']}',
      resaltada: correcta || marcada,
      color: correcta ? verde : (marcada ? rojo : gris),
      icono: correcta
          ? Icons.check_circle_rounded
          : (marcada ? Icons.cancel_rounded : Icons.circle_outlined),
      nota: nota,
    );
  }

  Widget preguntaParaContestar(int n, Json p) {
    final varias = p['varias_correctas'];
    final marcadas = elecciones[idDe(p['pregunta_id'])] ?? <int>{};
    final casillas = varias != false;
    return Tarjeta(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          encabezadoPregunta(n, p),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (varias == true)
                const Etiqueta(
                  'Varias respuestas',
                  naranja,
                  icono: Icons.checklist_rounded,
                )
              else if (varias == false)
                const Etiqueta(
                  'Una respuesta',
                  cian,
                  icono: Icons.radio_button_checked_rounded,
                ),
              Text(
                varias == true
                    ? 'Marca todas las correctas: la pregunta vale solo si '
                          'marcas exactamente esas.'
                    : varias == false
                    ? 'Elige una opción.'
                    : 'Marca la o las opciones correctas (todo o nada).',
                style: const TextStyle(color: gris, fontSize: 12),
              ),
            ],
          ),
          for (final o in listaDe(p['opciones']))
            opcionParaContestar(p, o, marcadas, casillas),
        ],
      ),
    );
  }

  Widget preguntaRevisada(int n, Json p) {
    final elegidas = <int>{
      for (final x in (p['elegidas'] as List? ?? [])) idDe(x),
    };
    final acertada = p['acertada'] == true;
    return Tarjeta(
      borde: (acertada ? verde : rojo).withValues(alpha: 0.35),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          encabezadoPregunta(
            n,
            p,
            extra: Padding(
              padding: const EdgeInsets.only(left: 8),
              child: Etiqueta(
                acertada ? 'Correcta' : 'Incorrecta',
                acertada ? verde : rojo,
                icono: acertada ? Icons.check_rounded : Icons.close_rounded,
              ),
            ),
          ),
          for (final o in listaDe(p['opciones'])) opcionRevisada(o, elegidas),
        ],
      ),
    );
  }

  List<Widget> contenidoEnLinea(Json e) {
    final enviado = e['enviado'] == true;
    if (enviado) {
      return [
        puntaje(e),
        for (var i = 0; i < preguntas.length; i++) ...[
          const SizedBox(height: 12),
          preguntaRevisada(i + 1, preguntas[i]),
        ],
      ];
    }
    if (e['estado'] == 'proximo') {
      return [
        aviso(
          Icons.schedule_rounded,
          'El examen abre el ${formatoFecha(e['abre_en'])}.',
          cian,
        ),
      ];
    }
    if (!abierto) {
      return [
        aviso(
          Icons.event_busy_rounded,
          'El examen cerró y no lo contestaste.',
          rojo,
        ),
      ];
    }
    final contestadas = preguntas
        .where((p) => (elecciones[idDe(p['pregunta_id'])] ?? <int>{}).isNotEmpty)
        .length;
    return [
      aviso(
        Icons.info_outline_rounded,
        'Solo tienes un intento. Al enviar verás tu calificación y las '
        'respuestas correctas.',
        azul,
      ),
      for (var i = 0; i < preguntas.length; i++) ...[
        const SizedBox(height: 12),
        preguntaParaContestar(i + 1, preguntas[i]),
      ],
      const SizedBox(height: 18),
      FilledButton.icon(
        onPressed: enviando || preguntas.isEmpty ? null : enviarRespuestas,
        style: FilledButton.styleFrom(
          padding: const EdgeInsets.symmetric(vertical: 16),
        ),
        icon: enviando
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Icon(Icons.send_rounded),
        label: Text(
          'Enviar examen ($contestadas de ${preguntas.length} contestadas)',
        ),
      ),
    ];
  }

  Widget archivoDelProfesor(Json? archivo) {
    if (archivo == null) {
      return aviso(
        Icons.hourglass_empty_rounded,
        'El archivo del examen estará disponible cuando abra.',
        cian,
      );
    }
    return Tarjeta(
      child: Row(
        children: [
          const Icon(Icons.description_rounded, color: violeta, size: 32),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Archivo del examen',
                  style: TextStyle(color: oscuro, fontWeight: FontWeight.bold),
                ),
                Text(
                  '${nombreArchivo(archivo['archivo_ruta'])} · '
                  '${tamano(archivo['archivo_tamano_bytes'])}',
                  style: const TextStyle(color: gris),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget miEntrega(Json entrega) {
    final calificada = entrega['calificacion'] != null;
    final retro = '${entrega['retroalimentacion'] ?? ''}'.trim();
    final color = calificada ? colorNota(entrega['calificacion']) : naranja;
    return Tarjeta(
      borde: color.withValues(alpha: 0.4),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.task_alt_rounded, color: verde),
              const SizedBox(width: 10),
              const Expanded(
                child: Text(
                  'Tu entrega',
                  style: TextStyle(color: oscuro, fontWeight: FontWeight.bold),
                ),
              ),
              Etiqueta(
                calificada
                    ? '${formatoNota(entrega['calificacion'])} / 10'
                    : 'Pendiente de calificar',
                color,
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            '${nombreArchivo(entrega['archivo_ruta'])} · '
            'entregada el ${formatoFecha(entrega['entregada_en'])}',
            style: const TextStyle(color: gris),
          ),
          if (retro.isNotEmpty) ...[
            const SizedBox(height: 10),
            const Text(
              'Comentarios del profesor',
              style: TextStyle(color: oscuro, fontWeight: FontWeight.w600),
            ),
            Text(retro),
          ],
        ],
      ),
    );
  }

  List<Widget> contenidoArchivo(Json e) {
    final entrega = e['mi_entrega'];
    return [
      archivoDelProfesor(
        e['archivo'] == null ? null : Map<String, dynamic>.from(e['archivo']),
      ),
      const SizedBox(height: 12),
      if (entrega != null)
        miEntrega(Map<String, dynamic>.from(entrega))
      else if (e['estado'] == 'proximo')
        aviso(
          Icons.schedule_rounded,
          'El examen abre el ${formatoFecha(e['abre_en'])}.',
          cian,
        )
      else if (!abierto)
        aviso(
          Icons.event_busy_rounded,
          'El examen cerró y no entregaste respuesta.',
          rojo,
        )
      else
        Tarjeta(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                'Tu respuesta',
                style: TextStyle(color: oscuro, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 4),
              const Text(
                'Sube tu examen resuelto (PDF, Word, foto, etc.). Solo '
                'puedes entregar una vez.',
                style: TextStyle(color: gris),
              ),
              const SizedBox(height: 12),
              SelectorArchivo(
                valor: respuesta,
                habilitado: !enviando,
                alCambiar: (v) => setState(() => respuesta = v),
              ),
              const SizedBox(height: 14),
              FilledButton.icon(
                onPressed: respuesta == null || enviando
                    ? null
                    : entregarArchivo,
                style: FilledButton.styleFrom(
                  padding: const EdgeInsets.symmetric(vertical: 16),
                ),
                icon: enviando
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.upload_rounded),
                label: const Text('Entregar examen'),
              ),
            ],
          ),
        ),
    ];
  }

  @override
  Widget build(BuildContext context) =>
      ConAvisoCopia(child: _pantalla(context));

  Widget _pantalla(BuildContext context) {
    final e = examen;
    Widget cuerpo;
    if (error != null && e == null) {
      cuerpo = MensajeError(texto: textoDeError(error), reintentar: cargar);
    } else if (e == null) {
      cuerpo = const Center(child: CircularProgressIndicator());
    } else {
      cuerpo = RefreshIndicator(
        onRefresh: cargar,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          children: [
            Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 760),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    encabezado(e),
                    const SizedBox(height: 14),
                    ...(enLinea ? contenidoEnLinea(e) : contenidoArchivo(e)),
                    const SizedBox(height: 24),
                  ],
                ),
              ),
            ),
          ],
        ),
      );
    }
    return Scaffold(
      backgroundColor: fondo,
      appBar: AppBar(
        title: Text(widget.titulo),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
      ),
      body: cuerpo,
    );
  }
}
