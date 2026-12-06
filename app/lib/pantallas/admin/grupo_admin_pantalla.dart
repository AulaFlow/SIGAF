import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../../widgets/aviso_copia.dart';
import '../../widgets/estado.dart';
import '../examenes/comun_examenes.dart';
import 'comun_admin.dart';
import 'grupo_form_pantalla.dart';

/// Detalle de un grupo para el admin: datos, horarios, editar e inscribir.
class GrupoAdminPantalla extends StatefulWidget {
  final int grupoId;
  const GrupoAdminPantalla({super.key, required this.grupoId});

  @override
  State<GrupoAdminPantalla> createState() => _GrupoAdminState();
}

class _GrupoAdminState extends State<GrupoAdminPantalla>
    with ConCentros<GrupoAdminPantalla> {
  late Future<Json> futuro;

  @override
  void initState() {
    super.initState();
    futuro = context.read<AdminRepositorio>().grupo(widget.grupoId);
  }

  void recargar() => setState(() {
    futuro = context.read<AdminRepositorio>().grupo(widget.grupoId);
  });

  Future<void> editar(Json g) async {
    final cambio = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => GrupoFormPantalla(grupo: g)),
    );
    if (cambio == true && mounted) {
      avisar(context, 'Grupo guardado');
      recargar();
    }
  }

  Future<void> dialogo(Widget contenido, String aviso) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => contenido,
    );
    if (ok == true && mounted) {
      avisar(context, aviso);
      recargar();
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: fondo,
    appBar: AppBar(
      title: const Text('Grupo'),
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.white,
    ),
    body: ConAvisoCopia(
      child: FutureBuilder<Json>(
        future: futuro,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return MensajeError(
              texto: textoDeError(snap.error),
              reintentar: recargar,
            );
          }
          final g = snap.data!;
          final horarios = listaDe(g['horarios']);
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Tarjeta(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${g['materia']} · ${g['clave']}',
                      style: const TextStyle(
                        color: oscuro,
                        fontWeight: FontWeight.bold,
                        fontSize: 18,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '${g['periodo']} · ${g['profesor']} · '
                      '${centro(g['centro_academico_id'])}',
                      style: const TextStyle(color: gris),
                    ),
                    const SizedBox(height: 10),
                    Etiqueta(
                      '${g['inscritos']} de ${g['cupo']} inscritos',
                      cian,
                      icono: Icons.person_rounded,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 10,
                runSpacing: 10,
                children: [
                  OutlinedButton.icon(
                    onPressed: () => editar(g),
                    icon: const Icon(Icons.edit_rounded),
                    label: const Text('Editar'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => dialogo(
                      HorarioDialogo(grupoId: widget.grupoId),
                      'Horario agregado',
                    ),
                    icon: const Icon(Icons.schedule_rounded),
                    label: const Text('Agregar horario'),
                  ),
                  FilledButton.icon(
                    onPressed: () => dialogo(
                      InscribirDialogo(grupoId: widget.grupoId),
                      'Alumno inscrito',
                    ),
                    icon: const Icon(Icons.person_add_alt_1_rounded),
                    label: const Text('Inscribir alumno'),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              const Titulo('Horario'),
              const SizedBox(height: 8),
              if (horarios.isEmpty)
                const Vacio(Icons.schedule_outlined, 'Sin horario todavía')
              else
                for (final h in horarios)
                  Card(
                    child: ListTile(
                      leading: const Icon(
                        Icons.schedule_rounded,
                        color: violeta,
                      ),
                      title: Text(
                        '${nombreDia(h['dia_semana'])} '
                        '${hora(h['hora_inicio'])}–${hora(h['hora_fin'])}',
                      ),
                      subtitle: Text(
                        h['aula'] == null ? 'Sin aula' : 'Aula ${h['aula']}',
                      ),
                    ),
                  ),
            ],
          );
        },
      ),
    ),
  );
}

/// "7:05" o "07:05" -> "07:05:00"; null si no es una hora válida.
String? leerHora(String texto) {
  final m = RegExp(r'^(\d{1,2}):(\d{2})$').firstMatch(texto.trim());
  if (m == null) return null;
  final h = int.parse(m[1]!);
  final min = int.parse(m[2]!);
  if (h > 23 || min > 59) return null;
  return '${h.toString().padLeft(2, '0')}:${m[2]}:00';
}

