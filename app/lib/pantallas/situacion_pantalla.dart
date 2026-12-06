import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../config.dart';
import '../servicios/sesion.dart';

class SituacionPantalla extends StatefulWidget {
  const SituacionPantalla({super.key});

  @override
  State<SituacionPantalla> createState() => _SituacionState();
}

class _SituacionState extends State<SituacionPantalla> {
  late Future<Map<String, dynamic>> situacion;
  late Future<List<Map<String, dynamic>>> actividad;

  @override
  void initState() {
    super.initState();
    cargar();
  }

  void cargar() {
    final api = context.read<Sesion>().api;

    situacion = demo
        ? Future.value(<String, dynamic>{
            'materias_aprobadas': 24,
            'materias_reprobadas': 1,
            'creditos_aprobados': 180,
            'promedio_general': 8.7,
          })
        : api
              .request('GET', '/alumno/situacion')
              .then((r) => Map<String, dynamic>.from(r as Map));

    actividad = demo
        ? Future.value(<Map<String, dynamic>>[
            {
              'periodo': '2026-AGO-DIC',
              'entregas_a_tiempo': 15,
              'entregas_tardias': 2,
              'no_entregadas': 1,
              'faltas': 3,
            },
          ])
        : api
              .request('GET', '/alumno/actividad')
              .then(
                (r) => (r as List)
                    .map((e) => Map<String, dynamic>.from(e as Map))
                    .toList(),
              );
  }

  Widget indicador(String titulo, dynamic valor, IconData icono) {
    return SizedBox(
      width: 155,
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icono, color: const Color(0xFF4F46E5)),
              const SizedBox(height: 12),
              Text(
                '${valor ?? "--"}',
                style: const TextStyle(
                  fontSize: 28,
                  fontWeight: FontWeight.bold,
                ),
              ),
              Text(titulo),
            ],
          ),
        ),
      ),
    );
  }

  Widget error(Object? e) => Card(
    child: ListTile(
      leading: const Icon(Icons.error_outline),
      title: Text('$e'),
      trailing: IconButton(
        tooltip: 'Reintentar',
        icon: const Icon(Icons.refresh),
        onPressed: () => setState(cargar),
      ),
    ),
  );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Mi situacion academica'),
        actions: [
          IconButton(
            tooltip: 'Actualizar',
            onPressed: () => setState(cargar),
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          if (demo) const Text('DEMO - Datos simulados'),
          const Text(
            'Resumen academico',
            style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          const Text('Informacion academica de PostgreSQL'),
          const SizedBox(height: 12),
          FutureBuilder<Map<String, dynamic>>(
            future: situacion,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) {
                return const Center(child: CircularProgressIndicator());
              }
              if (snapshot.hasError) {
                return error(snapshot.error);
              }
              final d = snapshot.data!;
              return Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  indicador(
                    'Promedio',
                    d['promedio_general'],
                    Icons.trending_up,
                  ),
                  indicador('Creditos', d['creditos_aprobados'], Icons.school),
                  indicador(
                    'Aprobadas',
                    d['materias_aprobadas'],
                    Icons.check_circle_outline,
                  ),
                  indicador(
                    'Reprobadas',
                    d['materias_reprobadas'],
                    Icons.warning_amber,
                  ),
                ],
              );
            },
          ),
          const SizedBox(height: 30),
          const Text(
            'Mi actividad',
            style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          const Text('Indicadores de MongoDB. Actualizacion por lotes.'),
          const SizedBox(height: 12),
          FutureBuilder<List<Map<String, dynamic>>>(
            future: actividad,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) {
                return const Center(child: CircularProgressIndicator());
              }
              if (snapshot.hasError) {
                return error(snapshot.error);
              }
              final datos = snapshot.data!;
              if (datos.isEmpty) {
                return const Text('Todavia no hay actividad registrada.');
              }
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (final d in datos)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${d['periodo']}',
                              style: const TextStyle(
                                fontSize: 20,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                            Wrap(
                              spacing: 8,
                              runSpacing: 8,
                              children: [
                                indicador(
                                  'A tiempo',
                                  d['entregas_a_tiempo'],
                                  Icons.task_alt,
                                ),
                                indicador(
                                  'Tardias',
                                  d['entregas_tardias'],
                                  Icons.schedule,
                                ),
                                indicador(
                                  'Sin entregar',
                                  d['no_entregadas'],
                                  Icons.assignment_late,
                                ),
                                indicador(
                                  'Faltas',
                                  d['faltas'],
                                  Icons.event_busy,
                                ),
                              ],
                            ),
                            if (d['actualizado_en'] != null)
                              Text('Actualizado: ${d['actualizado_en']}'),
                          ],
                        ),
                      ),
                    ),
                ],
              );
            },
          ),
        ],
      ),
    );
  }
}
