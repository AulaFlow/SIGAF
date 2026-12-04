import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/examenes_repositorio.dart';
import '../../widgets/estado.dart';
import 'comun_examenes.dart';
import 'crear_examen_pantalla.dart';
import 'resultados_examen_pantalla.dart';
import '../../widgets/aviso_copia.dart';

class ExamenesGrupoPantalla extends StatefulWidget {
  final Json grupo;

  const ExamenesGrupoPantalla({super.key, required this.grupo});

  @override
  State<ExamenesGrupoPantalla> createState() => _ExamenesGrupoState();
}

class _ExamenesGrupoState extends State<ExamenesGrupoPantalla> {
  late Future<List<Json>> futuro;

  int get grupoId => idDe(widget.grupo['grupo_id']);

  @override
  void initState() {
    super.initState();
    futuro = context.read<ExamenesRepositorio>().examenesDeGrupo(grupoId);
  }

  void recargar() {
    setState(() {
      futuro = context.read<ExamenesRepositorio>().examenesDeGrupo(grupoId);
    });
  }

  Future<void> nuevo() async {
    final creado = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => CrearExamenPantalla(
          grupoId: grupoId,
          materia: '${widget.grupo['materia']}',
        ),
      ),
    );
    if (creado == true && mounted) recargar();
  }

  Future<void> abrir(Json examen) async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => ResultadosExamenPantalla(examen: examen),
      ),
    );
    if (mounted) recargar();
  }

  Widget tarjeta(Json e) {
    final enLinea = e['tipo'] == 'en_linea';
    final ahora = DateTime.now();
    final abre = leerFecha(e['abre_en']);
    final cierra = leerFecha(e['cierra_en']);
    var estado = 'Abierto';
    var color = azul;
    if (abre != null && ahora.isBefore(abre)) {
      estado = 'Próximo';
      color = cian;
    } else if (cierra != null && ahora.isAfter(cierra)) {
      estado = 'Cerrado';
      color = gris;
    }
    final sinCalificar = numeroDe(e['sin_calificar']) ?? 0;
    return Tarjeta(
      onTap: () => abrir(e),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                enLinea ? Icons.quiz_rounded : Icons.upload_file_rounded,
                color: violeta,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  '${e['titulo']}',
                  style: const TextStyle(
                    color: oscuro,
                    fontWeight: FontWeight.bold,
                    fontSize: 16,
                  ),
                ),
              ),
              Etiqueta(estado, color),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            '${formatoFecha(e['abre_en'])} a ${formatoFecha(e['cierra_en'])}',
            style: const TextStyle(color: gris, fontSize: 13),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              Etiqueta(
                enLinea ? '${e['preguntas']} preguntas' : 'De archivo',
                violeta,
              ),
              Etiqueta(
                '${e['enviados']} enviados',
                verde,
                icono: Icons.how_to_reg_rounded,
              ),
              if (!enLinea && sinCalificar > 0)
                Etiqueta(
                  '${formatoNota(sinCalificar)} sin calificar',
                  naranja,
                  icono: Icons.pending_actions_rounded,
                ),
              Etiqueta(
                'Promedio ${formatoNota(e['promedio'])}',
                colorNota(e['promedio']),
              ),
            ],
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
        title: Text('${widget.grupo['materia']} · ${widget.grupo['clave']}'),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: nuevo,
        icon: const Icon(Icons.add_rounded),
        label: const Text('Nuevo examen'),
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
          final examenes = snap.data!;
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
                if (examenes.isEmpty)
                  const Vacio(
                    Icons.quiz_outlined,
                    'Este grupo aún no tiene exámenes.\n'
                    'Crea uno con "Nuevo examen".',
                  )
                else
                  for (final e in examenes) ...[
                    tarjeta(e),
                    const SizedBox(height: 12),
                  ],
              ],
            ),
          );
        },
      ),
    );
  }
}
