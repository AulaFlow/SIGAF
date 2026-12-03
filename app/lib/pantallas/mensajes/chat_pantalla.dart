import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/mensajes_repositorio.dart';
import '../../widgets/estado.dart';
import '../examenes/comun_examenes.dart';
import '../../widgets/aviso_copia.dart';

class ChatPantalla extends StatefulWidget {
  final Json conversacion;

  const ChatPantalla({super.key, required this.conversacion});

  @override
  State<ChatPantalla> createState() => _ChatState();
}

class _ChatState extends State<ChatPantalla> {
  late final MensajesRepositorio repo = context.read<MensajesRepositorio>();
  final texto = TextEditingController();
  final scroll = ScrollController();
  final mensajes = <Json>[];
  Timer? timer;
  int? conversacionId;
  int ultimo = 0;
  bool cargando = true;
  bool consultando = false;
  bool enviando = false;
  Object? error;

  bool get deGrupo => widget.conversacion['tipo'] == 'grupo';

  @override
  void initState() {
    super.initState();
    final id = widget.conversacion['conversacion_id'];
    conversacionId = id == null ? null : idDe(id);
    iniciar();
  }

  @override
  void dispose() {
    timer?.cancel();
    texto.dispose();
    scroll.dispose();
    super.dispose();
  }

  Future<void> iniciar() async {
    try {
      if (conversacionId == null) {
        final c = await repo.abrirGrupo(idDe(widget.conversacion['grupo_id']));
        conversacionId = idDe(c['conversacion_id']);
      }
      await traerNuevos(silencioso: false);
      if (!mounted) return;
      setState(() {
        cargando = false;
        error = null;
      });
      timer ??= Timer.periodic(intervaloMensajes, (_) => traerNuevos());
    } catch (e) {
      if (!mounted) return;
      setState(() {
        cargando = false;
        error = e;
      });
    }
  }

  void reintentar() {
    setState(() {
      cargando = true;
      error = null;
    });
    iniciar();
  }

  Future<void> traerNuevos({bool silencioso = true}) async {
    final id = conversacionId;
    if (id == null || consultando) return;
    consultando = true;
    try {
      final nuevos = await repo.mensajes(id, despuesDe: ultimo);
      if (!mounted || nuevos.isEmpty) return;
      for (final m in nuevos) {
        final mid = idDe(m['mensaje_id']);
        if (mid > ultimo) ultimo = mid;
      }
      agregar(nuevos);
      if (nuevos.any((m) => m['es_mio'] != true)) await repo.marcarLeido(id);
    } catch (e) {
      if (!silencioso) rethrow;
    } finally {
      consultando = false;
    }
  }

  void agregar(List<Json> nuevos) {
    final ids = {for (final m in mensajes) idDe(m['mensaje_id'])};
    setState(() {
      mensajes.addAll(nuevos.where((m) => !ids.contains(idDe(m['mensaje_id']))));
      mensajes.sort(
        (a, b) => idDe(a['mensaje_id']).compareTo(idDe(b['mensaje_id'])),
      );
    });
    bajar();
  }

