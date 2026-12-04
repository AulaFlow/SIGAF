import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/alumno_repositorio.dart';
import '../../widgets/estado.dart';
import '../examenes/comun_examenes.dart';
import '../../widgets/aviso_copia.dart';

/// Las tareas que el alumno ya mandó, con su calificación cuando el profe la pone.
class EntregasPantalla extends StatefulWidget {
  const EntregasPantalla({super.key});

  @override
  State<EntregasPantalla> createState() => _EntregasState();
}

class _EntregasState extends State<EntregasPantalla> {
  late Future<Resultado> futuro;

  @override
  void initState() {
    super.initState();
    futuro = context.read<AlumnoRepositorio>().entregas();
  }

  void recargar() {
    setState(() {
      futuro = context.read<AlumnoRepositorio>().entregas();
    });
  }

  Widget resumen(List<Map<String, dynamic>> entregas) {
    final notas = entregas
        .map((e) => numeroDe(e['calificacion']))
        .whereType<double>()
        .toList();
    final promedio = notas.isEmpty
        ? null
        : notas.reduce((a, b) => a + b) / notas.length;
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        Etiqueta(
          '${entregas.length} entregadas',
          azul,
          icono: Icons.task_alt_rounded,
        ),
        Etiqueta(
          '${notas.length} calificadas',
          verde,
          icono: Icons.grading_rounded,
        ),
        Etiqueta(
          '${entregas.length - notas.length} sin calificar',
          naranja,
          icono: Icons.pending_actions_rounded,
        ),
        Etiqueta(
          'Promedio ${formatoNota(promedio)}',
          colorNota(promedio),
          icono: Icons.insights_rounded,
        ),
      ],
    );
  }

  Widget tarjeta(Map<String, dynamic> e) {
    final calificada = e['calificacion'] != null;
    final tardia = e['estado'] == 'tardia';
    final retro = '${e['retroalimentacion'] ?? ''}'.trim();
    final archivo = e['archivo_ruta'];
    return Tarjeta(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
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
                    Text(
                      '${e['materia']}',
                      style: const TextStyle(color: gris, fontSize: 13),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 8,
                ),
                decoration: BoxDecoration(
                  color: (calificada ? colorNota(e['calificacion']) : naranja)
                      .withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  calificada
                      ? '${formatoNota(e['calificacion'])} / 10'
                      : 'Sin calificar',
                  style: TextStyle(
                    color: calificada ? colorNota(e['calificacion']) : naranja,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              Etiqueta(
                tardia ? 'Tardía' : 'A tiempo',
                tardia ? naranja : verde,
                icono: tardia ? Icons.schedule_rounded : Icons.check_rounded,
              ),
              Etiqueta(
                'Entregada ${formatoFecha(e['entregada_en'])}',
                cian,
                icono: Icons.event_available_rounded,
              ),
            ],
          ),
          if (archivo != null) ...[
            const SizedBox(height: 8),
            Row(
              children: [
                const Icon(Icons.attach_file_rounded, size: 16, color: gris),
                const SizedBox(width: 4),
                Expanded(
                  child: Text(
                    nombreArchivo(archivo),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: gris, fontSize: 12),
                  ),
                ),
              ],
            ),
          ],
          if (retro.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: fondo,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Comentarios del profesor',
                    style: TextStyle(
                      color: oscuro,
                      fontWeight: FontWeight.w600,
                      fontSize: 12,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(retro),
                ],
              ),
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
    return FutureBuilder<Resultado>(
      future: futuro,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          return MensajeError(texto: textoDeError(snap.error), reintentar: recargar);
        }
        final r = snap.data!;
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
              if (r.offline) ...[
                Tarjeta(
                  borde: naranja.withValues(alpha: 0.4),
                  child: Row(
                    children: [
                      const Icon(Icons.cloud_off_rounded, color: naranja),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          'Sin conexión: datos guardados el '
                          '${formatoFecha(r.fecha)}',
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),
              ],
              resumen(r.items),
              const SizedBox(height: 16),
              if (r.items.isEmpty)
                const Vacio(
                  Icons.inbox_rounded,
                  'Todavía no has entregado tareas',
                )
              else
                for (final e in r.items) ...[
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
