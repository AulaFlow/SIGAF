import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/mensajes_repositorio.dart';
import '../../servicios/sesion.dart';
import '../../widgets/estado.dart';
import '../examenes/comun_examenes.dart';
import 'chat_pantalla.dart';
import 'nuevo_directo_pantalla.dart';
import '../../widgets/aviso_copia.dart';

class ConversacionesPantalla extends StatefulWidget {
  final bool conScaffold;

  const ConversacionesPantalla({super.key, this.conScaffold = false});

  @override
  State<ConversacionesPantalla> createState() => _ConversacionesState();
}

class _ConversacionesState extends State<ConversacionesPantalla> {
  late Future<List<Json>> futuro;

  @override
  void initState() {
    super.initState();
    futuro = context.read<MensajesRepositorio>().conversaciones();
  }

  void recargar() {
    setState(() {
      futuro = context.read<MensajesRepositorio>().conversaciones();
    });
  }

  Future<void> abrir(Json conversacion) async {
    await Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => ChatPantalla(conversacion: conversacion)),
    );
    if (mounted) recargar();
  }

  Future<void> nuevoDirecto() async {
    final profesor = context.read<Sesion>().rol == 'profesor';
    final conversacion = await Navigator.of(context).push<Json>(
      MaterialPageRoute(
        builder: (_) => NuevoDirectoPantalla(profesor: profesor),
      ),
    );
    if (conversacion == null || !mounted) return;
    await abrir(conversacion);
  }

  String cuando(dynamic valor) {
    final d = leerFecha(valor);
    if (d == null) return '';
    final ahora = DateTime.now();
    if (d.year == ahora.year && d.month == ahora.month && d.day == ahora.day) {
      return '${d.hour.toString().padLeft(2, '0')}:'
          '${d.minute.toString().padLeft(2, '0')}';
    }
    return '${d.day.toString().padLeft(2, '0')}/${d.month.toString().padLeft(2, '0')}';
  }

  Widget tarjeta(Json c) {
    final grupo = c['tipo'] == 'grupo';
    final noLeidos = (numeroDe(c['no_leidos']) ?? 0).toInt();
    final ultimo = c['ultimo_mensaje'];
    return Tarjeta(
      onTap: () => abrir(c),
      child: Row(
        children: [
          CircleAvatar(
            backgroundColor: (grupo ? violeta : cian).withValues(alpha: 0.12),
            child: Icon(
              grupo ? Icons.groups_rounded : Icons.person_rounded,
              color: grupo ? violeta : cian,
            ),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${c['titulo']}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    color: oscuro,
                    fontWeight: noLeidos > 0 ? FontWeight.bold : FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  ultimo == null ? 'Sin mensajes todavía' : '$ultimo',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: gris, fontSize: 13),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                cuando(c['ultimo_enviado_en']),
                style: const TextStyle(color: gris, fontSize: 11),
              ),
              const SizedBox(height: 6),
              if (noLeidos > 0)
                Badge(
                  backgroundColor: azul,
                  label: Text(noLeidos > 99 ? '99+' : '$noLeidos'),
                ),
            ],
          ),
        ],
      ),
    );
  }

  List<Widget> seccion(String titulo, List<Json> items, String vacio) => [
    Titulo(titulo),
    const SizedBox(height: 10),
    if (items.isEmpty)
      Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Text(vacio, style: const TextStyle(color: gris)),
      )
    else
      for (final c in items) ...[tarjeta(c), const SizedBox(height: 10)],
    const SizedBox(height: 14),
  ];

  Widget contenido() => FutureBuilder<List<Json>>(
    future: futuro,
    builder: (context, snap) {
      if (snap.connectionState != ConnectionState.done) {
        return const Center(child: CircularProgressIndicator());
      }
      if (snap.hasError) {
        return MensajeError(texto: textoDeError(snap.error), reintentar: recargar);
      }
      final todas = snap.data!;
      final grupos = todas.where((c) => c['tipo'] == 'grupo').toList();
      final directas = todas.where((c) => c['tipo'] == 'directa').toList();
      return RefreshIndicator(
        onRefresh: () async {
          recargar();
          try {
            await futuro;
          } catch (_) {}
        },
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
          children: [
            ...seccion('Grupos', grupos, 'No tienes grupos activos.'),
            ...seccion(
              'Directos',
              directas,
              'Aún no tienes mensajes directos. Usa "Nuevo mensaje".',
            ),
          ],
        ),
      );
    },
  );

  @override
  Widget build(BuildContext context) =>
      ConAvisoCopia(child: _pantalla(context));

  Widget _pantalla(BuildContext context) {
    final boton = FloatingActionButton.extended(
      heroTag: 'nuevo-directo',
      onPressed: nuevoDirecto,
      icon: const Icon(Icons.edit_rounded),
      label: const Text('Nuevo mensaje'),
    );
    if (widget.conScaffold) {
      return Scaffold(
        backgroundColor: fondo,
        appBar: AppBar(
          title: const Text('Mensajes'),
          backgroundColor: Colors.white,
          surfaceTintColor: Colors.white,
        ),
        floatingActionButton: boton,
        body: contenido(),
      );
    }
    return Stack(
      children: [
        Positioned.fill(child: contenido()),
        Positioned(right: 16, bottom: 16, child: boton),
      ],
    );
  }
}
