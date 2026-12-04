import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../examenes/comun_examenes.dart';
import 'comun_admin.dart';
import 'profesor_form_pantalla.dart';

/// Profesores, con filtro de activos/baja. "Nuevo profesor" da de alta.
class ProfesoresAdminTab extends StatefulWidget {
  const ProfesoresAdminTab({super.key});

  @override
  State<ProfesoresAdminTab> createState() => _ProfesoresAdminState();
}

class _ProfesoresAdminState extends State<ProfesoresAdminTab>
    with ConCentros<ProfesoresAdminTab> {
  final lista = GlobalKey<ListaPaginadaState>();
  bool? activo = true;

  Future<void> abrir([Json? profesor]) async {
    final cambio = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => ProfesorFormPantalla(profesor: profesor),
      ),
    );
    if (cambio == true && mounted) {
      avisar(
        context,
        profesor == null ? 'Profesor creado' : 'Profesor guardado',
      );
      lista.currentState?.recargar();
    }
  }

  Widget fila(BuildContext context, Json p) => Tarjeta(
    onTap: () => abrir(p),
    child: Row(
      children: [
        const Icon(Icons.badge_rounded, color: violeta),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${p['apellidos']} ${p['nombre']}',
                style: const TextStyle(
                  color: oscuro,
                  fontWeight: FontWeight.bold,
                ),
              ),
              Text(
                '${p['correo']} · ${p['num_empleado']} · '
                '${centro(p['centro_academico_id'])}',
                style: const TextStyle(color: gris, fontSize: 13),
              ),
            ],
          ),
        ),
        estadoActivo(p['activo']),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      ListaPaginada(
        key: lista,
        campoId: 'profesor_id',
        cargar: (desde) => context.read<AdminRepositorio>().profesores(
          activo: activo,
          desde: desde,
        ),
        encabezado: [
          FiltroActivo(
            valor: activo,
            alCambiar: (v) {
              setState(() => activo = v);
              lista.currentState?.recargar();
            },
          ),
        ],
        vacia: const Vacio(
          Icons.badge_outlined,
          'No hay profesores con ese filtro',
        ),
        fila: fila,
      ),
      Positioned(
        right: 16,
        bottom: 16,
        child: FloatingActionButton.extended(
          heroTag: 'nuevo-profesor',
          onPressed: abrir,
          icon: const Icon(Icons.person_add_rounded),
          label: const Text('Nuevo profesor'),
        ),
      ),
    ],
  );
}
