import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../servicios/sesion.dart';

/// Entrada temporal del administrador hasta que exista su módulo (Alexis):
/// así no cae en las pantallas del alumno, que le responderían 403.
class AdminPendientePantalla extends StatelessWidget {
  const AdminPendientePantalla({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('SIGAF · Administrador'),
      actions: [
        IconButton(
          tooltip: 'Cerrar sesión',
          onPressed: () => context.read<Sesion>().salir(),
          icon: const Icon(Icons.logout_rounded),
        ),
      ],
    ),
    body: const Center(
      child: Padding(
        padding: EdgeInsets.all(24),
        child: Text(
          'El módulo de administrador está en construcción.',
          textAlign: TextAlign.center,
        ),
      ),
    ),
  );
}
