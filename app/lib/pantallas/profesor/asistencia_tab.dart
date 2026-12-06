import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../../widgets/estado.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import 'comun_profe.dart';

/// Pasar lista de un día (hoy por defecto) o corregir la de un día anterior.
/// La API no acepta fechas futuras. Solo se manda lo que cambió, y si falla
/// al guardar no se pierde lo marcado.
class AsistenciaTab extends StatefulWidget {
  final int grupoId;
  const AsistenciaTab({super.key, required this.grupoId});

  @override
  State<AsistenciaTab> createState() => _AsistenciaTabState();
}

// Se mantiene viva al cambiar de pestaña: si no, se perdería lo marcado.
class _AsistenciaTabState extends State<AsistenciaTab>
    with AutomaticKeepAliveClientMixin {
  DateTime fecha = DateUtils.dateOnly(DateTime.now());
  List<Json> alumnos = [];
  final cambios = <int, String>{}; // alumno_id -> estado aún no guardado
  String? error;
  bool cargando = true;
  bool guardando = false;
  int _consulta = 0; // para ignorar la respuesta de un día que ya no se ve

  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    cargar();
  }

  Future<void> cargar() async {
    final consulta = ++_consulta;
    setState(() {
      cargando = true;
      error = null;
    });
    try {
      final lista = await context.read<ProfesorRepositorio>().asistencia(
        widget.grupoId,
        fecha,
      );
      if (!mounted || consulta != _consulta) return;
      setState(() {
        alumnos = lista;
        cargando = false;
      });
    } catch (e) {
      if (!mounted || consulta != _consulta) return;
      setState(() {
        error = textoDeError(e);
        cargando = false;
      });
    }
  }

  String? estadoDe(Json a) =>
      cambios[idDe(a['alumno_id'])] ?? a['estado'] as String?;

  void marcar(Json a, String estado) {
    final id = idDe(a['alumno_id']);
    setState(() {
      if (a['estado'] == estado) {
        cambios.remove(id); // quedó como estaba guardado
      } else {
        cambios[id] = estado;
      }
    });
  }

  void marcarPresentes() {
    setState(() {
      for (final a in alumnos) {
        if (estadoDe(a) == null) cambios[idDe(a['alumno_id'])] = 'presente';
      }
    });
  }

  Future<bool> descartar() async =>
      cambios.isEmpty ||
      await confirmar(
        context,
        titulo: 'Cambios sin guardar',
        mensaje: 'Si continúas se pierde lo que marcaste.',
        aceptar: 'Descartar',
        icono: Icons.warning_amber_rounded,
      );

  Future<void> elegirFecha() async {
    final hoy = DateUtils.dateOnly(DateTime.now());
    final elegida = await showDatePicker(
      context: context,
      initialDate: fecha,
      firstDate: hoy.subtract(const Duration(days: 365)),
      lastDate: hoy,
    );
    if (elegida == null || !mounted) return;
    if (DateUtils.isSameDay(elegida, fecha)) return;
    if (!await descartar() || !mounted) return;
    cambios.clear(); // ya se confirmó: no deben aplicarse a otro día
    alumnos = [];
    fecha = elegida;
    await cargar();
  }

  Future<void> guardar() async {
    setState(() => guardando = true);
    try {
      final r = await context.read<ProfesorRepositorio>().pasarLista(
        widget.grupoId,
        fecha,
        Map.of(cambios),
      );
      if (!mounted) return;
      cambios.clear(); // ya están en la base, aunque falle la recarga
      avisar(context, 'Lista guardada: ${r['registradas']} alumnos');
      await cargar();
    } catch (e) {
      // Lo marcado se queda: se puede reintentar.
      if (mounted) avisar(context, textoDeError(e), error: true);
    } finally {
      if (mounted) setState(() => guardando = false);
    }
  }

  static Color color(String estado) => switch (estado) {
    'presente' => verde,
    'retardo' => naranja,
    'falta' => rojo,
    _ => cian,
  };

  Widget fila(Json a) {
    final id = idDe(a['alumno_id']);
    final actual = estadoDe(a);
    return Tarjeta(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  nombreCompleto(a),
                  style: const TextStyle(
                    color: oscuro,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              if (cambios.containsKey(id))
                const Etiqueta('Sin guardar', naranja)
              else if (a['estado'] == null)
                const Etiqueta('Sin registrar', gris)
              else
                const Etiqueta('Guardada', azul, icono: Icons.check_rounded),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              for (final e in estadosAsistencia)
                ChoiceChip(
                  key: Key('asistencia-$id-$e'),
                  label: Text(e[0].toUpperCase() + e.substring(1)),
                  selected: actual == e,
                  selectedColor: color(e).withValues(alpha: 0.18),
                  onSelected: guardando ? null : (_) => marcar(a, e),
                ),
            ],
          ),
        ],
      ),
    );
  }

  Widget lista() {
    if (cargando) return const Center(child: CircularProgressIndicator());
    if (error != null) return MensajeError(texto: error!, reintentar: cargar);
    if (alumnos.isEmpty) {
      return const Vacio(Icons.people_outline, 'Este grupo no tiene alumnos');
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: alumnos.length,
      itemBuilder: (_, i) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: fila(alumnos[i]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final ocupado = cargando || guardando;
    final faltan = alumnos.where((a) => estadoDe(a) == null).length;
    return PopScope(
      canPop: cambios.isEmpty && !guardando,
      onPopInvokedWithResult: (salio, _) async {
        if (salio || guardando) return;
        final navegador = Navigator.of(context);
        if (!await descartar() || !mounted) return;
        setState(cambios.clear);
        // canPop se actualiza hasta el siguiente cuadro.
        WidgetsBinding.instance.addPostFrameCallback((_) => navegador.pop());
      },
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: ocupado ? null : elegirFecha,
                        icon: const Icon(Icons.calendar_month_rounded),
                        label: Text(
                          'Día: ${formatoFecha(fecha).split(' ').first}',
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    FilledButton.icon(
                      onPressed: ocupado || cambios.isEmpty ? null : guardar,
                      icon: const Icon(Icons.save_rounded),
                      label: const Text('Guardar lista'),
                    ),
                  ],
                ),
                if (!cargando && error == null && faltan > 0)
                  TextButton.icon(
                    onPressed: guardando ? null : marcarPresentes,
                    icon: const Icon(Icons.done_all_rounded),
                    label: Text('Marcar presentes a los que faltan ($faltan)'),
                  ),
                Text(
                  cambios.isEmpty
                      ? 'Marca solo lo que cambie; si ya había lista ese día, '
                            'guardar la corrige.'
                      : 'Sin guardar: ${cambios.length}',
                  style: const TextStyle(color: gris, fontSize: 12),
                ),
              ],
            ),
          ),
          Expanded(child: lista()),
        ],
      ),
    );
  }
}
