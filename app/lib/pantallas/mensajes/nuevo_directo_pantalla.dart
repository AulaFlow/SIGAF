import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/mensajes_repositorio.dart';
import '../../widgets/estado.dart';
import '../examenes/comun_examenes.dart';
import '../../widgets/aviso_copia.dart';

class NuevoDirectoPantalla extends StatefulWidget {
  final bool profesor;

  const NuevoDirectoPantalla({super.key, required this.profesor});

  @override
  State<NuevoDirectoPantalla> createState() => _NuevoDirectoState();
}

class _NuevoDirectoState extends State<NuevoDirectoPantalla> {
  late Future<List<Json>> futuro;
  bool abriendo = false;
  String filtro = '';

  Future<List<Json>> cargar() {
    final repo = context.read<MensajesRepositorio>();
    return widget.profesor ? repo.misAlumnos() : repo.misProfesores();
  }

  @override
  void initState() {
    super.initState();
    futuro = cargar();
  }

  void recargar() => setState(() => futuro = cargar());

  Future<void> elegir(Json contacto) async {
    if (abriendo) return;
    final repo = context.read<MensajesRepositorio>();
    setState(() => abriendo = true);
    try {
      final id = idDe(contacto['id']);
      final conversacion = widget.profesor
          ? await repo.abrirDirectaConAlumno(id)
          : await repo.abrirDirectaConProfesor(id);
      if (!mounted) return;
      Navigator.pop(context, conversacion);
    } catch (e) {
      if (!mounted) return;
      avisar(context, textoDeError(e), error: true);
    } finally {
      if (mounted) setState(() => abriendo = false);
    }
  }

  @override
  Widget build(BuildContext context) =>
      ConAvisoCopia(child: _pantalla(context));

  Widget _pantalla(BuildContext context) {
    return Scaffold(
      backgroundColor: fondo,
      appBar: AppBar(
        title: Text(widget.profesor ? 'Escribir a un alumno' : 'Escribir a un profesor'),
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
          final f = filtro.toLowerCase();
          final contactos = snap.data!
              .where((c) => '${c['nombre']}'.toLowerCase().contains(f))
              .toList();
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              TextField(
                decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search_rounded),
                  hintText: 'Buscar por nombre',
                  isDense: true,
                ),
                onChanged: (v) => setState(() => filtro = v.trim()),
              ),
              const SizedBox(height: 14),
              if (abriendo) const LinearProgressIndicator(),
              if (contactos.isEmpty)
                Vacio(
                  Icons.person_search_rounded,
                  widget.profesor
                      ? 'No hay alumnos activos en tus grupos'
                      : 'No tienes profesores en grupos activos',
                )
              else
                for (final c in contactos) ...[
                  Tarjeta(
                    onTap: abriendo ? null : () => elegir(c),
                    child: Row(
                      children: [
                        CircleAvatar(
                          backgroundColor: const Color(0xFFEEF2FF),
                          child: Text(
                            '${c['nombre']}'.isEmpty
                                ? '?'
                                : '${c['nombre']}'[0].toUpperCase(),
                            style: const TextStyle(color: azul),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                '${c['nombre']}',
                                style: const TextStyle(
                                  color: oscuro,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              Text(
                                '${c['detalle']}',
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(color: gris, fontSize: 12),
                              ),
                            ],
                          ),
                        ),
                        const Icon(Icons.chevron_right_rounded, color: gris),
                      ],
                    ),
                  ),
                  const SizedBox(height: 10),
                ],
            ],
          );
        },
      ),
    );
  }
}
