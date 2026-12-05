import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import 'comun_admin.dart';

/// Alta (alumno == null) o edición de un alumno. En la edición solo se manda
/// lo que cambió (PATCH). La carrera y la matrícula no se cambian: definen su
/// fragmento y su seudónimo.
class AlumnoFormPantalla extends StatefulWidget {
  final Json? alumno;
  const AlumnoFormPantalla({super.key, this.alumno});

  @override
  State<AlumnoFormPantalla> createState() => _AlumnoFormState();
}

class _AlumnoFormState extends State<AlumnoFormPantalla>
    with ConCentros<AlumnoFormPantalla> {
  final form = GlobalKey<FormState>();
  late final correo = TextEditingController(
    text: widget.alumno?['correo'] ?? '',
  );
  final contrasena = TextEditingController();
  final matricula = TextEditingController();
  late final semestre = TextEditingController(
    text: '${widget.alumno?['semestre'] ?? 1}',
  );
  final nombre = TextEditingController();
  final apellidos = TextEditingController();
  int? carreraId;
  late bool activo = widget.alumno?['activo'] != false;
  bool guardando = false;
  String nombreOriginal = '';
  String apellidosOriginal = '';
  late final Future<List<Json>> carreras = context
      .read<AdminRepositorio>()
      .carreras();
  Future<void>? datos;

  bool get nuevo => widget.alumno == null;
  int get alumnoId => idDe(widget.alumno!['alumno_id']);

  @override
  void initState() {
    super.initState();
    if (!nuevo) datos = cargarDatos();
  }

  /// Nombre y apellidos están cifrados: se piden aparte (solo admin).
  Future<void> cargarDatos() async {
    final d = await context.read<AdminRepositorio>().datosAlumno(alumnoId);
    nombreOriginal = '${d['nombre']}';
    apellidosOriginal = '${d['apellidos']}';
    nombre.text = nombreOriginal;
    apellidos.text = apellidosOriginal;
  }

  @override
  void dispose() {
    for (final c in [
      correo,
      contrasena,
      matricula,
      semestre,
      nombre,
      apellidos,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  Json cambios() {
    final a = widget.alumno!;
    return {
      if (correo.text.trim() != a['correo']) 'correo': correo.text.trim(),
      if (contrasena.text.isNotEmpty) 'contrasena': contrasena.text,
      if (int.parse(semestre.text.trim()) != a['semestre'])
        'semestre': int.parse(semestre.text.trim()),
      if (activo != (a['activo'] != false)) 'activo': activo,
      // Nombre y apellidos van juntos (los dos se cifran a la vez).
      if (nombre.text.trim() != nombreOriginal ||
          apellidos.text.trim() != apellidosOriginal) ...{
        'nombre': nombre.text.trim(),
        'apellidos': apellidos.text.trim(),
      },
    };
  }

  Future<void> guardar() async {
    if (!form.currentState!.validate()) return;
    final repo = context.read<AdminRepositorio>();
    setState(() => guardando = true);
    try {
      if (nuevo) {
        await repo.crearAlumno({
          'correo': correo.text.trim(),
          'contrasena': contrasena.text,
          'carrera_id': carreraId,
          'matricula': matricula.text.trim(),
          'semestre': int.parse(semestre.text.trim()),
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
            !await confirmarBaja(context, 'El alumno')) {
          if (mounted) setState(() => guardando = false);
          return;
        }
        await repo.cambiarAlumno(alumnoId, c);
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
    String? Function(String?) validar, {
    String? clave,
    bool oculto = false,
    TextInputType? teclado,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: TextFormField(
      key: clave == null ? null : Key(clave),
      controller: c,
      obscureText: oculto,
      keyboardType: teclado,
      enabled: !guardando,
      decoration: InputDecoration(labelText: etiqueta),
      validator: validar,
    ),
  );

  Widget formulario() => Form(
    key: form,
    child: SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          campo(
            correo,
            'Correo',
            validarCorreo,
            clave: 'alumno-correo',
            teclado: TextInputType.emailAddress,
          ),
          campo(
            contrasena,
            nuevo ? 'Contraseña' : 'Nueva contraseña (vacío = no cambia)',
            (v) => validarContrasena(v, opcional: !nuevo),
            clave: 'alumno-contrasena',
            oculto: true,
          ),
          campo(nombre, 'Nombre', obligatorio(80), clave: 'alumno-nombre'),
          campo(
            apellidos,
            'Apellidos',
            obligatorio(120),
            clave: 'alumno-apellidos',
          ),
          campo(
            semestre,
            'Semestre',
            entero(1, 12),
            clave: 'alumno-semestre',
            teclado: TextInputType.number,
          ),
          if (nuevo) ...[
            campo(
              matricula,
              'Matrícula',
              obligatorio(20, patron: r'^[A-Za-z0-9-]{3,}$'),
              clave: 'alumno-matricula',
            ),
            FutureBuilder<List<Json>>(
              future: carreras,
              builder: (context, snap) => DropdownButtonFormField<int>(
                key: const Key('alumno-carrera'),
                initialValue: carreraId,
                decoration: const InputDecoration(labelText: 'Carrera'),
                items: [
                  for (final c in snap.data ?? <Json>[])
                    DropdownMenuItem(
                      value: idDe(c['carrera_id']),
                      child: Text('${c['clave']} · ${c['nombre']}'),
                    ),
                ],
                validator: (v) => v == null ? 'Elige la carrera' : null,
                onChanged: guardando
                    ? null
                    : (v) => setState(() => carreraId = v),
              ),
            ),
            const SizedBox(height: 8),
            const Text(
              'La carrera decide en qué centro (fragmento) se guarda. La '
              'matrícula se guarda como seudónimo: no se puede consultar después.',
              style: TextStyle(color: gris, fontSize: 12),
            ),
          ] else ...[
            Text(
              '${widget.alumno!['carrera']} · '
              '${centro(widget.alumno!['centro_academico_id'])}',
              style: const TextStyle(color: gris),
            ),
            SwitchListTile(
              key: const Key('alumno-activo'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Activo'),
              subtitle: const Text('Apagado = dado de baja (no se borra nada)'),
              value: activo,
              onChanged: guardando ? null : (v) => setState(() => activo = v),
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
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: fondo,
    appBar: barraAdmin(nuevo ? 'Nuevo alumno' : 'Editar alumno'),
    body: ConAvisoCopia(
      child: datos == null
          ? formulario()
          : FutureBuilder<void>(
              future: datos,
              builder: (context, snap) {
                if (snap.connectionState != ConnectionState.done) {
                  return const Center(child: CircularProgressIndicator());
                }
                if (snap.hasError) {
                  return Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(
                        'No se pudieron leer sus datos personales: '
                        '${textoDeError(snap.error)}',
                        textAlign: TextAlign.center,
                      ),
                    ),
                  );
                }
                return formulario();
              },
            ),
    ),
  );
}
