import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../examenes/comun_examenes.dart';
import 'alumno_form_pantalla.dart';
import 'comun_admin.dart';

/// Alumnos (sin nombre en la lista: está cifrado y solo se descifra al abrir
/// uno). Filtro por activos/baja y por carrera; "Nuevo alumno" da de alta.
class AlumnosAdminTab extends StatefulWidget {
  const AlumnosAdminTab({super.key});

  @override
  State<AlumnosAdminTab> createState() => _AlumnosAdminState();
}

class _AlumnosAdminState extends State<AlumnosAdminTab>
    with ConCentros<AlumnosAdminTab> {
  final lista = GlobalKey<ListaPaginadaState>();
  bool? activo = true;
  int? carreraId;
  late final Future<List<Json>> carreras = context
      .read<AdminRepositorio>()
      .carreras();

  Future<void> abrir([Json? alumno]) async {
    final cambio = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => AlumnoFormPantalla(alumno: alumno)),
    );
    if (cambio == true && mounted) {
      avisar(context, alumno == null ? 'Alumno creado' : 'Alumno guardado');
      lista.currentState?.recargar();
    }
  }

  void filtrar({
    bool? nuevoActivo,
    int? nuevaCarrera,
    bool soloCarrera = false,
  }) {
    setState(() {
      if (soloCarrera) {
        carreraId = nuevaCarrera;
      } else {
        activo = nuevoActivo;
      }
    });
    lista.currentState?.recargar();
  }

  Widget filtroCarrera() => FutureBuilder<List<Json>>(
    future: carreras,
    builder: (context, snap) => Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: DropdownButtonFormField<int?>(
        initialValue: carreraId,
        decoration: const InputDecoration(labelText: 'Carrera'),
        items: [
          const DropdownMenuItem(value: null, child: Text('Todas')),
          for (final c in snap.data ?? <Json>[])
            DropdownMenuItem(
              value: idDe(c['carrera_id']),
              child: Text('${c['clave']} · ${c['nombre']}'),
            ),
        ],
        onChanged: (v) => filtrar(nuevaCarrera: v, soloCarrera: true),
      ),
    ),
  );

  Widget fila(BuildContext context, Json a) => Tarjeta(
    onTap: () => abrir(a),
    child: Row(
      children: [
        const Icon(Icons.school_rounded, color: azul),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${a['correo']}',
                style: const TextStyle(
                  color: oscuro,
                  fontWeight: FontWeight.bold,
                ),
              ),
              Text(
                'id ${a['alumno_id']} · ${a['carrera']} · ${a['semestre']}º semestre · '
                '${centro(a['centro_academico_id'])}',
                style: const TextStyle(color: gris, fontSize: 13),
              ),
            ],
          ),
        ),
        estadoActivo(a['activo']),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      ListaPaginada(
        key: lista,
        campoId: 'alumno_id',
        cargar: (desde) => context.read<AdminRepositorio>().alumnos(
          activo: activo,
          carreraId: carreraId,
          desde: desde,
        ),
        encabezado: [
          FiltroActivo(
            valor: activo,
            alCambiar: (v) => filtrar(nuevoActivo: v),
          ),
          filtroCarrera(),
        ],
        vacia: const Vacio(
          Icons.school_outlined,
          'No hay alumnos con ese filtro',
        ),
        fila: fila,
      ),
      Positioned(
        right: 16,
        bottom: 16,
        child: FloatingActionButton.extended(
          heroTag: 'nuevo-alumno',
          onPressed: abrir,
          icon: const Icon(Icons.person_add_rounded),
          label: const Text('Nuevo alumno'),
        ),
      ),
    ],
  );
}