  void bajar() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!scroll.hasClients) return;
      scroll.animateTo(
        scroll.position.maxScrollExtent,
        duration: const Duration(milliseconds: 200),
        curve: Curves.easeOut,
      );
    });
  }

  Future<void> enviar() async {
    final cuerpo = texto.text.trim();
    final id = conversacionId;
    if (cuerpo.isEmpty || id == null || enviando) return;
    setState(() => enviando = true);
    try {
      final m = await repo.enviar(id, cuerpo);
      if (!mounted) return;
      texto.clear();
      agregar([m]);
    } catch (e) {
      if (!mounted) return;
      avisar(context, textoDeError(e), error: true);
    } finally {
      if (mounted) setState(() => enviando = false);
    }
  }

  String hora(dynamic valor) {
    final d = leerFecha(valor);
    if (d == null) return '';
    final ahora = DateTime.now();
    final hh = '${d.hour.toString().padLeft(2, '0')}:'
        '${d.minute.toString().padLeft(2, '0')}';
    if (d.year == ahora.year && d.month == ahora.month && d.day == ahora.day) {
      return hh;
    }
    return formatoFecha(d);
  }

  Widget burbuja(Json m) {
    final mio = m['es_mio'] == true;
    final profe = m['de_profesor'] == true;
    return Align(
      alignment: mio ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 520),
        child: Container(
          margin: const EdgeInsets.symmetric(vertical: 4),
          padding: const EdgeInsets.fromLTRB(14, 10, 14, 8),
          decoration: BoxDecoration(
            color: mio ? azul : Colors.white,
            borderRadius: BorderRadius.only(
              topLeft: const Radius.circular(16),
              topRight: const Radius.circular(16),
              bottomLeft: Radius.circular(mio ? 16 : 4),
              bottomRight: Radius.circular(mio ? 4 : 16),
            ),
            border: mio ? null : Border.all(color: const Color(0xFFE2E8F0)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (!mio && deGrupo)
                Padding(
                  padding: const EdgeInsets.only(bottom: 2),
                  child: Text(
                    '${m['autor']}',
                    style: TextStyle(
                      color: profe ? violeta : cian,
                      fontWeight: FontWeight.w600,
                      fontSize: 12,
                    ),
                  ),
                ),
              Text(
                '${m['cuerpo']}',
                style: TextStyle(color: mio ? Colors.white : oscuro),
              ),
              const SizedBox(height: 2),
              Align(
                alignment: Alignment.centerRight,
                child: Text(
                  hora(m['enviado_en']),
                  style: TextStyle(
                    color: mio ? const Color(0xFFE0E7FF) : gris,
                    fontSize: 11,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget entrada() => Container(
    padding: const EdgeInsets.fromLTRB(12, 8, 8, 8),
    decoration: const BoxDecoration(
      color: Colors.white,
      border: Border(top: BorderSide(color: Color(0xFFE2E8F0))),
    ),
    child: SafeArea(
      top: false,
      child: Row(
        children: [
          Expanded(
            child: TextField(
              controller: texto,
              enabled: !cargando && error == null,
              minLines: 1,
              maxLines: 4,
              maxLength: 4000,
              textInputAction: TextInputAction.send,
              onSubmitted: (_) => enviar(),
              decoration: const InputDecoration(
                hintText: 'Escribe un mensaje',
                counterText: '',
                isDense: true,
              ),
            ),
          ),
          const SizedBox(width: 8),
          IconButton.filled(
            tooltip: 'Enviar',
            onPressed: enviando || cargando || error != null ? null : enviar,
            icon: enviando
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.send_rounded),
          ),
        ],
      ),
    ),
  );

  @override
  Widget build(BuildContext context) =>
      ConAvisoCopia(child: _pantalla(context));

  Widget _pantalla(BuildContext context) {
    final Widget lista;
    if (cargando) {
      lista = const Center(child: CircularProgressIndicator());
    } else if (error != null) {
      lista = MensajeError(texto: textoDeError(error), reintentar: reintentar);
    } else if (mensajes.isEmpty) {
      lista = Vacio(
        Icons.forum_outlined,
        deGrupo
            ? 'Aún no hay mensajes en el grupo.\nEscribe el primero.'
            : 'Aún no hay mensajes.\nEscribe el primero.',
      );
    } else {
      lista = ListView.builder(
        controller: scroll,
        padding: const EdgeInsets.all(14),
        itemCount: mensajes.length,
        itemBuilder: (_, i) => burbuja(mensajes[i]),
      );
    }
    return Scaffold(
      backgroundColor: fondo,
      appBar: AppBar(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('${widget.conversacion['titulo']}'),
            Text(
              deGrupo ? 'Chat del grupo' : 'Mensaje directo',
              style: const TextStyle(color: gris, fontSize: 12),
            ),
          ],
        ),
      ),
      body: Column(
        children: [
          Expanded(child: lista),
          entrada(),
        ],
      ),
    );
  }
}
