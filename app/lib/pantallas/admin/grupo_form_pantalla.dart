import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import 'comun_admin.dart';

/// Alta (grupo == null) o edición de un grupo. Al crear se elige materia,
/// periodo y profesor (el grupo queda en el centro del profesor). Al editar se
/// puede cambiar profesor (del mismo centro), clave y cupo.
class GrupoFormPantalla extends StatefulWidget {
  final Json? grupo;
  const GrupoFormPantalla({super.key, this.grupo});

  @override
  State<GrupoFormPantalla> createState() => _GrupoFormState();
}

class _GrupoFormState extends State<GrupoFormPantalla>
    with ConCentros<GrupoFormPantalla> {
  final form = GlobalKey<FormState>();
  late final clave = TextEditingController(text: widget.grupo?['clave'] ?? '');
  late final cupo = TextEditingController(
    text: '${widget.grupo?['cupo'] ?? 30}',
  );
  int? materiaId;
  int? periodoId;
  late int? profesorId = widget.grupo == null
      ? null
      : idDe(widget.grupo!['profesor_id']);
  bool guardando = false;
  late final Future<List<List<Json>>> catalogos = _catalogos();

  bool get nuevo => widget.grupo == null;

  Future<List<List<Json>>> _catalogos() async {
    final repo = context.read<AdminRepositorio>();
    final r = await Future.wait([
      repo.materias(),
      repo.periodos(),
      _profesoresActivos(repo),
    ]);
    return r;
  }

  /// Todos los profesores activos (del centro del grupo al editar), página por
  /// página: con solo la primera (50) el profe actual podía no salir.
  /// Al editar, el profe actual siempre queda en la lista aunque esté de baja:
  /// si el combo tiene un valor que no está entre sus opciones, truena.
  Future<List<Json>> _profesoresActivos(AdminRepositorio repo) async {
    final centroId = nuevo ? null : idDe(widget.grupo!['centro_academico_id']);
    final todos = <Json>[];
    for (var desde = 0; ;) {
      final pagina = await repo.profesores(
        activo: true,
        centroId: centroId,
        desde: desde,
      );
      todos.addAll(pagina);
      if (pagina.length < paginaAdmin) break;
      desde = idDe(pagina.last['profesor_id']);
    }
    final actual = profesorId;
    if (actual != null && !todos.any((p) => idDe(p['profesor_id']) == actual)) {
      todos.insert(0, {
        'profesor_id': actual,
        'nombre': '${widget.grupo!['profesor']}',
        'apellidos': '',
        'centro_academico_id': widget.grupo!['centro_academico_id'],
        'activo': false,
      });
    }
    return todos;
  }

  @override
  void dispose() {
    clave.dispose();
    cupo.dispose();
    super.dispose();
  }

  Future<void> guardar() async {
    if (!form.currentState!.validate()) return;
    final repo = context.read<AdminRepositorio>();
    setState(() => guardando = true);
    try {
      if (nuevo) {
        await repo.crearGrupo({
          'materia_id': materiaId,
          'periodo_id': periodoId,
          'profesor_id': profesorId,
          'clave': clave.text.trim(),
          'cupo': int.parse(cupo.text.trim()),
        });
      } else {
        final g = widget.grupo!;
        final c = <String, dynamic>{
          if (profesorId != idDe(g['profesor_id'])) 'profesor_id': profesorId,
          if (clave.text.trim() != g['clave']) 'clave': clave.text.trim(),
          if (int.parse(cupo.text.trim()) != g['cupo'])
            'cupo': int.parse(cupo.text.trim()),
        };
        if (c.isEmpty) {
          if (mounted) Navigator.pop(context, false);
          return;
        }
        await repo.cambiarGrupo(idDe(g['grupo_id']), c);
      }
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        avisar(context, textoDeError(e), error: true);
        setState(() => guardando = false);
      }
    }
  }

  DropdownButtonFormField<int> combo(
    String clave,
    String etiqueta,
    int? valor,
    List<DropdownMenuItem<int>> items,
    ValueChanged<int?> alCambiar,
  ) => DropdownButtonFormField<int>(
    key: Key(clave),
    initialValue: valor,
    isExpanded: true,
    decoration: InputDecoration(labelText: etiqueta),
    items: items,
    validator: (v) => v == null ? 'Obligatorio' : null,
    onChanged: guardando ? null : alCambiar,
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: fondo,
    appBar: barraAdmin(nuevo ? 'Nuevo grupo' : 'Editar grupo'),
    body: ConAvisoCopia(
      child: FutureBuilder<List<List<Json>>>(
        future: catalogos,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(child: Text(textoDeError(snap.error)));
          }
          final [materias, periodos, profesores] = snap.data!;
          return Form(
            key: form,
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (nuevo) ...[
                    combo('grupo-materia', 'Materia', materiaId, [
                      for (final m in materias)
                        DropdownMenuItem(
                          value: idDe(m['materia_id']),
                          child: Text('${m['clave']} · ${m['nombre']}'),
                        ),
                    ], (v) => setState(() => materiaId = v)),
                    const SizedBox(height: 14),
                    combo('grupo-periodo', 'Periodo', periodoId, [
                      for (final p in periodos)
                        DropdownMenuItem(
                          value: idDe(p['periodo_id']),
                          child: Text('${p['clave']}'),
                        ),
                    ], (v) => setState(() => periodoId = v)),
                    const SizedBox(height: 14),
                  ] else
                    Padding(
                      padding: const EdgeInsets.only(bottom: 14),
                      child: Text(
                        '${widget.grupo!['materia']} · ${widget.grupo!['periodo']}'
                        ' · ${centro(widget.grupo!['centro_academico_id'])}',
                        style: const TextStyle(color: gris),
                      ),
                    ),
                  combo('grupo-profesor', 'Profesor', profesorId, [
                    for (final p in profesores)
                      DropdownMenuItem(
                        value: idDe(p['profesor_id']),
                        child: Text(
                          p['activo'] == false
                              ? '${p['nombre']} (actual, no está activo)'
                              : '${p['apellidos']} ${p['nombre']} · '
                                    '${centro(p['centro_academico_id'])}',
                        ),
                      ),
                  ], (v) => setState(() => profesorId = v)),
                  const SizedBox(height: 14),
                  TextFormField(
                    key: const Key('grupo-clave'),
                    controller: clave,
                    enabled: !guardando,
                    decoration: const InputDecoration(
                      labelText: 'Clave (ej. 7A)',
                    ),
                    validator: obligatorio(5),
                  ),
                  const SizedBox(height: 14),
                  TextFormField(
                    key: const Key('grupo-cupo'),
                    controller: cupo,
                    enabled: !guardando,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'Cupo'),
                    validator: entero(1, 500),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    nuevo
                        ? 'El grupo queda en el centro (fragmento) del profesor.'
                        : 'Solo profesores del mismo centro. El cupo no puede ser '
                              'menor que los inscritos.',
                    style: const TextStyle(color: gris, fontSize: 12),
                  ),
                  const SizedBox(height: 20),
                  FilledButton.icon(
                    onPressed: guardando ? null : guardar,
                    icon: const Icon(Icons.save_rounded),
                    label: Text(nuevo ? 'Crear grupo' : 'Guardar cambios'),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    ),
  );
}