class HorarioDialogo extends StatefulWidget {
  final int grupoId;
  const HorarioDialogo({super.key, required this.grupoId});

  @override
  State<HorarioDialogo> createState() => _HorarioDialogoState();
}

class _HorarioDialogoState extends State<HorarioDialogo> {
  final form = GlobalKey<FormState>();
  int dia = 1;
  final inicio = TextEditingController(text: '07:00');
  final fin = TextEditingController(text: '09:00');
  final aula = TextEditingController();
  bool guardando = false;
  String? error;

  @override
  void dispose() {
    inicio.dispose();
    fin.dispose();
    aula.dispose();
    super.dispose();
  }

  Future<void> guardar() async {
    if (!form.currentState!.validate()) return;
    final hi = leerHora(inicio.text)!;
    final hf = leerHora(fin.text)!;
    if (hf.compareTo(hi) <= 0) {
      setState(() => error = 'La hora de fin debe ser después del inicio');
      return;
    }
    setState(() {
      guardando = true;
      error = null;
    });
    try {
      await context.read<AdminRepositorio>().agregarHorario(widget.grupoId, {
        'dia_semana': dia,
        'hora_inicio': hi,
        'hora_fin': hf,
        if (aula.text.trim().isNotEmpty) 'aula': aula.text.trim(),
      });
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          error = textoDeError(e);
          guardando = false;
        });
      }
    }
  }

  String? validarHora(String? v) =>
      leerHora(v ?? '') == null ? 'Formato HH:MM' : null;

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Agregar horario'),
    content: Form(
      key: form,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          DropdownButtonFormField<int>(
            initialValue: dia,
            decoration: const InputDecoration(labelText: 'Día'),
            items: [
              for (var i = 1; i <= 7; i++)
                DropdownMenuItem(value: i, child: Text(nombreDia(i))),
            ],
            onChanged: (v) => setState(() => dia = v!),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: TextFormField(
                  key: const Key('horario-inicio'),
                  controller: inicio,
                  decoration: const InputDecoration(labelText: 'Inicio'),
                  validator: validarHora,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: TextFormField(
                  key: const Key('horario-fin'),
                  controller: fin,
                  decoration: const InputDecoration(labelText: 'Fin'),
                  validator: validarHora,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          TextFormField(
            controller: aula,
            maxLength: 20,
            decoration: const InputDecoration(labelText: 'Aula (opcional)'),
          ),
          if (error != null) Text(error!, style: const TextStyle(color: rojo)),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: guardando ? null : () => Navigator.pop(context, false),
        child: const Text('Cancelar'),
      ),
      FilledButton(
        onPressed: guardando ? null : guardar,
        child: const Text('Agregar'),
      ),
    ],
  );
}

class InscribirDialogo extends StatefulWidget {
  final int grupoId;
  const InscribirDialogo({super.key, required this.grupoId});

  @override
  State<InscribirDialogo> createState() => _InscribirDialogoState();
}

class _InscribirDialogoState extends State<InscribirDialogo> {
  final alumno = TextEditingController();
  bool guardando = false;
  String? error;

  @override
  void dispose() {
    alumno.dispose();
    super.dispose();
  }

  Future<void> guardar() async {
    final id = int.tryParse(alumno.text.trim());
    if (id == null || id < 1) {
      setState(() => error = 'Escribe el id del alumno');
      return;
    }
    setState(() {
      guardando = true;
      error = null;
    });
    try {
      await context.read<AdminRepositorio>().inscribir(id, widget.grupoId);
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          error = textoDeError(e);
          guardando = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Inscribir alumno'),
    content: TextField(
      key: const Key('inscribir-alumno'),
      controller: alumno,
      keyboardType: TextInputType.number,
      enabled: !guardando,
      decoration: InputDecoration(
        labelText: 'Id del alumno',
        helperText: 'Sale en la lista de Alumnos',
        errorText: error,
      ),
    ),
    actions: [
      TextButton(
        onPressed: guardando ? null : () => Navigator.pop(context, false),
        child: const Text('Cancelar'),
      ),
      FilledButton(
        onPressed: guardando ? null : guardar,
        child: const Text('Inscribir'),
      ),
    ],
  );
}
