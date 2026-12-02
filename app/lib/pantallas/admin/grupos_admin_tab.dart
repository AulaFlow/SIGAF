import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../examenes/comun_examenes.dart';
import 'comun_admin.dart';
import 'grupo_admin_pantalla.dart';
import 'grupo_form_pantalla.dart';

/// Grupos, con filtro por periodo. Tocar uno abre su detalle (horarios,
/// cambios e inscripción); "Nuevo grupo" lo abre.
class GruposAdminTab extends StatefulWidget {
  const GruposAdminTab({super.key});

  @override
  State<GruposAdminTab> createState() => _GruposAdminState();
}

class _GruposAdminState extends State<GruposAdminTab>
    with ConCentros<GruposAdminTab> {
  final lista = GlobalKey<ListaPaginadaState>();
  int? periodoId;
  late final Future<List<Json>> periodos = context
      .read<AdminRepositorio>()
      .periodos();

  Future<void> nuevo() async {
    final creado = await Navigator.of(
      context,
    ).push<bool>(MaterialPageRoute(builder: (_) => const GrupoFormPantalla()));
    if (creado == true && mounted) {
      avisar(context, 'Grupo creado');
      lista.currentState?.recargar();
    }
  }

  Future<void> abrir(Json g) async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => GrupoAdminPantalla(grupoId: idDe(g['grupo_id'])),
      ),
    );
    if (mounted) lista.currentState?.recargar();
  }

  Widget fila(BuildContext context, Json g) => Tarjeta(
    onTap: () => abrir(g),
    child: Row(
      children: [
        const Icon(Icons.groups_rounded, color: azul, size: 30),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${g['materia']} · ${g['clave']}',
                style: const TextStyle(
                  color: oscuro,
                  fontWeight: FontWeight.bold,
                ),
              ),
              Text(
                '${g['periodo']} · ${g['profesor']} · '
                '${centro(g['centro_academico_id'])}',
                style: const TextStyle(color: gris, fontSize: 13),
              ),
            ],
          ),
        ),
        Etiqueta(
          '${g['inscritos']}/${g['cupo']}',
          cian,
          icono: Icons.person_rounded,
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      ListaPaginada(
        key: lista,
        campoId: 'grupo_id',
        cargar: (desde) => context.read<AdminRepositorio>().grupos(
          periodoId: periodoId,
          desde: desde,
        ),
        encabezado: [
          FutureBuilder<List<Json>>(
            future: periodos,
            builder: (context, snap) => Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: DropdownButtonFormField<int?>(
                initialValue: periodoId,
                decoration: const InputDecoration(labelText: 'Periodo'),
                items: [
                  const DropdownMenuItem(value: null, child: Text('Todos')),
                  for (final p in snap.data ?? <Json>[])
                    DropdownMenuItem(
                      value: idDe(p['periodo_id']),
                      child: Text('${p['clave']}'),
                    ),
                ],
                onChanged: (v) {
                  setState(() => periodoId = v);
                  lista.currentState?.recargar();
                },
              ),
            ),
          ),
        ],
        vacia: const Vacio(
          Icons.groups_outlined,
          'No hay grupos en ese periodo',
        ),
        fila: fila,
      ),
      Positioned(
        right: 16,
        bottom: 16,
        child: FloatingActionButton.extended(
          heroTag: 'nuevo-grupo',
          onPressed: nuevo,
          icon: const Icon(Icons.add_rounded),
          label: const Text('Nuevo grupo'),
        ),
      ),
    ],
  );
}
