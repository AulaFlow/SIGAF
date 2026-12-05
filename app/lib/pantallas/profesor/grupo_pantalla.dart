import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../../servicios/api_cliente.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import '../examenes/examenes_profe_pantalla.dart';
import '../mensajes/conversaciones_pantalla.dart';
import 'alumnos_tab.dart';
import 'asistencia_tab.dart';
import 'comun_profe.dart';
import 'tareas_tab.dart';

/// Un grupo del profesor, en cuatro pestañas. Exámenes y mensajes abren las
/// pantallas que ya existían (ExamenesGrupoPantalla y ConversacionesPantalla).
class GrupoPantalla extends StatelessWidget {
  final Json grupo;
  const GrupoPantalla({super.key, required this.grupo});

  int get grupoId => idDe(grupo['grupo_id']);

  void abrirExamenes(BuildContext context) => Navigator.of(context).push(
    MaterialPageRoute(builder: (_) => ExamenesGrupoPantalla(grupo: grupo)),
  );

  void abrirMensajes(BuildContext context) => Navigator.of(context).push(
    MaterialPageRoute(
      builder: (_) => const ConversacionesPantalla(conScaffold: true),
    ),
  );

  @override
  Widget build(BuildContext context) => DefaultTabController(
    length: 4,
    child: Scaffold(
      backgroundColor: fondo,
      appBar: AppBar(
        title: Text('${grupo['materia']} · ${grupo['clave']}'),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        actions: [
          IconButton(
            tooltip: 'Exámenes',
            onPressed: () => abrirExamenes(context),
            icon: const Icon(Icons.quiz_rounded),
          ),
          IconButton(
            tooltip: 'Mensajes',
            onPressed: () => abrirMensajes(context),
            icon: const Icon(Icons.forum_rounded),
          ),
        ],
        bottom: const TabBar(
          isScrollable: true,
          tabAlignment: TabAlignment.start,
          labelColor: azul,
          unselectedLabelColor: gris,
          indicatorColor: azul,
          tabs: [
            Tab(icon: Icon(Icons.insights_rounded), text: 'Resumen'),
            Tab(icon: Icon(Icons.people_alt_rounded), text: 'Alumnos'),
            Tab(icon: Icon(Icons.fact_check_rounded), text: 'Asistencia'),
            Tab(icon: Icon(Icons.assignment_rounded), text: 'Tareas'),
          ],
        ),
      ),
      body: ConAvisoCopia(
        child: TabBarView(
          children: [
            ResumenTab(
              grupo: grupo,
              abrirExamenes: () => abrirExamenes(context),
              abrirMensajes: () => abrirMensajes(context),
            ),
            AlumnosTab(grupoId: grupoId),
            AsistenciaTab(grupoId: grupoId),
            TareasTab(grupoId: grupoId),
          ],
        ),
      ),
    ),
  );
}

class ResumenTab extends StatefulWidget {
  final Json grupo;
  final VoidCallback abrirExamenes;
  final VoidCallback abrirMensajes;

  const ResumenTab({
    super.key,
    required this.grupo,
    required this.abrirExamenes,
    required this.abrirMensajes,
  });

  @override
  State<ResumenTab> createState() => _ResumenTabState();
}

class _ResumenTabState extends State<ResumenTab> {
  late Future<List<Json>?> futuro;

  int get grupoId => idDe(widget.grupo['grupo_id']);

  @override
  void initState() {
    super.initState();
    futuro = cargar();
  }

  /// null si el análisis (MongoDB) no está disponible: el resto del grupo
  /// sigue funcionando sin él.
  Future<List<Json>?> cargar() async {
    try {
      return await context.read<ProfesorRepositorio>().resumen(grupoId);
    } on ApiError catch (e) {
      if (e.status == 503) return null;
      rethrow;
    }
  }

  // Con llaves: setState no acepta una función que regrese un Future.
  void recargar() => setState(() {
    futuro = cargar();
  });

  Widget dato(String titulo, String valor, Color color, IconData icono) =>
      Expanded(
        child: Tarjeta(
          child: Column(
            children: [
              Icon(icono, color: color),
              const SizedBox(height: 6),
              Text(
                valor,
                style: TextStyle(
                  color: color,
                  fontSize: 22,
                  fontWeight: FontWeight.bold,
                ),
              ),
              Text(titulo, style: const TextStyle(color: gris, fontSize: 12)),
            ],
          ),
        ),
      );

  String porcentaje(dynamic v) {
    final n = numeroDe(v);
    return n == null ? '—' : '${n.toStringAsFixed(0)}%';
  }

  Widget accion(String texto, IconData icono, VoidCallback alTocar) => Tarjeta(
    onTap: alTocar,
    child: Row(
      children: [
        Icon(icono, color: violeta),
        const SizedBox(width: 12),
        Expanded(
          child: Text(
            texto,
            style: const TextStyle(color: oscuro, fontWeight: FontWeight.w600),
          ),
        ),
        const Icon(Icons.chevron_right_rounded, color: gris),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Cargar<List<Json>?>(
    futuro: futuro,
    reintentar: recargar,
    builder: (context, filas) {
      final r = filas == null || filas.isEmpty ? null : filas.first;
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(
            'Grupo ${widget.grupo['clave']} · ${widget.grupo['periodo']} · '
            '${widget.grupo['inscritos']} de ${widget.grupo['cupo']} inscritos',
            style: const TextStyle(color: gris),
          ),
          const SizedBox(height: 12),
          if (r == null)
            Tarjeta(
              child: Text(
                filas == null
                    ? 'El resumen no está disponible ahora (análisis en '
                          'MongoDB). Lo demás del grupo funciona normal.'
                    : 'Todavía no hay datos para el resumen de este grupo.',
                style: const TextStyle(color: gris),
              ),
            )
          else
            Row(
              children: [
                dato(
                  'Promedio',
                  formatoNota(r['promedio']),
                  colorNota(r['promedio']),
                  Icons.grade_rounded,
                ),
                const SizedBox(width: 10),
                dato(
                  'Aprobados',
                  porcentaje(r['pct_aprobados']),
                  verde,
                  Icons.check_circle_rounded,
                ),
                const SizedBox(width: 10),
                dato(
                  'Asistencia',
                  porcentaje(r['pct_asistencia']),
                  cian,
                  Icons.event_available_rounded,
                ),
              ],
            ),
          const SizedBox(height: 16),
          accion(
            'Exámenes del grupo',
            Icons.quiz_rounded,
            widget.abrirExamenes,
          ),
          const SizedBox(height: 10),
          accion('Mensajes', Icons.forum_rounded, widget.abrirMensajes),
        ],
      );
    },
  );
}
