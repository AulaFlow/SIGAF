import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/examenes_repositorio.dart';
import '../../widgets/estado.dart';
import 'comun_examenes.dart';
import 'examen_alumno_pantalla.dart';
import '../../widgets/aviso_copia.dart';

class ExamenesAlumnoPantalla extends StatefulWidget {
  const ExamenesAlumnoPantalla({super.key});

  @override
  State<ExamenesAlumnoPantalla> createState() => _ExamenesAlumnoState();
}

class _ExamenesAlumnoState extends State<ExamenesAlumnoPantalla> {
  late Future<List<Json>> futuro;

  @override
  void initState() {
    super.initState();
    futuro = context.read<ExamenesRepositorio>().misExamenes();
  }

  void recargar() {
    setState(() {
      futuro = context.read<ExamenesRepositorio>().misExamenes();
    });
  }

  Future<void> abrir(Json examen) async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => ExamenAlumnoPantalla(
          examenId: idDe(examen['examen_id']),
          titulo: '${examen['titulo']}',
        ),
      ),
    );
    if (mounted) recargar();
  }

  int prioridad(Json e) {
    if (e['estado'] == 'abierto' && e['enviado'] != true) return 0;
    if (e['estado'] == 'proximo') return 1;
    return 2;
  }

  ({String texto, Color color, String detalle}) situacion(Json e) {
    final enviado = e['enviado'] == true;
    if (enviado) {
      return e['puntaje'] == null
          ? (texto: 'Enviado', color: verde, detalle: 'Pendiente de calificar')
          : (
              texto: 'Enviado',
              color: verde,
              detalle: 'Calificación: ${formatoNota(e['puntaje'])} / 10',
            );
    }
    return switch (e['estado']) {
      'abierto' => (
        texto: 'Abierto',
        color: azul,
        detalle: 'Cierra el ${formatoFecha(e['cierra_en'])}',
      ),
      'proximo' => (
        texto: 'Próximo',
        color: cian,
        detalle: 'Abre el ${formatoFecha(e['abre_en'])}',
      ),
      _ => (
        texto: 'No presentado',
        color: rojo,
        detalle: 'Cerró el ${formatoFecha(e['cierra_en'])}',
      ),
    };
  }

  Widget tarjeta(Json e) {
    final s = situacion(e);
    final enLinea = e['tipo'] == 'en_linea';
    return Tarjeta(
      onTap: () => abrir(e),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: s.color.withValues(alpha: 0.1),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Icon(
              enLinea ? Icons.quiz_rounded : Icons.upload_file_rounded,
              color: s.color,
            ),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${e['titulo']}',
                  style: const TextStyle(
                    color: oscuro,
                    fontWeight: FontWeight.bold,
                    fontSize: 16,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  '${e['materia']} · ${enLinea ? 'En línea' : 'De archivo'}',
                  style: const TextStyle(color: gris, fontSize: 13),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Etiqueta(s.texto, s.color),
                    Text(
                      s.detalle,
                      style: const TextStyle(color: gris, fontSize: 12),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const Icon(Icons.chevron_right_rounded, color: gris),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) =>
      ConAvisoCopia(child: _pantalla(context));

  Widget _pantalla(BuildContext context) {
    return FutureBuilder<List<Json>>(
      future: futuro,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          return MensajeError(texto: textoDeError(snap.error), reintentar: recargar);
        }
        final examenes = [
          for (final p in [0, 1, 2])
            ...snap.data!.where((e) => prioridad(e) == p),
        ];
        final pendientes = examenes.where((e) => prioridad(e) == 0).length;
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
              const Titulo('Mis exámenes'),
              const SizedBox(height: 4),
              Text(
                pendientes == 0
                    ? 'No tienes exámenes abiertos por contestar'
                    : pendientes == 1
                    ? 'Tienes 1 examen abierto por contestar'
                    : 'Tienes $pendientes exámenes abiertos por contestar',
                style: const TextStyle(color: gris),
              ),
              const SizedBox(height: 18),
              if (examenes.isEmpty)
                const Vacio(Icons.quiz_outlined, 'Aún no tienes exámenes')
              else
                for (final e in examenes) ...[
                  tarjeta(e),
                  const SizedBox(height: 12),
                ],
            ],
          ),
        );
      },
    );
  }
}
