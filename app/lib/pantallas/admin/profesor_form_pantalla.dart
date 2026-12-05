import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import 'comun_admin.dart';

/// Alta (profesor == null) o edición de un profesor. El centro no se cambia:
/// decide en qué fragmento vive y qué grupos puede dar.
class ProfesorFormPantalla extends StatefulWidget {
  final Json? profesor;
  const ProfesorFormPantalla({super.key, this.profesor});

  @override
  State<ProfesorFormPantalla> createState() => _ProfesorFormState();
}

class _ProfesorFormState extends State<ProfesorFormPantalla>
    with ConCentros<ProfesorFormPantalla> {
  final form = GlobalKey<FormState>();
  late final correo = TextEditingController(
    text: widget.profesor?['correo'] ?? '',
  );
  final contrasena = TextEditingController();
  late final numEmpleado = TextEditingController(
    text: widget.profesor?['num_empleado'] ?? '',
  );
  late final nombre = TextEditingController(
    text: widget.profesor?['nombre'] ?? '',
  );
  late final apellidos = TextEditingController(
    text: widget.profesor?['apellidos'] ?? '',
  );
  int? centroId;
  late bool activo = widget.profesor?['activo'] != false;
  bool guardando = false;

  /// La API no tiene lista de centros: salen de las carreras (CCB, CCEA…).
  late final Future<Map<int, String>> opcionesCentro = centrosAdmin(
    context.read<AdminRepositorio>(),
  );

  bool get nuevo => widget.profesor == null;

  @override
  void dispose() {
    for (final c in [correo, contrasena, numEmpleado, nombre, apellidos]) {
      c.dispose();
    }
    super.dispose();
  }

  Json cambios() {
    final p = widget.profesor!;
    String t(TextEditingController c) => c.text.trim();
    return {
      if (t(correo) != p['correo']) 'correo': t(correo),
      if (contrasena.text.isNotEmpty) 'contrasena': contrasena.text,
      if (t(numEmpleado) != p['num_empleado']) 'num_empleado': t(numEmpleado),
      if (t(nombre) != p['nombre']) 'nombre': t(nombre),
      if (t(apellidos) != p['apellidos']) 'apellidos': t(apellidos),
      if (activo != (p['activo'] != false)) 'activo': activo,
    };
  }

  Future<void> guardar() async {
    if (!form.currentState!.validate()) return;
    final repo = context.read<AdminRepositorio>();
    setState(() => guardando = true);
    try {
      if (nuevo) {
        await repo.crearProfesor({
          'correo': correo.text.trim(),
          'contrasena': contrasena.text,
          'centro_academico_id': centroId,
          'num_empleado': numEmpleado.text.trim(),
          'nombre': nombre.text.trim(),
          'apellidos': apellidos.text.trim(),
        });
      } else {
        final c = cambios();
        if (c.isEmpty) {
          if (mounted) Navigator.pop(context, false);
          return;
        }
        if (c['activo'] == false &&
            !await confirmarBaja(context, 'El profesor')) {
          if (mounted) setState(() => guardando = false);
          return;
        }
        await repo.cambiarProfesor(idDe(widget.profesor!['profesor_id']), c);
      }
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        avisar(context, textoDeError(e), error: true);
        setState(() => guardando = false);
      }
    }
  }

  Widget campo(
    TextEditingController c,
    String etiqueta,
    String? Function(String?) validar,
    String clave, {
    bool oculto = false,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: TextFormField(
      key: Key(clave),
      controller: c,
      obscureText: oculto,
      enabled: !guardando,
      decoration: InputDecoration(labelText: etiqueta),
      validator: validar,
    ),
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: fondo,
    appBar: barraAdmin(nuevo ? 'Nuevo profesor' : 'Editar profesor'),
    body: ConAvisoCopia(
      child: Form(
        key: form,
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              campo(correo, 'Correo', validarCorreo, 'profe-correo'),
              campo(
                contrasena,
                nuevo ? 'Contraseña' : 'Nueva contraseña (vacío = no cambia)',
                (v) => validarContrasena(v, opcional: !nuevo),
                'profe-contrasena',
                oculto: true,
              ),
              campo(nombre, 'Nombre', obligatorio(80), 'profe-nombre'),
              campo(
                apellidos,
                'Apellidos',
                obligatorio(120),
                'profe-apellidos',
              ),
              campo(
                numEmpleado,
                'Número de empleado',
                obligatorio(12, patron: r'^[A-Za-z0-9-]+$'),
                'profe-empleado',
              ),
              if (nuevo)
                FutureBuilder<Map<int, String>>(
                  future: opcionesCentro,
                  builder: (context, snap) => DropdownButtonFormField<int>(
                    key: const Key('profe-centro'),
                    initialValue: centroId,
                    decoration: const InputDecoration(
                      labelText: 'Centro académico',
                    ),
                    items: [
                      for (final id
                          in (snap.data?.keys.toList() ?? <int>[])..sort())
                        DropdownMenuItem(
                          value: id,
                          child: Text(snap.data![id]!),
                        ),
                    ],
                    validator: (v) => v == null ? 'Elige el centro' : null,
                    onChanged: guardando
                        ? null
                        : (v) => setState(() => centroId = v),
                  ),
                )
              else ...[
                Text(
                  'Centro ${centro(widget.profesor!['centro_academico_id'])}',
                  style: const TextStyle(color: gris),
                ),
                SwitchListTile(
                  key: const Key('profe-activo'),
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Activo'),
                  subtitle: const Text(
                    'Apagado = dado de baja (no se borra nada)',
                  ),
                  value: activo,
                  onChanged: guardando
                      ? null
                      : (v) => setState(() => activo = v),
                ),
              ],
              const SizedBox(height: 20),
              FilledButton.icon(
                onPressed: guardando ? null : guardar,
                icon: const Icon(Icons.save_rounded),
                label: Text(nuevo ? 'Dar de alta' : 'Guardar cambios'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}
